"""Слабейшие предусловия (wp) и генерация условий верификации (VC) для Funny.

Правила (Q — постусловие, `safe(e)` — условие определённости выражения e):

  wp(x = e, Q)            = safe(e) ∧ Q[x := e]                 (присваивание)
  wp(a[i] = e, Q)         = safe(store) ∧ Q[a := store(a, i, e)]  (то же, a[i]=e — сахар)
  wp(int x = e, Q)        = как присваивание;  wp(int x, Q) = Q   (x «свежая»)
  wp(S1; S2, Q)           = wp(S1, wp(S2, Q))                    (композиция)
  wp(if (c) S1 else S2,Q) = safe(c) ∧ (c ⇒ wp(S1,Q)) ∧ (¬c ⇒ wp(S2,Q));  без else: wp(S2,Q)=Q
  wp(assert e, Q)         = safe(e) ∧ e ∧ Q
  wp(assume e, Q)         = safe(e) ∧ (e ⇒ Q)
  wp(return e, Q)         = Post[r := e]    (Q отбрасывается: управление уходит из функции)
  wp(x = g(args), Q)      = safe(args) ∧ Pre_g[p := args] ∧ (Post_g[p := args, r := r'] ⇒ Q[x := r'])
  wp(while (c) inv I S,Q) = I   +  побочные VC:
        (I ∧ c) ⇒ wp(S, I)           сохранение инварианта
        (I ∧ ¬c) ⇒ Q                 выход из цикла
        I ⇒ safe(c)                  условие цикла определено
        (I ∧ c) ⇒ V ≥ 0 ;  (I ∧ c ∧ V = V0) ⇒ wp(S, V < V0)   завершаемость, если задан variant V

Главное VC функции:  Pre ⇒ wp(body, Post).
"""
from dataclasses import dataclass
from typing import Dict, List, Optional

import proj_paths  # noqa: F401
from ast_nodes import (Assert, Assign, Assume, Binary, Block, BoolLit, Call, CallStmt, If, Index,
                       IntLit, Return, Store, Unary, Var, VarDecl, While)
from logic import (AND, IMP, NOT, TRUE, conj, fmt, is_true, length_of, simplify, subst, user_calls)
from normalize import Norm


class Unsupported(Exception):
    pass


@dataclass
class Step:
    depth: int
    rule: str
    stmt: str
    line: int
    post: object          # Q
    pre: object           # wp(S, Q)
    note: str = ""


@dataclass
class VC:
    kind: str             # main | preserve | exit | guard | bounded | decrease
    title: str
    line: int
    formula: object
    id: str = ""


def stmt_text(s) -> str:
    if isinstance(s, VarDecl):
        head = f"{s.type or 'var'} {s.name}"
        return head + (f" = {fmt(s.init)}" if s.init is not None else "") + ";"
    if isinstance(s, Assign):
        if s.sugar and isinstance(s.value, Store):
            return f"{s.target}[{fmt(s.value.index)}] = {fmt(s.value.value)};"
        return f"{s.target} = {fmt(s.value)};"
    if isinstance(s, If):
        return f"if ({fmt(s.cond)}) ... else ..." if s.else_ is not None else f"if ({fmt(s.cond)}) ..."
    if isinstance(s, While):
        return f"while ({fmt(s.cond)}) ..."
    if isinstance(s, Assert):
        return f"assert {fmt(s.expr)};"
    if isinstance(s, Assume):
        return f"assume {fmt(s.expr)};"
    if isinstance(s, Return):
        return "return;" if s.value is None else f"return {fmt(s.value)};"
    if isinstance(s, CallStmt):
        return f"{fmt(s.call)};"
    return type(s).__name__


class WP:
    def __init__(self, norm: Norm, contracts: Dict[str, Norm]):
        self.norm = norm
        self.contracts = contracts
        self.steps: List[Step] = []
        self.vcs: List[VC] = []
        self.warnings: List[str] = []
        self.types: Dict[str, str] = dict(norm.types)
        self._quiet = 0
        self._n = 0

    # ---- служебное -------------------------------------------------------------------------

    def fresh(self, base: str, ty: str) -> str:
        while True:
            self._n += 1
            name = f"{base}_{self._n}"
            if name not in self.types:
                self.types[name] = ty
                return name

    def rec(self, d, rule, s, Q, P, note=""):
        if not self._quiet:
            self.steps.append(Step(d, rule, stmt_text(s), s.line, Q, P, note))
        return P

    def add_vc(self, kind, title, line, formula):
        if not self._quiet:
            self.vcs.append(VC(kind, title, line, formula))

    def no_calls(self, e):
        if user_calls(e):
            raise Unsupported("вызов функции внутри выражения: вынесите его в отдельный оператор `x = f(...);`")

    # ---- условие определённости ---------------------------------------------------------------

    def safe(self, e):
        """safe(e): выражение e не падает (индекс в границах, делитель ≠ 0). and/or — вычисляются лениво."""
        if isinstance(e, (IntLit, BoolLit, Var)):
            return TRUE
        if isinstance(e, Unary):
            return self.safe(e.operand)
        if isinstance(e, Binary):
            sl, sr = self.safe(e.left), self.safe(e.right)
            if e.op == "and":
                return AND(sl, IMP(e.left, sr))
            if e.op == "or":
                return AND(sl, IMP(NOT(e.left), sr))
            if e.op == "/":
                return conj([sl, sr, Binary("!=", e.right, IntLit(0))])
            return AND(sl, sr)
        if isinstance(e, (Index, Store)):
            bounds = AND(Binary("<=", IntLit(0), e.index), Binary("<", e.index, length_of(e.array)))
            parts = [self.safe(e.array), self.safe(e.index)]
            if isinstance(e, Store):
                parts.append(self.safe(e.value))
            return conj(parts + [bounds])
        if isinstance(e, Call):
            return conj([self.safe(a) for a in e.args])
        raise TypeError(e)

    # ---- wp операторов -----------------------------------------------------------------------------

    def wp(self, s, Q, d: int = 0):
        if isinstance(s, Block):
            cur = Q
            for st in reversed(s.stmts):
                cur = self.wp(st, cur, d)
            return cur
        if isinstance(s, VarDecl):
            if s.init is None:
                return self.rec(d, "decl", s, Q, Q, "x не инициализирована: любое значение; в wp не входит")
            return self._assign(s, s.name, s.init, Q, d)
        if isinstance(s, Assign):
            return self._assign(s, s.target, s.value, Q, d)
        if isinstance(s, CallStmt):
            return self.rec(d, "call", s, Q, self._call(None, s.call, Q))
        if isinstance(s, If):
            self.no_calls(s.cond)
            w1 = self.wp(s.then, Q, d + 1)
            w2 = self.wp(s.else_, Q, d + 1) if s.else_ is not None else Q
            P = AND(self.safe(s.cond), AND(IMP(s.cond, w1), IMP(NOT(s.cond), w2)))
            return self.rec(d, "if", s, Q, P)
        if isinstance(s, While):
            return self._while(s, Q, d)
        if isinstance(s, Assert):
            self.no_calls(s.expr)
            return self.rec(d, "assert", s, Q, conj([self.safe(s.expr), s.expr, Q]))
        if isinstance(s, Assume):
            self.no_calls(s.expr)
            return self.rec(d, "assume", s, Q, AND(self.safe(s.expr), IMP(s.expr, Q)))
        if isinstance(s, Return):
            return self._return(s, Q, d)
        raise Unsupported(f"оператор {type(s).__name__} не поддержан")

    def _assign(self, s, target, value, Q, d):
        if isinstance(value, Call) and value.name != "length":
            return self.rec(d, "call", s, Q, self._call(target, value, Q))
        self.no_calls(value)
        P = AND(self.safe(value), subst(Q, {target: value}))
        rule = "store" if isinstance(value, Store) else "assign"
        return self.rec(d, rule, s, Q, P)

    def _return(self, s, Q, d):
        post, res = self.norm.post, self.norm.results
        if s.value is None:
            return self.rec(d, "return", s, Q, post, "Q отбрасывается")
        self.no_calls(s.value)
        if len(res) == 1 and res[0][0]:
            body = subst(post, {res[0][0]: s.value})
        else:
            body = post
        return self.rec(d, "return", s, Q, AND(self.safe(s.value), body), "Q отбрасывается")

    def _call(self, target, call, Q):
        callee = self.contracts.get(call.name)
        if callee is None:
            raise Unsupported(f"неизвестная функция '{call.name}'")
        if len(call.args) != len(callee.params):
            raise Unsupported(f"неверное число аргументов в вызове '{call.name}'")
        if callee.modified_params:
            raise Unsupported(f"'{call.name}' изменяет параметры {sorted(callee.modified_params)}: "
                              "правило вызова для таких функций не поддержано")
        for a in call.args:
            self.no_calls(a)
        m = {p: a for (p, _), a in zip(callee.params, call.args)}
        pre = subst(callee.pre, m)
        named, ret_var = {}, None
        for rn, rt in callee.results:
            fv = self.fresh(f"{call.name}_{rn or 'ret'}", rt)
            ret_var = fv
            if rn:
                named[rn] = Var(fv)
        post = subst(callee.post, {**m, **named})
        if target is not None:
            if len(callee.results) != 1:
                raise Unsupported(f"'{call.name}' возвращает не одно значение")
            Q = subst(Q, {target: Var(ret_var)})
        return conj([conj([self.safe(a) for a in call.args]), pre, IMP(post, Q)])

    def _while(self, s, Q, d):
        self.no_calls(s.cond)
        if not s.invariants:
            self.warnings.append(f"строка {s.line}: у цикла нет invariant (взято true) — доказать, как правило, не удастся")
        I = conj(s.invariants)
        c = s.cond
        L = s.line
        Wb = self.wp(s.body, I, d + 1)
        sc = self.safe(c)
        if not is_true(sc):
            self.add_vc("guard", f"цикл (стр. {L}): условие определено", L, IMP(I, sc))
        self.add_vc("preserve", f"цикл (стр. {L}): инвариант сохраняется", L, IMP(AND(I, c), Wb))
        self.add_vc("exit", f"цикл (стр. {L}): по выходу из цикла следует Q", L, IMP(AND(I, NOT(c)), Q))
        V = getattr(s, "variant", None)
        if V is not None:
            v0 = Var(self.fresh("v0", "int"))
            self.add_vc("bounded", f"цикл (стр. {L}): variant ограничен снизу", L,
                        IMP(AND(I, c), Binary(">=", V, IntLit(0))))
            self._quiet += 1
            try:
                Wd = self.wp(s.body, Binary("<", V, v0), d + 1)
            finally:
                self._quiet -= 1
            self.add_vc("decrease", f"цикл (стр. {L}): variant строго убывает", L,
                        IMP(conj([I, c, Binary("==", V, v0)]), Wd))
        else:
            self.warnings.append(f"строка {L}: variant не задан — завершаемость цикла не проверяется")
        return self.rec(d, "while", s, Q, I, "wp цикла = инвариант; остальное — побочные VC")
