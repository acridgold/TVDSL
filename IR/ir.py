"""Модель трехадресного IR."""
from dataclasses import dataclass, field
from typing import Any, Optional

@dataclass
class Instruction:
    op: str
    dst: Optional[str] = None
    args: tuple = ()
    label: Optional[str] = None
    comment: str = ""
    line: int = 0
    col: int = 0

    def uses(self):
        # Все временные/переменные в args — строковые имена, но литералы
        # хранятся типизированными Python-значениями.
        result = set()
        for arg in self.args:
            if isinstance(arg, str) and (arg.startswith("%") or arg.startswith("@")):
                result.add(arg)
        return result

    def defs(self):
        return {self.dst} if self.dst and self.dst.startswith(("%", "@")) else set()

    def has_side_effect(self):
        return self.op in {
            "store", "call", "call_void", "print", "assert", "assume",
            "return", "jump", "branch", "label"
        }

    def to_dict(self):
        return {
            "op": self.op, "dst": self.dst, "args": list(self.args),
            "label": self.label, "line": self.line, "col": self.col,
            **({"comment": self.comment} if self.comment else {})
        }

    def __str__(self):
        if self.op == "label":
            return f"{self.label}:"
        if self.op == "jump":
            return f"  jump {self.args[0]}"
        if self.op == "branch":
            return f"  branch {self.args[0]}, {self.args[1]}, {self.args[2]}"
        if self.op == "return":
            return "  return" + (f" {self.args[0]}" if self.args else "")
        if self.op in ("call", "call_void"):
            prefix = f"{self.dst} = " if self.dst else ""
            return f"  {prefix}call {self.args[0]}({', '.join(map(str, self.args[1:]))})"
        if self.op in ("assert", "assume"):
            return f"  {self.op} {self.args[0]}"
        if self.op == "const":
            return f"  {self.dst} = {self.args[0]!r}"
        if self.op == "move":
            return f"  {self.dst} = {self.args[0]}"
        if self.dst:
            return f"  {self.dst} = {self.op} " + ", ".join(map(str, self.args))
        return f"  {self.op} " + ", ".join(map(str, self.args))

@dataclass
class BasicBlock:
    name: str
    instructions: list[Instruction] = field(default_factory=list)
    successors: set[str] = field(default_factory=set)
    predecessors: set[str] = field(default_factory=set)

    def __str__(self):
        body = "\n".join(str(i) for i in self.instructions)
        return f"{self.name}:\n{body}" if body else f"{self.name}:"

@dataclass
class FunctionIR:
    name: str
    params: list[str] = field(default_factory=list)
    instructions: list[Instruction] = field(default_factory=list)
    return_types: list[str] = field(default_factory=list)
    # Имена именованных результатов (`returns x: int`) — для неявного return
    # в конце тела и для JVM-обёртки.
    result_names: list[str] = field(default_factory=list)
    # Тип каждой переменной/временной IR (str(ftypes.Type)); нужен бэкенду,
    # потому что TAC-инструкции не несут типов.
    types: dict[str, str] = field(default_factory=dict)

    def to_dict(self):
        return {
            "name": self.name, "params": self.params,
            "return_types": self.return_types,
            "result_names": self.result_names,
            "types": self.types,
            "instructions": [i.to_dict() for i in self.instructions]
        }

@dataclass
class ModuleIR:
    functions: list[FunctionIR] = field(default_factory=list)

    def to_dict(self):
        return {"format": "funny-tac-v1",
                "functions": [f.to_dict() for f in self.functions]}
