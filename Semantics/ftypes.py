from dataclasses import dataclass
from typing import Tuple


class Type:
    pass


@dataclass(frozen=True)
class Prim(Type):
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class Array(Type):
    elem: Type

    def __str__(self) -> str:
        return f"{self.elem}[]"


@dataclass(frozen=True)
class Multi(Type):
    items: Tuple[Type, ...]

    def __str__(self) -> str:
        return "(" + ", ".join(str(t) for t in self.items) + ")"


class ErrorType(Type):
    def __str__(self) -> str:
        return "<error>"


class TVar(Type):
    ref: Type = None

    def __init__(self):
        self.ref = None

    def __str__(self) -> str:
        return str(self.ref) if self.ref is not None else "?"


INT = Prim("int")
BOOL = Prim("bool")
VOID = Prim("void")
ERR = ErrorType()


def prune(t: Type) -> Type:
    while isinstance(t, TVar) and t.ref is not None:
        t = t.ref
    return t


def is_err(t: Type) -> bool:
    return isinstance(prune(t), ErrorType)


def unify(a: Type, b: Type) -> bool:
    a, b = prune(a), prune(b)
    if isinstance(a, ErrorType) or isinstance(b, ErrorType):
        return True
    if isinstance(a, TVar):
        if a is not b:
            a.ref = b
        return True
    if isinstance(b, TVar):
        b.ref = a
        return True
    if isinstance(a, Array) and isinstance(b, Array):
        return unify(a.elem, b.elem)
    return a == b


def type_from_name(name: str):
    if name is None:
        return None
    base, arr = (name[:-2], True) if name.endswith("[]") else (name, False)
    prim = {"int": INT, "bool": BOOL}.get(base)
    if prim is None:
        return None
    return Array(prim) if arr else prim
