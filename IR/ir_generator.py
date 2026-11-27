"""Генерация трехадресного кода из аннотированного AST HW3."""
from .ir import Instruction, FunctionIR, ModuleIR

def _type_name(ty):
    if ty is None:
        return "unknown"
    return str(ty)

class IRGenerator:
    def __init__(self):
        self.code = []
        self.temp_id = 0
        self.label_id = 0
        self.loop_stack = []

    @staticmethod
    def symbol_name(name, sym=None, fallback_pos=None):
        # Стабильный в рамках исходного файла идентификатор: позиция объявления.
        pos = getattr(sym, "pos", None) if sym is not None else fallback_pos
        suffix = f"{pos[0]}:{pos[1]}" if pos else "global"
        return f"@{name}#{suffix}"

    def temp(self):
        self.temp_id += 1
        return f"%t{self.temp_id}"

    def label(self, prefix="L"):
        self.label_id += 1
        return f"{prefix}{self.label_id}"

    def emit(self, op, dst=None, args=(), node=None, comment=""):
        self.code.append(Instruction(
            op, dst, tuple(args), line=getattr(node, "line", 0),
            col=getattr(node, "col", 0), comment=comment
        ))

    def mark(self, label, node=None):
        self.code.append(Instruction("label", label=label,
                                     line=getattr(node, "line", 0),
                                     col=getattr(node, "col", 0)))

    def expr(self, node):
        from ast_nodes import IntLit, BoolLit, Var, Unary, Binary, Index, Store, Call
        if isinstance(node, IntLit):
            t = self.temp(); self.emit("const", t, (node.value,), node); return t
        if isinstance(node, BoolLit):
            t = self.temp(); self.emit("const", t, (node.value,), node); return t
        if isinstance(node, Var):
            # Имена символов уникализируются идентификатором объекта Symbol.
            sym = getattr(node, "sym", None)
            name = self.symbol_name(node.name, sym, (node.line, node.col))
            t = self.temp(); self.emit("move", t, (name,), node); return t
        if isinstance(node, Unary):
            a = self.expr(node.operand)
            t = self.temp(); self.emit("neg" if node.op == "-" else "not", t, (a,), node); return t
        if isinstance(node, Binary):
            # and/or в Funny представлены обычными булевыми операциями.
            a, b = self.expr(node.left), self.expr(node.right)
            t = self.temp()
            op = {"and": "and", "or": "or"}.get(node.op, node.op)
            self.emit(op, t, (a, b), node); return t
        if isinstance(node, Index):
            arr, idx = self.expr(node.array), self.expr(node.index)
            t = self.temp(); self.emit("load", t, (arr, idx), node); return t
        if isinstance(node, Store):
            arr, idx, val = self.expr(node.array), self.expr(node.index), self.expr(node.value)
            t = self.temp(); self.emit("store", t, (arr, idx, val), node); return t
        if isinstance(node, Call):
            args = [self.expr(a) for a in node.args]
            t = self.temp()
            if _type_name(getattr(node, "ty", None)) == "void":
                self.emit("call_void", None, (node.name, *args), node)
                return "void"
            self.emit("call", t, (node.name, *args), node)
            return t
        raise TypeError(f"Неподдерживаемое выражение IR: {type(node).__name__}")

    def stmt(self, node):
        from ast_nodes import (Block, VarDecl, Assign, If, While, Assert, Assume,
                               Return, CallStmt)
        if isinstance(node, Block):
            for s in node.stmts: self.stmt(s)
        elif isinstance(node, VarDecl):
            if node.init is not None:
                value = self.expr(node.init)
                sym = getattr(node, "sym", None)
                target = self.symbol_name(node.name, sym, getattr(node, "name_pos", (node.line, node.col)))
                self.emit("move", target, (value,), node)
        elif isinstance(node, Assign):
            value = self.expr(node.value)
            if node.sugar:
                # Store сам по себе возвращает обновлённый массив; сохраняем его.
                sym = getattr(node, "sym", None)
                target = self.symbol_name(node.target, sym, (node.line, node.col))
                self.emit("move", target, (value,), node)
            else:
                sym = getattr(node, "sym", None)
                target = self.symbol_name(node.target, sym, (node.line, node.col))
                self.emit("move", target, (value,), node)
        elif isinstance(node, If):
            cond = self.expr(node.cond)
            then_l, else_l, end_l = self.label("if_then"), self.label("if_else"), self.label("if_end")
            self.emit("branch", args=(cond, then_l, else_l if node.else_ else end_l), node=node)
            self.mark(then_l, node); self.stmt(node.then); self.emit("jump", args=(end_l,), node=node)
            if node.else_ is not None:
                self.mark(else_l, node); self.stmt(node.else_); self.emit("jump", args=(end_l,), node=node)
            self.mark(end_l, node)
        elif isinstance(node, While):
            head, body, end = self.label("while_head"), self.label("while_body"), self.label("while_end")
            self.mark(head, node)
            cond = self.expr(node.cond)
            self.emit("branch", args=(cond, body, end), node=node)
            self.mark(body, node)
            self.loop_stack.append((head, end))
            self.stmt(node.body)
            self.loop_stack.pop()
            self.emit("jump", args=(head,), node=node)
            self.mark(end, node)
        elif isinstance(node, Assert):
            self.emit("assert", args=(self.expr(node.expr),), node=node)
        elif isinstance(node, Assume):
            self.emit("assume", args=(self.expr(node.expr),), node=node)
        elif isinstance(node, Return):
            self.emit("return", args=(() if node.value is None else (self.expr(node.value),)), node=node)
        elif isinstance(node, CallStmt):
            self.expr(node.call)
        else:
            raise TypeError(f"Неподдерживаемый оператор IR: {type(node).__name__}")

    def generate(self, program):
        module = ModuleIR()
        for fn in program.functions:
            self.code, self.temp_id, self.label_id = [], 0, 0
            params = []
            for p in fn.params:
                sym = getattr(p, "sym", None)
                params.append(self.symbol_name(p.name, sym, (p.line, p.col)))
            self.stmt(fn.body)
            # Не добавляем return автоматически: семантика Funny не гарантирует
            # обязательный явный return для функций без результата.
            module.functions.append(FunctionIR(fn.name, params, list(self.code),
                                               [_type_name(getattr(r, "ty", None)) for r in fn.returns]))
        return module

def generate_ir(program):
    return IRGenerator().generate(program)
