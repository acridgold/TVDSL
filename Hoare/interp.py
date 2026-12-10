"""Интерпретатор Funny для проверки спецификаций на конкретных входах (бонус HW6).

Не заменяет доказательство: на входах он лишь проверяет, что
  * при выполненном P программа не падает и в конце выполнено Q;
  * инварианты истинны в начале каждой итерации и на выходе из цикла;
  * variant неотрицателен и строго убывает.
"""
from typing import Dict, List

import proj_paths  # noqa: F401
from ast_nodes import (Assert, Assign, Assume, Binary, Block, BoolLit, Call, CallStmt, If, Index,
                       IntLit, Return, Store, Unary, Var, VarDecl, While)
from logic import ediv


class Fault(Exception):
    """Ошибка времени выполнения: индекс вне границ, деление на 0, чтение неинициализированной."""


class AssertFail(Exception):
    pass


class AssumeFail(Exception):
    """assume не выполнен: прогон не рассматривается (vacuous)."""


class FuelOut(Exception):
    pass


class LoopViolation(Exception):
    def __init__(self, kind, line, detail, env):
        super().__init__(f"{kind} (цикл, стр. {line}): {detail}")
        self.kind, self.line, self.detail, self.env = kind, line, detail, env


class _Return(Exception):
    def __init__(self, value):
        self.value = value


def _copy(v):
    return list(v) if isinstance(v, list) else v


class Machine:
    def __init__(self, funcs: Dict[str, object], fuel: int = 20000, check_loops: bool = True):
        self.funcs, self.fuel, self.check_loops = funcs, fuel, check_loops

    # ---- выражения -------------------------------------------------------------------------
    def eval(self, e, env):
        if isinstance(e, IntLit):
            return e.value
        if isinstance(e, BoolLit):
            return e.value
        if isinstance(e, Var):
            if e.name not in env:
                raise Fault(f"чтение неинициализированной переменной {e.name}")
            return env[e.name]
        if isinstance(e, Unary):
            v = self.eval(e.operand, env)
            return (not v) if e.op == "not" else -v
        if isinstance(e, Binary):
            op = e.op
            if op == "and":
                return bool(self.eval(e.left, env)) and bool(self.eval(e.right, env))
            if op == "or":
                return bool(self.eval(e.left, env)) or bool(self.eval(e.right, env))
            if op == "=>":
                return (not self.eval(e.left, env)) or bool(self.eval(e.right, env))
            a, b = self.eval(e.left, env), self.eval(e.right, env)
            if op == "+": return a + b
            if op == "-": return a - b
            if op == "*": return a * b
            if op == "/":
                if b == 0:
                    raise Fault("деление на ноль")
                return ediv(a, b)
            if op == "<": return a < b
            if op == "<=": return a <= b
            if op == ">": return a > b
            if op == ">=": return a >= b
            if op == "==": return a == b
            if op == "!=": return a != b
            raise ValueError(op)
        if isinstance(e, Index):
            a, i = self.eval(e.array, env), self.eval(e.index, env)
            if not 0 <= i < len(a):
                raise Fault(f"индекс {i} вне границ массива длины {len(a)}")
            return a[i]
        if isinstance(e, Store):
            a, i, v = self.eval(e.array, env), self.eval(e.index, env), self.eval(e.value, env)
            if not 0 <= i < len(a):
                raise Fault(f"индекс {i} вне границ массива длины {len(a)}")
            b = list(a)
            b[i] = v
            return b
        if isinstance(e, Call):
            args = [self.eval(a, env) for a in e.args]
            if e.name == "length":
                return len(args[0])
            return self.call(self.funcs[e.name], args)
        raise TypeError(e)

    # ---- операторы -------------------------------------------------------------------------
    def tick(self):
        self.fuel -= 1
        if self.fuel < 0:
            raise FuelOut("исчерпан лимит шагов")

    def exec(self, s, env):
        self.tick()
        if isinstance(s, Block):
            for x in s.stmts:
                self.exec(x, env)
        elif isinstance(s, VarDecl):
            if s.init is not None:
                env[s.name] = self.eval(s.init, env)
            else:
                env.pop(s.name, None)
        elif isinstance(s, Assign):
            env[s.target] = self.eval(s.value, env)
        elif isinstance(s, If):
            if self.eval(s.cond, env):
                self.exec(s.then, env)
            elif s.else_ is not None:
                self.exec(s.else_, env)
        elif isinstance(s, While):
            self._while(s, env)
        elif isinstance(s, Assert):
            if not self.eval(s.expr, env):
                raise AssertFail(f"assert нарушен (стр. {s.line})")
        elif isinstance(s, Assume):
            if not self.eval(s.expr, env):
                raise AssumeFail()
        elif isinstance(s, Return):
            v = self.eval(s.value, env) if s.value is not None else None
            raise _Return(v)
        elif isinstance(s, CallStmt):
            self.eval(s.call, env)
        else:
            raise TypeError(s)

    def _while(self, s, env):
        prev = None
        while True:
            self.tick()
            if self.check_loops:
                for k, inv in enumerate(s.invariants):
                    if not self.eval(inv, env):
                        raise LoopViolation("инвариант нарушен", s.line, f"invariant #{k + 1}", dict(env))
            if not self.eval(s.cond, env):
                break
            V = getattr(s, "variant", None)
            if V is not None and self.check_loops:
                val = self.eval(V, env)
                if val < 0:
                    raise LoopViolation("variant < 0", s.line, f"variant = {val}", dict(env))
                if prev is not None and val >= prev:
                    raise LoopViolation("variant не убывает", s.line, f"{prev} -> {val}", dict(env))
                prev = val
            self.exec(s.body, env)

    # ---- функции -------------------------------------------------------------------------------
    def run(self, norm, args: List):
        """Возвращает (env_в_конце, значение_return)."""
        env = {p: _copy(a) for (p, _), a in zip(norm.params, args)}
        ret = None
        try:
            self.exec(norm.body, env)
        except _Return as r:
            ret = r.value
            if len(norm.results) == 1 and norm.results[0][0] and ret is not None:
                env[norm.results[0][0]] = ret
        return env, ret

    def call(self, norm, args):
        env0 = {p: a for (p, _), a in zip(norm.params, args)}
        if not self.eval(norm.pre, env0):
            raise Fault(f"нарушено предусловие при вызове {norm.name}")
        env, ret = self.run(norm, args)
        names = [n for n, _ in norm.results]
        if not names:
            return None
        vals = [env[n] if n else ret for n in names]
        for n, v in zip(names, vals):
            if n and n not in env:
                raise Fault(f"результат {n} не присвоен")
        return vals[0] if len(vals) == 1 else tuple(vals)
