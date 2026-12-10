from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import _paths  # noqa: F401  (подключает ../Parser и ../Lexer)

from ast_nodes import (Assert, Assign, Assume, Binary, Block, BoolLit, Call, CallStmt, Function,
                       If, Index, IntLit, Node, Param, Program, Quantifier, Return, Store, Unary,
                       Var, VarDecl, While)
from funny_parser import Diagnostic, parse
from ftypes import (BOOL, ERR, INT, VOID, Array, Multi, TVar, is_err, prune, type_from_name, unify)
from symtab import FuncSig, Scope, Symbol

ARITH = {"+", "-", "*", "/"}
ORDER = {"<", "<=", ">", ">="}
EQUALITY = {"==", "!="}
LOGIC = {"and", "or"}


@dataclass
class SemDiagnostic:
    line: int
    col: int
    message: str

    def __str__(self) -> str:
        return f"{self.line}:{self.col}: error: {self.message}"


@dataclass
class CheckResult:
    program: Program
    syntax: List[Diagnostic]
    diagnostics: List[SemDiagnostic]
    functions: Dict[str, FuncSig]
    scopes: List[Scope]
    semantic_ran: bool

    @property
    def ok(self) -> bool:
        return not self.syntax and not self.diagnostics

    def lines(self) -> List[str]:
        return [str(d) for d in self.syntax] + [str(d) for d in self.diagnostics]

    def symbol_report(self) -> str:
        out = ["Функции:"]
        for sig in self.functions.values():
            ps = ", ".join(f"{n}: {t}" for n, t in zip(sig.param_names, sig.param_types))
            out.append(f"  {sig.name}({ps}) -> {sig.result_str()}   @{sig.pos[0]}:{sig.pos[1]}")
        out.append("Области видимости (в порядке закрытия):")
        for sc in self.scopes:
            out.append(f"  {'  ' * (sc.depth - 1)}[{sc.label}, глубина {sc.depth}]")
            for s in sc.symbols.values():
                out.append(f"  {'  ' * sc.depth}{s.name}: {prune(s.type)}   ({s.kind}, объявлено {s.pos[0]}:{s.pos[1]})")
        return "\n".join(out)


def expr_start(n: Node) -> Tuple[int, int]:
    if isinstance(n, Binary):
        return expr_start(n.left)
    if isinstance(n, (Index, Store)):
        return expr_start(n.array)
    return (n.line, n.col)


def d(t) -> str:
    return "unknown" if is_err(t) else str(prune(t))


def is_ty(t, want) -> bool:
    t = prune(t)
    return is_err(t) or t == want

class Checker:
    def __init__(self, program: Program, strict_params: bool = False):
        self.program = program
        self.strict_params = strict_params
        self.diags: List[SemDiagnostic] = []
        self.funcs: Dict[str, FuncSig] = {}
        self.scope: Optional[Scope] = None
        self.cur: Optional[FuncSig] = None
        self.scope_log: List[Scope] = []
        self._reported = set()
        self._later: Dict[str, Tuple[int, int]] = {}
        self._pending: Optional[str] = None

    # ------------------------------------------------------------------ утилиты

    def err(self, pos, msg: str) -> None:
        self.diags.append(SemDiagnostic(pos[0], pos[1], msg))

    def run(self) -> None:
        self.collect_functions()
        for f in self.program.functions:
            self.check_function(f)
        self.diags.sort(key=lambda x: (x.line, x.col))

    # ------------------------------------------------------------------ области видимости

    def push(self, label: str) -> Scope:
        self.scope = Scope(self.scope, label)
        return self.scope

    def pop(self) -> None:
        sc = self.scope
        self.close_scope(sc)
        self.scope = sc.parent

    def close_scope(self, sc: Scope) -> None:
        for sym in sc.symbols.values():
            t = prune(sym.type)
            if isinstance(t, TVar):
                self.err(sym.pos, f"cannot infer type of '{sym.name}': it is never assigned a value")
                t.ref = ERR
        self.scope_log.append(sc)

    def declare(self, sym: Symbol, pos) -> bool:
        old = self.scope.declare(sym)
        if old is not None:
            self.err(pos, f"redeclaration of '{sym.name}' (first declared at {old.pos[0]}:{old.pos[1]})")
            return False
        return True

    def lookup_var(self, name: str, pos) -> Optional[Symbol]:
        sym = self.scope.lookup(name)
        if sym is not None:
            return sym
        key = ("var", name)
        if key not in self._reported:
            self._reported.add(key)
            msg = f"use of undeclared '{name}'"
            if name == self._pending:
                msg += " (a variable cannot be used in its own initializer)"
            else:
                later = self._later.get(name)
                if later is not None and later > pos:
                    msg += f" (a variable with this name is declared later at {later[0]}:{later[1]})"
            self.err(pos, msg)
        return None

    def prescan(self, node, out: Dict[str, Tuple[int, int]]) -> Dict[str, Tuple[int, int]]:
        if isinstance(node, VarDecl):
            out.setdefault(node.name, getattr(node, "name_pos", (node.line, node.col)))
        elif isinstance(node, Block):
            for s in node.stmts:
                self.prescan(s, out)
        elif isinstance(node, If):
            self.prescan(node.then, out)
            if node.else_ is not None:
                self.prescan(node.else_, out)
        elif isinstance(node, While):
            self.prescan(node.body, out)
        return out

    # ------------------------------------------------------------------ проход 1: сигнатуры

    def collect_functions(self) -> None:
        for f in self.program.functions:
            ptypes = [type_from_name(p.type) or ERR for p in f.params]
            if getattr(f, "expr_body", False) and not f.returns:
                # Чистая функция `f(...) => expr`: тип результата выводится
                # из выражения (TVar разрешается при проверке `return expr`).
                rtypes = [TVar()]
            else:
                rtypes = [type_from_name(r.type) or ERR for r in f.returns]
            sig = FuncSig(f.name, [p.name for p in f.params], ptypes,
                          [r.name for r in f.returns], rtypes, (f.line, f.col))
            f.sig = sig
            f.ty = sig
            if f.name in self.funcs:
                old = self.funcs[f.name]
                self.err((f.line, f.col),
                         f"redeclaration of function '{f.name}' (first declared at {old.pos[0]}:{old.pos[1]})")
            else:
                self.funcs[f.name] = sig

    # ------------------------------------------------------------------ проход 2: тела

    def check_function(self, f: Function) -> None:
        sig: FuncSig = f.sig
        self.cur = sig
        self._reported = set()
        self._pending = None
        self._later = self.prescan(f.body, {})
        self.scope = None
        scope = self.push(f"function {f.name}")

        for p, ty in zip(f.params, sig.param_types):
            pos = (p.line, p.col)
            if p.type is None:
                self.err(pos, f"parameter '{p.name}' needs a type annotation")
            self.declare(Symbol(p.name, ty, "param", pos, scope.depth), pos)
            p.ty = ty
        for r, ty in zip(f.returns, sig.result_types):
            pos = (r.line, r.col)
            if r.name:
                if r.type is None:
                    self.err(pos, f"result '{r.name}' needs a type annotation")
                self.declare(Symbol(r.name, ty, "result", pos, scope.depth), pos)
            r.ty = ty
        uses_pos = getattr(f, "uses_pos", [])
        for i, u in enumerate(f.uses):
            pos = uses_pos[i] if i < len(uses_pos) else (f.line, f.col)
            if ":" in u:
                # Финальный Funny: `uses y: int` объявляет локальную переменную
                # в области функции (до тела), а не имя вызываемой функции.
                name, tyname = u.split(":", 1)
                ty = type_from_name(tyname)
                if ty is None:
                    self.err(pos, f"local '{name}' has unknown type '{tyname}'")
                    ty = ERR
                self.declare(Symbol(name, ty, "local", pos, scope.depth), pos)
            elif u not in self.funcs:
                self.err((f.line, f.col), f"unknown function '{u}' in uses clause")
        for e in f.requires:
            self.expect_bool(e, "requires clause")
        for e in f.ensures:
            self.expect_bool(e, "ensures clause")

        for s in f.body.stmts:
            self.check_stmt(s)
        if getattr(f, "expr_body", False) and not f.returns:
            rt = prune(sig.result_types[0])
            if isinstance(rt, TVar) or is_err(rt):
                self.err((f.line, f.col),
                         f"cannot infer result type of pure function '{f.name}'")
                rt = ERR
            r = Param("", None, line=f.line, col=f.col)
            r.ty = rt
            f.returns = [r]
            sig.result_types[0] = rt
        self.pop()
        self.cur = None

    # ------------------------------------------------------------------ операторы

    def check_scoped(self, s: Node, label: str) -> None:
        if isinstance(s, Block):
            self.check_block(s)
        else:
            self.push(label)
            self.check_stmt(s)
            self.pop()

    def check_block(self, b: Block) -> None:
        self.push("block")
        for s in b.stmts:
            self.check_stmt(s)
        self.pop()

    def check_stmt(self, s: Node) -> None:
        if isinstance(s, Block):
            self.check_block(s)
        elif isinstance(s, VarDecl):
            self.stmt_vardecl(s)
        elif isinstance(s, Assign):
            self.stmt_assign(s)
        elif isinstance(s, If):
            self.expect_bool(s.cond, "if condition")
            self.check_scoped(s.then, "if-then")
            if s.else_ is not None:
                self.check_scoped(s.else_, "if-else")
        elif isinstance(s, While):
            self.expect_bool(s.cond, "while condition")
            for inv in s.invariants:
                self.expect_bool(inv, "loop invariant")
            self.check_scoped(s.body, "while-body")
        elif isinstance(s, Assert):
            self.expect_bool(s.expr, "assert condition")
        elif isinstance(s, Assume):
            self.expect_bool(s.expr, "assume condition")
        elif isinstance(s, Return):
            self.stmt_return(s)
        elif isinstance(s, CallStmt):
            self.check_call(s.call, as_stmt=True)

    def stmt_vardecl(self, s: VarDecl) -> None:
        name_pos = getattr(s, "name_pos", (s.line, s.col))
        declared = type_from_name(s.type) if s.type is not None else None
        self._pending = s.name
        init_t = self.check_expr(s.init) if s.init is not None else None
        self._pending = None
        if declared is not None:                            # int x = e;  /  var x: int = e;
            ty = declared
            if init_t is not None:
                self.require_assignable(ty, init_t, s.init)
        elif init_t is not None:                            # var x = e;  -> тип выражения
            if prune(init_t) is VOID:
                self.err(expr_start(s.init), f"cannot infer type of '{s.name}': the initializer returns no value")
                ty = ERR
            else:
                ty = init_t
        else:                                               # var x;  -> тип по первому присваиванию
            ty = TVar()
        sym = Symbol(s.name, ty, "local", name_pos, self.scope.depth)
        self.declare(sym, name_pos)
        s.ty = ty
        s.sym = sym

    def _param_write(self, sym, name: str, pos) -> None:
        """Финальный Funny: параметры неизменяемы, включая элементы массивов."""
        if self.strict_params and sym is not None and sym.kind == "param":
            self.err(pos, f"cannot assign to parameter '{name}'")

    def stmt_assign(self, s: Assign) -> None:
        if s.sugar:                                         # a[i] = e  ->  Store (проверяется в check_expr)
            before = len(self.diags)
            s.ty = self.check_expr(s.value)
            s.sym = getattr(s.value.array, "sym", None)
            # Не каскадим: если само выражение уже ошибочно, сообщение о
            # неизменяемом параметре только зашумило бы диагностику.
            if len(self.diags) == before:
                self._param_write(s.sym, s.target, (s.line, s.col))
            return
        sym = self.lookup_var(s.target, (s.line, s.col))
        vt = self.check_expr(s.value)
        if sym is None:
            s.ty = ERR
            return
        s.sym = sym
        s.ty = sym.type
        ok = self.require_assignable(sym.type, vt, s.value)  # для TVar: унификация = первое присваивание
        if ok:
            self._param_write(sym, s.target, (s.line, s.col))

    def stmt_return(self, s: Return) -> None:
        sig = self.cur
        res = sig.result_types
        if s.value is None:
            if len(res) >= 1 and not sig.named_results:
                self.err((s.line, s.col), f"missing return value: function '{sig.name}' returns {sig.result_str()}")
            return
        vt = self.check_expr(s.value)
        if not res:
            self.err(expr_start(s.value), f"function '{sig.name}' returns no value, cannot return a value")
        elif len(res) > 1:
            self.err(expr_start(s.value), f"function '{sig.name}' has {len(res)} results; use plain 'return;'")
        elif prune(vt) is VOID:
            self.err(expr_start(s.value), f"cannot return a void expression from function '{sig.name}'")
        elif not unify(res[0], vt):
            self.err(expr_start(s.value), f"cannot return {d(vt)} from function '{sig.name}' returning {d(res[0])}")

    # ------------------------------------------------------------------ совместимость

    def expect_bool(self, e: Node, what: str) -> None:
        t = self.check_expr(e)
        if not is_ty(t, BOOL):
            self.err(expr_start(e), f"{what} must be bool, got {d(t)}")

    def require_assignable(self, expected, actual, node: Node) -> bool:
        a = prune(actual)
        if is_err(a):
            return True
        if a is VOID:
            if isinstance(node, Call):
                self.err(expr_start(node), f"cannot use the result of '{node.name}': the function returns no value")
            else:
                self.err(expr_start(node), f"cannot assign void to {d(expected)}")
            return False
        if not unify(expected, actual):
            self.err(expr_start(node), f"cannot assign {d(a)} to {d(expected)}")
            return False
        return True

    # ------------------------------------------------------------------ выражения

    def check_expr(self, e: Node):
        t = self._expr(e)
        e.ty = t
        return t

    def _expr(self, e: Node):
        if isinstance(e, IntLit):
            return INT
        if isinstance(e, BoolLit):
            return BOOL
        if isinstance(e, Var):
            sym = self.lookup_var(e.name, (e.line, e.col))
            if sym is None:
                return ERR
            e.sym = sym
            if isinstance(prune(sym.type), TVar):
                self.err((e.line, e.col), f"type of '{e.name}' is not known yet: assign a value to it first")
                return ERR
            return sym.type
        if isinstance(e, Unary):
            ot = self.check_expr(e.operand)
            want, name = (INT, "int") if e.op == "-" else (BOOL, "bool")
            if not is_ty(ot, want):
                self.err((e.line, e.col), f"operator '{e.op}' expects {name} operand, got {d(ot)}")
            return want
        if isinstance(e, Quantifier):
            self.push("quantifier")
            self.declare(Symbol(e.var, INT, "local", (e.line, e.col), self.scope.depth),
                         (e.line, e.col))
            bt = self.check_expr(e.body)
            if not is_ty(bt, BOOL):
                self.err((e.line, e.col),
                         f"quantifier body must be bool, got {d(bt)}")
            self.pop()
            return BOOL
        if isinstance(e, Binary):
            return self.check_binary(e)
        if isinstance(e, Index):
            return self.check_index(e)
        if isinstance(e, Store):
            return self.check_store(e)
        if isinstance(e, Call):
            return self.check_call(e, as_stmt=False)
        raise TypeError(f"неизвестный узел выражения: {e!r}")

    def check_binary(self, e: Binary):
        lt = self.check_expr(e.left)
        rt = self.check_expr(e.right)
        op, pos = e.op, (e.line, e.col)
        if op in ARITH or op in ORDER:
            if not (is_ty(lt, INT) and is_ty(rt, INT)):
                self.err(pos, f"operator '{op}' expects int operands, got {d(lt)} and {d(rt)}")
            return INT if op in ARITH else BOOL
        if op in LOGIC:
            if not (is_ty(lt, BOOL) and is_ty(rt, BOOL)):
                self.err(pos, f"operator '{op}' expects bool operands, got {d(lt)} and {d(rt)}")
            return BOOL
        if op in EQUALITY:
            if prune(lt) is VOID or prune(rt) is VOID or not unify(lt, rt):
                self.err(pos, f"operator '{op}' expects operands of the same type, got {d(lt)} and {d(rt)}")
            return BOOL
        raise ValueError(f"неизвестный оператор {op}")

    def check_index(self, e: Index):
        bt = self.check_expr(e.array)
        it = self.check_expr(e.index)
        b = prune(bt)
        if is_err(b):
            return ERR
        if not isinstance(b, Array):
            self.err(expr_start(e.array), f"cannot index {d(b)}")
            return ERR
        if not is_ty(it, INT):
            self.err(expr_start(e.index), f"array index must be int, got {d(it)}")
        return b.elem

    def check_store(self, e: Store):
        at = self.check_expr(e.array)
        it = self.check_expr(e.index)
        vt = self.check_expr(e.value)
        a = prune(at)
        if is_err(a):
            return ERR
        if not isinstance(a, Array):
            self.err(expr_start(e.array), f"cannot index {d(a)}")
            return ERR
        if not is_ty(it, INT):
            self.err(expr_start(e.index), f"array index must be int, got {d(it)}")
        self.require_assignable(a.elem, vt, e.value)
        return a

    def check_call(self, call: Call, as_stmt: bool):
        name = call.name
        arg_types = [self.check_expr(a) for a in call.args]      # аргументы проверяем всегда
        pos = (call.line, call.col)
        if name == "length":                                     # встроенная функция
            call.callee = "builtin (T[]) -> int"
            if len(call.args) != 1:
                self.err(pos, f"function 'length' expects 1 args, got {len(call.args)}")
            else:
                at = prune(arg_types[0])
                if not is_err(at) and not isinstance(at, Array):
                    self.err(expr_start(call.args[0]), f"call to 'length': argument 1: expected array, got {d(at)}")
            call.ty = INT
            return INT
        sig = self.funcs.get(name)
        if sig is None:
            key = ("func", name)
            if key not in self._reported:
                self._reported.add(key)
                self.err(pos, f"unknown function '{name}'")
            call.ty = ERR
            return ERR
        call.callee = f"{name}{sig}"
        if len(call.args) != len(sig.param_types):
            self.err(pos, f"function '{name}' expects {len(sig.param_types)} args, got {len(call.args)}")
        else:
            for i, (a, at, pt) in enumerate(zip(call.args, arg_types, sig.param_types), 1):
                if prune(at) is VOID or not unify(pt, at):
                    self.err(expr_start(a), f"call to '{name}': argument {i}: expected {d(pt)}, got {d(at)}")
        rt = sig.result_types
        ty = VOID if not rt else rt[0] if len(rt) == 1 else Multi(tuple(rt))
        if not as_stmt and isinstance(ty, Multi):
            self.err(pos, f"function '{name}' returns {len(rt)} values and cannot be used as an expression")
            ty = ERR
        call.ty = ty
        return ty


# ---------------------------------------------------------------------- публичный API

def check_program(program: Program, syntax: Optional[List[Diagnostic]] = None,
                  strict_params: bool = False) -> CheckResult:
    ck = Checker(program, strict_params=strict_params)
    ck.run()
    return CheckResult(program, syntax or [], ck.diags, ck.funcs, ck.scope_log, True)


def check_text(text: str, strict_params: bool = False) -> CheckResult:
    """Текст -> лексер -> парсер (HW2) -> семантика. Если есть синтаксические
    ошибки, AST частичный и семантика НЕ запускается (иначе — ложные «необъявленные» имена)."""
    res = parse(text)
    if not res.ok:
        return CheckResult(res.program, list(res.diagnostics), [], {}, [], False)
    return check_program(res.program, strict_params=strict_params)
