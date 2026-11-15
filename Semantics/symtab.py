from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ftypes import Type, prune


@dataclass
class Symbol:
    name: str
    type: Type
    kind: str
    pos: Tuple[int, int]
    depth: int

    def to_dict(self) -> dict:
        return {"kind": self.kind, "declared": f"{self.pos[0]}:{self.pos[1]}", "scope": self.depth}


class Scope:
    """Область видимости: словарь имён + ссылка на внешнюю область."""

    def __init__(self, parent: Optional["Scope"], label: str):
        self.parent = parent
        self.label = label
        self.depth = 1 if parent is None else parent.depth + 1
        self.symbols: Dict[str, Symbol] = {}

    def declare(self, sym: Symbol) -> Optional[Symbol]:
        old = self.symbols.get(sym.name)
        if old is not None:
            return old
        self.symbols[sym.name] = sym
        return None

    def lookup(self, name: str) -> Optional[Symbol]:
        scope = self
        while scope is not None:
            if name in scope.symbols:
                return scope.symbols[name]
            scope = scope.parent
        return None


@dataclass
class FuncSig:
    name: str
    param_names: List[str]
    param_types: List[Type]
    result_names: List[str]
    result_types: List[Type]
    pos: Tuple[int, int]

    @property
    def named_results(self) -> bool:
        return any(self.result_names)

    def result_str(self) -> str:
        r = self.result_types
        if not r:
            return "void"
        return str(prune(r[0])) if len(r) == 1 else "(" + ", ".join(str(prune(t)) for t in r) + ")"

    def __str__(self) -> str:
        return "(" + ", ".join(str(prune(t)) for t in self.param_types) + ") -> " + self.result_str()
