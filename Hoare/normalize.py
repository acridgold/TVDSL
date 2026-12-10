"""Нормализация функции перед вычислением wp.

1. Затенение имён (вложенные `int x` с тем же именем) снимается переименованием:
   каждое объявление получает уникальное имя в пределах функции (x, x_1, x_2, ...).
   Тогда подстановка Q[x := e] не путает разные переменные.
2. Собираются типы всех имён (нужны проверкам на конечных областях и SMT).
3. К циклам привязывается необязательный `// variant: <выражение>` (условие завершения;
   в грамматике Funny слова variant нет — поэтому это комментарий, см. REPORT.md).
"""
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

import proj_paths  # noqa: F401
from ast_nodes import (Assert, Assign, Assume, Binary, Block, BoolLit, Call, CallStmt, Function,
                       If, Index, IntLit, Return, Store, Unary, Var, VarDecl, While)
from funny_parser import parse
from logic import TRUE, conj

VARIANT_RE = re.compile(r"//\s*variant:\s*(.+?)\s*$")


def extract_variants(source: str) -> Dict[int, str]:
    """номер строки (с 1) -> текст выражения из комментария `// variant: ...`."""
    out = {}
    for n, line in enumerate(source.split("\n"), 1):
        m = VARIANT_RE.search(line)
        if m:
            out[n] = m.group(1)
    return out


def parse_expr_text(text: str):
    res = parse(f"function _v() requires {text} {{ }}")
    if not res.ok:
        raise ValueError(f"не разобрано выражение variant: {text!r}: {res.diagnostics[0]}")
    return res.program.functions[0].requires[0]


@dataclass
class Norm:
    name: str
    params: List[Tuple[str, str]]
    results: List[Tuple[str, str]]          # имя может быть "" (анонимный результат)
    pre: object
    post: object
    body: Block
    types: Dict[str, str]
    modified_params: Set[str]
    line: int


def _names(node, out: Set[str]) -> None:
    if isinstance(node, (Var,)):
        out.add(node.name)
    elif isinstance(node, VarDecl):
        out.add(node.name)
    elif isinstance(node, Assign):
        out.add(node.target)
    if hasattr(node, "__dataclass_fields__"):
        for f in node.__dataclass_fields__:
            v = getattr(node, f)
            if isinstance(v, list):
                for x in v:
                    _names(x, out)
            elif hasattr(v, "__dataclass_fields__"):
                _names(v, out)


def _assigned(node, out: Set[str]) -> None:
    if isinstance(node, Assign):
        out.add(node.target)
    if hasattr(node, "__dataclass_fields__"):
        for f in node.__dataclass_fields__:
            v = getattr(node, f)
            if isinstance(v, list):
                for x in v:
                    _assigned(x, out)
            elif hasattr(v, "__dataclass_fields__"):
                _assigned(v, out)


def normalize(fn: Function, variants: Optional[Dict[int, str]] = None) -> Norm:
    variants = variants or {}
    taken: Set[str] = set()
    _names(fn, taken)
    used: Set[str] = {p.name for p in fn.params} | {r.name for r in fn.returns if r.name}
    types: Dict[str, str] = {p.name: p.type or "int" for p in fn.params}
    types.update({r.name: r.type or "int" for r in fn.returns if r.name})

    def fresh(base: str) -> str:
        k = 1
        while f"{base}_{k}" in taken or f"{base}_{k}" in used:
            k += 1
        n = f"{base}_{k}"
        used.add(n)
        taken.add(n)
        return n

    def R(e, env):
        if isinstance(e, Var):
            return Var(env.get(e.name, e.name), line=e.line, col=e.col)
        if isinstance(e, (IntLit, BoolLit)):
            return e
        if isinstance(e, Unary):
            return Unary(e.op, R(e.operand, env), line=e.line, col=e.col)
        if isinstance(e, Binary):
            return Binary(e.op, R(e.left, env), R(e.right, env), line=e.line, col=e.col)
        if isinstance(e, Index):
            return Index(R(e.array, env), R(e.index, env), line=e.line, col=e.col)
        if isinstance(e, Store):
            return Store(R(e.array, env), R(e.index, env), R(e.value, env), line=e.line, col=e.col)
        if isinstance(e, Call):
            return Call(e.name, [R(a, env) for a in e.args], line=e.line, col=e.col)
        raise TypeError(e)

    def S(s, env):
        if isinstance(s, Block):
            sub = dict(env)
            return Block([S(x, sub) for x in s.stmts], line=s.line, col=s.col)
        if isinstance(s, VarDecl):
            init = R(s.init, env) if s.init is not None else None
            new = fresh(s.name) if s.name in used else s.name
            used.add(new)
            env[s.name] = new
            ty = s.type
            if ty is None:
                t = getattr(s, "ty", None)
                ty = str(t) if t is not None and str(t) not in ("?", "<error>") else "int"
            types[new] = ty
            return VarDecl(s.type, new, init, line=s.line, col=s.col)
        if isinstance(s, Assign):
            return Assign(env.get(s.target, s.target), R(s.value, env), sugar=s.sugar, line=s.line, col=s.col)
        if isinstance(s, If):
            return If(R(s.cond, env), S(s.then, dict(env)),
                      S(s.else_, dict(env)) if s.else_ is not None else None, line=s.line, col=s.col)
        if isinstance(s, While):
            w = While(R(s.cond, env), [R(i, env) for i in s.invariants], S(s.body, dict(env)),
                      line=s.line, col=s.col)
            text = variants.get(s.line - 1) or variants.get(s.line)
            w.variant = R(parse_expr_text(text), env) if text else None
            return w
        if isinstance(s, Assert):
            return Assert(R(s.expr, env), line=s.line, col=s.col)
        if isinstance(s, Assume):
            return Assume(R(s.expr, env), line=s.line, col=s.col)
        if isinstance(s, Return):
            return Return(R(s.value, env) if s.value is not None else None, line=s.line, col=s.col)
        if isinstance(s, CallStmt):
            return CallStmt(R(s.call, env), line=s.line, col=s.col)
        raise TypeError(s)

    body = S(fn.body, {})
    assigned: Set[str] = set()
    _assigned(body, assigned)
    return Norm(
        name=fn.name,
        params=[(p.name, p.type or "int") for p in fn.params],
        results=[(r.name, r.type or "int") for r in fn.returns],
        pre=conj(fn.requires), post=conj(fn.ensures), body=body, types=types,
        modified_params=assigned & {p.name for p in fn.params}, line=fn.line)
