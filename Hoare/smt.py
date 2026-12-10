"""Необязательная проверка VC решателем z3 (pip install z3-solver). Без z3 модуль просто сообщает «n/a».

Массив моделируется парой (Array(Int, T), длина); length(store(a,i,v)) = length(a),
длина любого массива ≥ 0. Деление `/` — целочисленное z3 (евклидово, как в logic.ediv).
"""
from typing import Dict

import proj_paths  # noqa: F401
from ast_nodes import Binary, BoolLit, Call, Index, IntLit, Store, Unary, Var
from logic import free_vars

try:
    import z3
except ImportError:      # pragma: no cover
    z3 = None


def available() -> bool:
    return z3 is not None


class _Tr:
    def __init__(self, types: Dict[str, str]):
        self.types, self.vars, self.facts = types, {}, []

    def var(self, name):
        if name not in self.vars:
            ty = self.types.get(name, "int")
            if ty == "bool":
                self.vars[name] = z3.Bool(name)
            elif ty.endswith("[]"):
                elem = z3.BoolSort() if ty.startswith("bool") else z3.IntSort()
                ln = z3.Int(name + "__len")
                self.facts.append(ln >= 0)
                self.vars[name] = (z3.Array(name, z3.IntSort(), elem), ln)
            else:
                self.vars[name] = z3.Int(name)
        return self.vars[name]

    def tr(self, e):
        if isinstance(e, IntLit):
            return z3.IntVal(e.value)
        if isinstance(e, BoolLit):
            return z3.BoolVal(e.value)
        if isinstance(e, Var):
            return self.var(e.name)
        if isinstance(e, Unary):
            x = self.tr(e.operand)
            return z3.Not(x) if e.op == "not" else -x
        if isinstance(e, Binary):
            a, b, op = self.tr(e.left), self.tr(e.right), e.op
            if isinstance(a, tuple) or isinstance(b, tuple):
                raise NotImplementedError("сравнение массивов")
            return {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "/": lambda: a / b,
                    "<": lambda: a < b, "<=": lambda: a <= b, ">": lambda: a > b, ">=": lambda: a >= b,
                    "==": lambda: a == b, "!=": lambda: a != b, "and": lambda: z3.And(a, b),
                    "or": lambda: z3.Or(a, b), "=>": lambda: z3.Implies(a, b)}[op]()
        if isinstance(e, Index):
            arr, _ = self.tr(e.array)
            return z3.Select(arr, self.tr(e.index))
        if isinstance(e, Store):
            arr, ln = self.tr(e.array)
            return (z3.Store(arr, self.tr(e.index), self.tr(e.value)), ln)
        if isinstance(e, Call) and e.name == "length":
            return self.tr(e.args[0])[1]
        raise NotImplementedError(f"{type(e).__name__}")


def prove(formula, types: Dict[str, str], timeout_ms: int = 5000) -> dict:
    if z3 is None:
        return {"status": "n/a", "detail": "z3 не установлен"}
    try:
        t = _Tr(types)
        for n in sorted(free_vars(formula)):
            t.var(n)
        f = t.tr(formula)
    except NotImplementedError as ex:
        return {"status": "n/a", "detail": f"не поддержано: {ex}"}
    s = z3.Solver()
    s.set("timeout", timeout_ms)
    s.add(*t.facts)
    s.add(z3.Not(f))
    r = s.check()
    if r == z3.unsat:
        return {"status": "proved", "detail": ""}
    if r == z3.sat:
        return {"status": "counterexample", "detail": str(s.model())}
    return {"status": "unknown", "detail": "таймаут/не решено"}
