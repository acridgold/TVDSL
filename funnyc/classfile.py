"""Минимальный писатель JVM class-файлов (без javac и внешних библиотек).

Формат: class file major version 49 (Java 5). Для версий >= 50 JVM требует
StackMapTable; версия 49 проверяется старым inference-verifier'ом, поэтому
валидный байт-код можно генерировать без вычисления stack map frames.
Java 8+ (включая 21) загружает такие классы.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field


class ConstantPool:
    def __init__(self):
        self.entries: list[bytes] = [b""]
        self._index: dict[tuple, int] = {}

    def _add(self, key, payload: bytes) -> int:
        if key in self._index:
            return self._index[key]
        idx = len(self.entries)
        if idx > 0xFFFF:
            raise ValueError("constant pool overflow")
        self.entries.append(payload)
        self._index[key] = idx
        return idx

    def utf8(self, s: str) -> int:
        b = s.encode("utf-8")
        return self._add(("utf8", s), b"\x01" + struct.pack(">H", len(b)) + b)

    def integer(self, v: int) -> int:
        return self._add(("int", v), b"\x03" + struct.pack(">i", v))

    def class_(self, name: str) -> int:
        n = self.utf8(name)
        return self._add(("class", name), b"\x07" + struct.pack(">H", n))

    def string(self, s: str) -> int:
        n = self.utf8(s)
        return self._add(("string", s), b"\x08" + struct.pack(">H", n))

    def name_type(self, name: str, desc: str) -> int:
        n, d = self.utf8(name), self.utf8(desc)
        return self._add(("nt", name, desc),
                         b"\x0c" + struct.pack(">HH", n, d))

    def fieldref(self, owner: str, name: str, desc: str) -> int:
        c, nt = self.class_(owner), self.name_type(name, desc)
        return self._add(("field", owner, name, desc),
                         b"\x09" + struct.pack(">HH", c, nt))

    def methodref(self, owner: str, name: str, desc: str) -> int:
        c, nt = self.class_(owner), self.name_type(name, desc)
        return self._add(("method", owner, name, desc),
                         b"\x0a" + struct.pack(">HH", c, nt))

    def write(self, out) -> None:
        out.write(struct.pack(">H", len(self.entries)))
        for e in self.entries[1:]:
            out.write(e)


class Emitter:
    """Сборщик байт-кода с метками и 16-битными переходами."""

    def __init__(self):
        self.items: list[tuple] = []
        self.terminated = False

    # ---- низкоуровневое -------------------------------------------------
    def raw(self, *bs: int) -> None:
        self.items.append(("raw", bytes(bs)))

    def op(self, code: int) -> None:
        self.raw(code)

    def u1(self, v: int) -> None:
        self.raw(v & 0xFF)

    def u2(self, v: int) -> None:
        self.raw((v >> 8) & 0xFF, v & 0xFF)

    def label(self, name: str) -> None:
        self.items.append(("label", name))

    def branch(self, opcode: int, label: str) -> None:
        self.items.append(("branch", opcode, label))

    def goto(self, label: str) -> None:
        self.branch(0xA7, label)

    def ifeq(self, label: str) -> None:
        self.branch(0x99, label)

    def ifne(self, label: str) -> None:
        self.branch(0x9A, label)

    def assemble(self) -> bytes:
        labels: dict[str, int] = {}
        pc = 0
        for item in self.items:
            if item[0] == "label":
                labels[item[1]] = pc
            elif item[0] == "branch":
                pc += 3
            else:
                pc += len(item[1])
        out = bytearray()
        pc = 0
        for item in self.items:
            if item[0] == "label":
                continue
            if item[0] == "branch":
                opcode, target = item[1], item[2]
                if target not in labels:
                    raise ValueError(f"undefined bytecode label {target!r}")
                off = labels[target] - pc
                if not -32768 <= off <= 32767:
                    raise ValueError(f"branch offset out of range to {target!r}: {off}")
                out.append(opcode)
                out += struct.pack(">h", off)
                pc += 3
            else:
                out += item[1]
                pc += len(item[1])
        return bytes(out)

    # ---- удобные операции ----------------------------------------------
    def iconst(self, v: int) -> None:
        if v == -1:
            self.op(0x02)
        elif 0 <= v <= 5:
            self.op(0x03 + v)
        elif -128 <= v <= 127:
            self.raw(0x10, v & 0xFF)
        elif -32768 <= v <= 32767:
            self.raw(0x11, (v >> 8) & 0xFF, v & 0xFF)
        else:
            # ldc integer: opcode + CP index (CP передаётся через set_cp)
            self.items.append(("ldc_int", v))

    def load(self, slot: int, kind: str = "i") -> None:
        if kind == "a":
            if slot <= 3:
                self.op(0x2A + slot)
            else:
                self.raw(0x19, slot & 0xFF)
        else:
            if slot <= 3:
                self.op(0x1A + slot)
            else:
                self.raw(0x15, slot & 0xFF)

    def store(self, slot: int, kind: str = "i") -> None:
        if kind == "a":
            if slot <= 3:
                self.op(0x4B + slot)
            else:
                self.raw(0x3A, slot & 0xFF)
        else:
            if slot <= 3:
                self.op(0x3B + slot)
            else:
                self.raw(0x36, slot & 0xFF)

    def iinc(self, slot: int, delta: int) -> None:
        if slot > 0xFF:
            raise ValueError("iinc slot too large")
        self.raw(0x84, slot, delta & 0xFF)

    def newarray_int(self) -> None:
        self.raw(0xBC, 10)

    def anewarray(self, class_name: str) -> None:
        self.items.append(("anewarray", class_name))

    def getstatic(self, owner: str, name: str, desc: str) -> None:
        self.items.append(("getstatic", owner, name, desc))

    def putfield(self, owner: str, name: str, desc: str) -> None:
        self.items.append(("putfield", owner, name, desc))

    def getfield(self, owner: str, name: str, desc: str) -> None:
        self.items.append(("getfield", owner, name, desc))

    def invokevirtual(self, owner: str, name: str, desc: str) -> None:
        self.items.append(("invokevirtual", owner, name, desc))

    def invokespecial(self, owner: str, name: str, desc: str) -> None:
        self.items.append(("invokespecial", owner, name, desc))

    def invokestatic(self, owner: str, name: str, desc: str) -> None:
        self.items.append(("invokestatic", owner, name, desc))

    def new(self, class_name: str) -> None:
        self.items.append(("new", class_name))

    def checkcast(self, class_name: str) -> None:
        self.items.append(("checkcast", class_name))

    def ldc_string(self, s: str) -> None:
        self.items.append(("ldc_string", s))

    def resolve(self, cp: ConstantPool) -> bytes:
        """Разрешить символические ссылки в индексы constant pool."""
        resolved: list[tuple] = []
        for item in self.items:
            kind = item[0]
            if kind == "raw" or kind == "label" or kind == "branch":
                resolved.append(item)
            elif kind == "ldc_int":
                resolved.append(("raw", bytes([0x12, cp.integer(item[1]) & 0xFF])
                                 if cp.integer(item[1]) <= 0xFF else
                                 bytes([0x13]) + struct.pack(">H", cp.integer(item[1]))))
            elif kind == "ldc_string":
                idx = cp.string(item[1])
                resolved.append(("raw", bytes([0x12, idx & 0xFF]) if idx <= 0xFF
                                else bytes([0x13]) + struct.pack(">H", idx)))
            elif kind == "anewarray":
                resolved.append(("raw", bytes([0xBD]) + struct.pack(">H", cp.class_(item[1]))))
            elif kind == "getstatic":
                resolved.append(("raw", bytes([0xB2]) + struct.pack(">H", cp.fieldref(*item[1:]))))
            elif kind == "putfield":
                resolved.append(("raw", bytes([0xB5]) + struct.pack(">H", cp.fieldref(*item[1:]))))
            elif kind == "getfield":
                resolved.append(("raw", bytes([0xB4]) + struct.pack(">H", cp.fieldref(*item[1:]))))
            elif kind == "invokevirtual":
                resolved.append(("raw", bytes([0xB6]) + struct.pack(">H", cp.methodref(*item[1:]))))
            elif kind == "invokespecial":
                resolved.append(("raw", bytes([0xB7]) + struct.pack(">H", cp.methodref(*item[1:]))))
            elif kind == "invokestatic":
                resolved.append(("raw", bytes([0xB8]) + struct.pack(">H", cp.methodref(*item[1:]))))
            elif kind == "new":
                resolved.append(("raw", bytes([0xBB]) + struct.pack(">H", cp.class_(item[1]))))
            elif kind == "checkcast":
                resolved.append(("raw", bytes([0xC0]) + struct.pack(">H", cp.class_(item[1]))))
            else:
                raise ValueError(f"unknown emitter item {item!r}")
        old, self.items = self.items, resolved
        try:
            return self.assemble()
        finally:
            self.items = old


@dataclass
class Method:
    access: int
    name: str
    desc: str
    code: bytes
    max_stack: int = 256
    max_locals: int = 256


@dataclass
class ClassFile:
    name: str
    methods: list[Method] = field(default_factory=list)

    def write(self, path, cp: ConstantPool | None = None) -> None:
        cp = cp or ConstantPool()
        this_cls = cp.class_(self.name)
        super_cls = cp.class_("java/lang/Object")
        method_infos = []
        for m in self.methods:
            name_idx = cp.utf8(m.name)
            desc_idx = cp.utf8(m.desc)
            code_name = cp.utf8("Code")
            code = (struct.pack(">HHI", m.max_stack, m.max_locals, len(m.code))
                    + m.code
                    + struct.pack(">HH", 0, 0))  # no exception table / attrs
            code_attr = (struct.pack(">HI", code_name, len(code)) + code)
            method_infos.append((m.access, name_idx, desc_idx, code_attr))
        with open(path, "wb") as out:
            out.write(struct.pack(">IHH", 0xCAFEBABE, 0, 49))
            cp.write(out)
            out.write(struct.pack(">HHH", 0x0021, this_cls, super_cls))  # public super
            out.write(struct.pack(">H", 0))  # interfaces
            out.write(struct.pack(">H", 0))  # fields
            out.write(struct.pack(">H", len(method_infos)))
            for access, name_idx, desc_idx, code_attr in method_infos:
                out.write(struct.pack(">HHH", access, name_idx, desc_idx))
                out.write(struct.pack(">H", 1))
                out.write(code_attr)
            out.write(struct.pack(">H", 0))  # class attributes
