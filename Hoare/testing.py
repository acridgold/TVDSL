"""Проверки на конечных областях (бонус HW6). Это НЕ доказательство.

check_contract — запускает функцию на множестве входов, проверяет P ⇒ (нет падений ∧ Q ∧ инварианты ∧ variant).
check_vc       — перебирает значения свободных переменных VC на малой области и ищет контрпример.
"""
import itertools
import random
from typing import Dict, List, Optional

import proj_paths  # noqa: F401
from ast_nodes import Call, Index, Store
from interp import AssertFail, AssumeFail, Fault, FuelOut, LoopViolation, Machine
from logic import free_vars

INTS = list(range(-3, 6))
ELEMS = list(range(-2, 3))


def domain(ty: str) -> List:
    if ty == "bool":
        return [False, True]
    if ty == "int[]":
        return [list(t) for n in range(4) for t in itertools.product(ELEMS, repeat=n)]
    if ty == "bool[]":
        return [list(t) for n in range(3) for t in itertools.product([False, True], repeat=n)]
    return INTS


def assignments(names: List[str], doms: List[List], cap: int, seed: int = 0):
    total = 1
    for d in doms:
        total *= len(d)
    if total <= cap:
        for vals in itertools.product(*doms):
            yield dict(zip(names, vals))
    else:
        rng = random.Random(seed)
        for _ in range(cap):
            yield {n: rng.choice(d) for n, d in zip(names, doms)}


def guess_type(name: str, e) -> str:
    """Запасной вариант, если тип переменной неизвестен: массив, если её индексируют/берут length."""
    def walk(x):
        if isinstance(x, (Index, Store)) and getattr(x.array, "name", None) == name:
            return True
        if isinstance(x, Call) and x.name == "length" and getattr(x.args[0], "name", None) == name:
            return True
        return any(walk(v) for f in getattr(x, "__dataclass_fields__", {}) for v in
                   ([getattr(x, f)] if not isinstance(getattr(x, f), list) else getattr(x, f))
                   if hasattr(v, "__dataclass_fields__"))
    return "int[]" if walk(e) else "int"


def check_vc(formula, types: Dict[str, str], funcs, cap: int = 40000) -> dict:
    names = sorted(free_vars(formula))
    doms = [domain(types.get(n) or guess_type(n, formula)) for n in names]
    m = Machine(funcs, check_loops=False)
    n = 0
    for env in assignments(names, doms, cap):
        n += 1
        try:
            ok = bool(m.eval(formula, env))
        except Fault as ex:
            return {"checked": n, "valid": False, "cex": env, "why": f"не определено: {ex}"}
        if not ok:
            return {"checked": n, "valid": False, "cex": env, "why": "формула ложна"}
    return {"checked": n, "valid": True, "cex": None, "why": ""}


def check_contract(norm, funcs, cap: int = 5000, seed: int = 0, fuel: int = 20000) -> dict:
    names = [p for p, _ in norm.params]
    doms = [domain(t) for _, t in norm.params]
    rep = {"cases": 0, "pre_ok": 0, "passed": 0, "assume_skipped": 0, "failures": []}
    for env0 in assignments(names, doms, cap, seed):
        rep["cases"] += 1
        m = Machine(funcs, fuel=fuel)
        try:
            if not m.eval(norm.pre, env0):
                continue
        except Fault:
            continue
        rep["pre_ok"] += 1
        args = [env0[p] for p in names]
        try:
            env, _ = m.run(norm, args)
            if not m.eval(norm.post, env):
                raise AssertFail("постусловие Q ложно")
            rep["passed"] += 1
        except AssumeFail:
            rep["assume_skipped"] += 1
        except (Fault, AssertFail, FuelOut, LoopViolation) as ex:
            if len(rep["failures"]) < 5:
                rep["failures"].append({"input": env0, "error": f"{type(ex).__name__}: {ex}"})
    rep["ok"] = not rep["failures"]
    return rep
