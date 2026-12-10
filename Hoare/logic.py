"""Формулы HW6.

Формулы — это обычные выражения AST Funny (ast_nodes.Expr). К ним добавлена
одна «внутренняя» связка Binary('=>', p, q) — импликация (в грамматике Funny её
нет, VC-генератор строит её сам). Квантификаторов нет: все свободные переменные
условия верификации (VC) неявно связаны ∀ на верхнем уровне.

Здесь: конструкторы, подстановка Q[x := e], печать в синтаксисе Funny,
свободные переменные и упрощатель формул.
"""
from typing import Dict, List, Optional, Set

import proj_paths  # noqa: F401
from ast_nodes import Binary, BoolLit, Call, Index, IntLit, Store, Unary, Var

TRUE = BoolLit(True)
FALSE = BoolLit(False)

CMP_NEG = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}
CMP = set(CMP_NEG)
PREC = {"=>": 0, "or": 1, "and": 2, "==": 4, "!=": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
        "+": 5, "-": 5, "*": 6, "/": 6}


def is_true(e) -> bool:
    return isinstance(e, BoolLit) and e.value is True


def is_false(e) -> bool:
    return isinstance(e, BoolLit) and e.value is False


def is_int(e, v: Optional[int] = None) -> bool:
    return isinstance(e, IntLit) and (v is None or e.value == v)


# ---- конструкторы (минимально «умные»: только отбрасывают литерал true) ----------

def AND(a, b):
    if is_true(a):
        return b
    if is_true(b):
        return a
    return Binary("and", a, b)


def conj(xs) -> "Expr":
    out = TRUE
    for x in xs:
        out = AND(out, x)
    return out


def OR(a, b):
    return Binary("or", a, b)


def NOT(a):
    return Unary("not", a)


def IMP(a, b):
    return b if is_true(a) else Binary("=>", a, b)


def length_of(a):
    return Call("length", [a])


# ---- структурное сравнение (без позиций) -------------------------------------------

def skey(e):
    if isinstance(e, IntLit):
        return ("i", e.value)
    if isinstance(e, BoolLit):
        return ("b", e.value)
    if isinstance(e, Var):
        return ("v", e.name)
    if isinstance(e, Unary):
        return ("u", e.op, skey(e.operand))
    if isinstance(e, Binary):
        return ("B", e.op, skey(e.left), skey(e.right))
    if isinstance(e, Index):
        return ("x", skey(e.array), skey(e.index))
    if isinstance(e, Store):
        return ("s", skey(e.array), skey(e.index), skey(e.value))
    if isinstance(e, Call):
        return ("c", e.name, tuple(skey(a) for a in e.args))
    raise TypeError(f"не выражение: {e!r}")


def same(a, b) -> bool:
    return skey(a) == skey(b)


# ---- подстановка и свободные переменные -------------------------------------------------

def subst(e, m: Dict[str, "Expr"]):
    """Одновременная подстановка Q[x1 := e1, ..., xn := en] (захвата нет: связывающих конструкций нет)."""
    if isinstance(e, Var):
        return m.get(e.name, e)
    if isinstance(e, (IntLit, BoolLit)):
        return e
    if isinstance(e, Unary):
        return Unary(e.op, subst(e.operand, m))
    if isinstance(e, Binary):
        return Binary(e.op, subst(e.left, m), subst(e.right, m))
    if isinstance(e, Index):
        return Index(subst(e.array, m), subst(e.index, m))
    if isinstance(e, Store):
        return Store(subst(e.array, m), subst(e.index, m), subst(e.value, m))
    if isinstance(e, Call):
        return Call(e.name, [subst(a, m) for a in e.args])
    raise TypeError(f"не выражение: {e!r}")


def free_vars(e) -> Set[str]:
    if isinstance(e, Var):
        return {e.name}
    if isinstance(e, (IntLit, BoolLit)):
        return set()
    if isinstance(e, Unary):
        return free_vars(e.operand)
    if isinstance(e, Binary):
        return free_vars(e.left) | free_vars(e.right)
    if isinstance(e, Index):
        return free_vars(e.array) | free_vars(e.index)
    if isinstance(e, Store):
        return free_vars(e.array) | free_vars(e.index) | free_vars(e.value)
    if isinstance(e, Call):
        out: Set[str] = set()
        for a in e.args:
            out |= free_vars(a)
        return out
    raise TypeError(f"не выражение: {e!r}")


def user_calls(e) -> List[Call]:
    """Вызовы пользовательских функций внутри выражения (встроенный length не считается)."""
    if isinstance(e, Call):
        out = [e] if e.name != "length" else []
        for a in e.args:
            out += user_calls(a)
        return out
    if isinstance(e, Unary):
        return user_calls(e.operand)
    if isinstance(e, Binary):
        return user_calls(e.left) + user_calls(e.right)
    if isinstance(e, Index):
        return user_calls(e.array) + user_calls(e.index)
    if isinstance(e, Store):
        return user_calls(e.array) + user_calls(e.index) + user_calls(e.value)
    return []


# ---- печать в синтаксисе Funny ----------------------------------------------------------------

def fmt(e, ctx: int = 0) -> str:
    s, p = _fmt(e)
    return f"({s})" if p < ctx else s


def _fmt(e):
    if isinstance(e, IntLit):
        return (str(e.value), 9) if e.value >= 0 else (str(e.value), 7)
    if isinstance(e, BoolLit):
        return ("true" if e.value else "false", 9)
    if isinstance(e, Var):
        return (e.name, 9)
    if isinstance(e, Index):
        return (f"{fmt(e.array, 8)}[{fmt(e.index)}]", 8)
    if isinstance(e, Store):
        return (f"store({fmt(e.array)}, {fmt(e.index)}, {fmt(e.value)})", 8)
    if isinstance(e, Call):
        return (f"{e.name}({', '.join(fmt(a) for a in e.args)})", 8)
    if isinstance(e, Unary):
        if e.op == "-":
            return (f"-{fmt(e.operand, 8)}", 7)
        return (f"not {fmt(e.operand, 3)}", 3)
    if isinstance(e, Binary):
        p = PREC[e.op]
        if e.op == "=>":
            l, r = fmt(e.left, p + 1), fmt(e.right, p)
        elif e.op in CMP:
            l, r = fmt(e.left, p + 1), fmt(e.right, p + 1)
        else:
            l, r = fmt(e.left, p), fmt(e.right, p + 1)
        return (f"{l} {e.op} {r}", p)
    raise TypeError(f"не выражение: {e!r}")


# ---- упрощатель --------------------------------------------------------------------------------------

def ediv(a: int, b: int) -> int:
    """Целочисленное деление Funny (принято в HW6): евклидово, остаток всегда в [0, |b|)."""
    r = a % abs(b)
    return (a - r) // b


def _conjuncts(x, op):
    if isinstance(x, Binary) and x.op == op:
        return _conjuncts(x.left, op) + _conjuncts(x.right, op)
    return [x]


def _fold(op, a, b):
    if op == "+":
        return IntLit(a + b)
    if op == "-":
        return IntLit(a - b)
    if op == "*":
        return IntLit(a * b)
    if op == "/":
        return IntLit(ediv(a, b)) if b != 0 else None
    table = {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "==": a == b, "!=": a != b}
    return BoolLit(table[op]) if op in table else None


def _ctx(e, facts):
    """Внутри конъюнкции/следствия уже известные подформулы заменяются на true."""
    if skey(e) in facts:
        return TRUE
    if isinstance(e, Binary) and e.op in ("and", "or", "=>"):
        return Binary(e.op, _ctx(e.left, facts), _ctx(e.right, facts))
    if isinstance(e, Unary) and e.op == "not":
        return Unary("not", _ctx(e.operand, facts))
    return e


_USE_CTX = [True]


def simplify(e, ctx: bool = True):
    """Упрощение формулы. ctx=False — только локальные правила (true/false, свёртка констант,
    select-over-store); ctx=True дополнительно использует уже известные конъюнкты/антецедент."""
    _USE_CTX[0] = ctx
    cur = e
    for _ in range(8):
        nxt = _simp(cur)
        if skey(nxt) == skey(cur):
            return nxt
        cur = nxt
    return cur


def _simp(e):
    if isinstance(e, (IntLit, BoolLit, Var)):
        return e
    if isinstance(e, Unary):
        x = _simp(e.operand)
        if e.op == "-":
            if isinstance(x, IntLit):
                return IntLit(-x.value)
            if isinstance(x, Unary) and x.op == "-":
                return x.operand
            return Unary("-", x)
        if is_true(x):
            return FALSE
        if is_false(x):
            return TRUE
        if isinstance(x, Unary) and x.op == "not":
            return x.operand
        if isinstance(x, Binary) and x.op in CMP_NEG:
            return Binary(CMP_NEG[x.op], x.left, x.right)
        return Unary("not", x)
    if isinstance(e, Index):
        a, i = _simp(e.array), _simp(e.index)
        if isinstance(a, Store):
            if same(a.index, i):
                return a.value
            if isinstance(a.index, IntLit) and isinstance(i, IntLit) and a.index.value != i.value:
                return _simp(Index(a.array, i))
        return Index(a, i)
    if isinstance(e, Store):
        return Store(_simp(e.array), _simp(e.index), _simp(e.value))
    if isinstance(e, Call):
        args = [_simp(a) for a in e.args]
        if e.name == "length" and len(args) == 1 and isinstance(args[0], Store):
            return _simp(Call("length", [args[0].array]))     # length(store(a,i,v)) = length(a)
        return Call(e.name, args)
    if isinstance(e, Binary):
        l, r, op = _simp(e.left), _simp(e.right), e.op
        if op in ("and", "or"):
            unit, zero = (is_true, is_false) if op == "and" else (is_false, is_true)
            parts, seen = [], set()
            for p in _conjuncts(l, op) + _conjuncts(r, op):
                if unit(p):
                    continue
                if zero(p):
                    return p
                k = skey(p)
                if k not in seen:
                    seen.add(k)
                    parts.append(p)
            if op == "and" and _USE_CTX[0]:      # слева направо: известные конъюнкты в следующих — true
                facts, new = set(), []
                for p in parts:
                    p2 = _simp(_ctx(p, facts))
                    if is_false(p2):
                        return p2
                    for c in _conjuncts(p2, "and"):
                        if not is_true(c):
                            k = skey(c)
                            if k not in facts:
                                facts.add(k)
                                new.append(c)
                parts = new
            if not parts:
                return TRUE if op == "and" else FALSE
            out = parts[0]
            for p in parts[1:]:
                out = Binary(op, out, p)
            return out
        if op == "=>":
            if is_true(l) or is_true(r) or same(l, r):
                return r if is_true(l) else TRUE
            if is_false(l):
                return TRUE
            if is_false(r):
                return _simp(Unary("not", l))
            r2 = _simp(_ctx(r, {skey(c) for c in _conjuncts(l, "and")})) if _USE_CTX[0] else r
            if is_true(r2):
                return TRUE
            return Binary("=>", l, r2)
        if isinstance(l, IntLit) and isinstance(r, IntLit):
            v = _fold(op, l.value, r.value)
            if v is not None:
                return v
        if op == "+":
            if is_int(r, 0):
                return l
            if is_int(l, 0):
                return r
        if op == "-":
            if is_int(r, 0):
                return l
            if same(l, r):
                return IntLit(0)
            if is_int(l, 0):
                return _simp(Unary("-", r))
        if op == "*":
            if is_int(l, 0) or is_int(r, 0):
                return IntLit(0)
            if is_int(r, 1):
                return l
            if is_int(l, 1):
                return r
        if op in CMP and same(l, r):
            return TRUE if op in ("==", "<=", ">=") else FALSE
        return Binary(op, l, r)
    raise TypeError(f"не выражение: {e!r}")
