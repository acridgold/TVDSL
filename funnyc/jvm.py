"""JVM backend: трёхадресный IR -> class-файл.

Соглашения:
  * int и bool -> JVM int (bool: 0/1);
  * int[]/bool[] -> funny.runtime.ImmutableIntArray (персистентный массив);
  * несколько результатов -> int[] (упаковка в конце функции);
  * assert -> java.lang.AssertionError;
  * assume -> no-op (или проверка при --check-assume).

Для каждой программы генерируется статический метод на каждую функцию Funny и
синтетический `public static void main(String[])`, который разбирает аргументы
командной строки (массив — через запятую/пробел) и печатает результат.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from .classfile import ClassFile, ConstantPool, Emitter, Method

RUNTIME = "funny/runtime/ImmutableIntArray"


def is_ref_type(t: str) -> bool:
    t = str(t)
    return t.endswith("[]") or (t.startswith("(") and t.endswith(")"))


def desc_of(t: str) -> str:
    t = str(t)
    if t in ("int", "bool"):
        return "I"
    if t == "void":
        return "V"
    if t.endswith("[]"):
        return f"L{RUNTIME};"
    if t.startswith("("):
        return "[I"
    return "I"


def method_desc(fn) -> str:
    params = "".join(desc_of(fn.types.get(p, "int")) for p in fn.params)
    rets = fn.return_types
    if not rets:
        ret = "V"
    elif len(rets) == 1:
        ret = desc_of(rets[0])
    else:
        ret = "[I"
    return f"({params}){ret}"


def return_desc(fn) -> str:
    rets = fn.return_types
    if not rets:
        return "V"
    if len(rets) == 1:
        return desc_of(rets[0])
    return "[I"


class FunctionCompiler:
    def __init__(self, owner: str, fn, module_by_name, owner_name: str,
                 cp: ConstantPool, check_assume: bool = False):
        self.owner = owner
        self.fn = fn
        self.module = module_by_name
        self.class_name = owner_name
        self.cp = cp
        self.check_assume = check_assume
        self.em = Emitter()
        self.slots: dict[str, int] = {}
        for p in fn.params:
            self._slot(p)
        for r in fn.result_names:
            self._slot(r)

    # ---- locals ---------------------------------------------------------
    def _slot(self, name: str) -> int:
        if name not in self.slots:
            self.slots[name] = len(self.slots)
        return self.slots[name]

    def _type(self, name: str) -> str:
        return self.fn.types.get(name, "int")

    def _load(self, name: str) -> None:
        self.em.load(self._slot(name), "a" if is_ref_type(self._type(name)) else "i")

    def _store(self, name: str) -> None:
        self.em.store(self._slot(name), "a" if is_ref_type(self._type(name)) else "i")

    def _push(self, arg) -> None:
        if isinstance(arg, bool):
            self.em.iconst(1 if arg else 0)
        elif isinstance(arg, int):
            self.em.iconst(arg)
        else:
            self._load(arg)

    # ---- выражения/инструкции ------------------------------------------
    def _arg_type(self, arg) -> str:
        return self.fn.types.get(arg, "int") if isinstance(arg, str) else "int"

    def _compare(self, op: str, a, b) -> None:
        ref_eq = is_ref_type(self._arg_type(a)) or is_ref_type(self._arg_type(b))
        if op == "==":
            opcode = 0xA5 if ref_eq else 0x9F      # if_acmpeq / if_icmpeq
        elif op == "!=":
            opcode = 0xA6 if ref_eq else 0xA0      # if_acmpne / if_icmpne
        else:
            opcode = {"<": 0xA1, ">=": 0xA2, ">": 0xA3, "<=": 0xA4}[op]
        yes, end = f"cmp_yes_{id(self)}_{len(self.em.items)}", f"cmp_end_{id(self)}_{len(self.em.items)}"
        self._push(a); self._push(b)
        self.em.branch(opcode, yes)
        self.em.iconst(0)
        self.em.goto(end)
        self.em.label(yes)
        self.em.iconst(1)
        self.em.label(end)

    def _call(self, name: str, args, dst) -> None:
        if name == "length":
            self._push(args[0])
            self.em.invokevirtual(RUNTIME, "length", "()I")
            if dst:
                self._store(dst)
            return
        target = self.module.get(name)
        if target is None:
            raise ValueError(f"JVM backend: неизвестная функция {name!r}")
        for arg, pname in zip(args, target.params):
            self._push(arg)
        # Лишние аргументы (ошибка семантики) добиваем как int, чтобы класс
        # всё равно был валиден; но компилятор сюда не дойдёт при ошибках.
        for arg in args[len(target.params):]:
            self._push(arg)
        self.em.invokestatic(self.class_name, name, method_desc(target))
        if dst:
            self._store(dst)

    def _return(self, args) -> None:
        rets = self.fn.return_types
        if not args:
            if self.fn.result_names:
                args = tuple(self.fn.result_names)
            elif not rets:
                self.em.op(0xB1)          # return
                self.em.terminated = True
                return
            else:
                # Анонимный результат без явного return: заглушка, чтобы
                # верификатор не отверг метод. Семантика такой путь не
                # пропускает для функций с результатом.
                if is_ref_type(rets[0]):
                    self.em.op(0x01)      # aconst_null
                    self.em.op(0xB0)      # areturn
                else:
                    self.em.iconst(0)
                    self.em.op(0xAC)      # ireturn
                self.em.terminated = True
                return
        if len(args) == 1:
            if not rets:
                self.em.op(0xB1); self.em.terminated = True
                return
            self._push(args[0])
            if is_ref_type(rets[0]):
                self.em.op(0xB0)          # areturn
                self.em.terminated = True
            else:
                self.em.op(0xAC)          # ireturn
                self.em.terminated = True
            return
        # Несколько результатов: int[] {r0, r1, ...}
        self.em.iconst(len(args))
        self.em.newarray_int()
        for i, arg in enumerate(args):
            self.em.op(0x59)              # dup
            self.em.iconst(i)
            self._push(arg)
            self.em.op(0x4F)              # iastore
        self.em.op(0xB0)                  # areturn
        self.em.terminated = True

    def instruction(self, ins) -> None:
        op = ins.op
        dst = ins.dst
        args = ins.args
        if op == "label":
            self.em.label(ins.label)
            self.em.terminated = False
        elif op == "const":
            self._push(args[0])
            self._store(dst)
        elif op == "move":
            self._push(args[0])
            self._store(dst)
        elif op == "neg":
            self._push(args[0]); self.em.op(0x74); self._store(dst)
        elif op == "not":
            self._push(args[0]); self.em.iconst(1); self.em.op(0x82); self._store(dst)
        elif op in ("+", "-", "*", "/", "and", "or"):
            code = {"+": 0x60, "-": 0x64, "*": 0x68, "/": 0x6C,
                    "and": 0x7E, "or": 0x80}[op]
            self._push(args[0]); self._push(args[1]); self.em.op(code); self._store(dst)
        elif op in ("<", "<=", ">", ">=", "==", "!="):
            self._compare(op, args[0], args[1]); self._store(dst)
        elif op == "load":
            self._push(args[0]); self._push(args[1])
            self.em.invokevirtual(RUNTIME, "get", "(I)I")
            self._store(dst)
        elif op == "store":
            self._push(args[0]); self._push(args[1]); self._push(args[2])
            self.em.invokevirtual(RUNTIME, "set", f"(II)L{RUNTIME};")
            self._store(dst)
        elif op == "call":
            self._call(args[0], args[1:], dst)
        elif op == "call_void":
            self._call(args[0], args[1:], None)
        elif op == "branch":
            self._push(args[0])
            self.em.ifne(args[1])
            self.em.goto(args[2])
            self.em.terminated = False
        elif op == "jump":
            self.em.goto(args[0])
            self.em.terminated = True
        elif op == "return":
            self._return(args)
        elif op == "assert":
            ok = f"assert_ok_{id(self)}_{len(self.em.items)}"
            self._push(args[0]); self.em.ifne(ok)
            self.em.new("java/lang/AssertionError")
            self.em.op(0x59)              # dup
            self.em.invokespecial("java/lang/AssertionError", "<init>", "()V")
            self.em.op(0xBF)              # athrow
            self.em.label(ok)
            self.em.terminated = False
        elif op == "assume":
            if self.check_assume:
                self.instruction(type(ins)("assert", args=args, line=ins.line, col=ins.col))
        elif op == "nop":
            pass
        else:
            raise ValueError(f"JVM backend: неизвестная IR-операция {op!r}")

    def _default_return(self) -> None:
        rets = self.fn.return_types
        if not rets:
            self.em.op(0xB1)
        elif len(rets) == 1 and not is_ref_type(rets[0]):
            self.em.iconst(0); self.em.op(0xAC)
        elif len(rets) == 1:
            self.em.op(0x01); self.em.op(0xB0)
        else:
            self.em.iconst(0); self.em.newarray_int(); self.em.op(0xB0)
        self.em.terminated = True

    def compile(self) -> Method:
        for ins in self.fn.instructions:
            self.instruction(ins)
        if not self.em.terminated:
            self._default_return()
        code = self.em.resolve(self.cp)
        max_locals = max(len(self.slots), 1)
        return Method(0x0009, self.fn.name, method_desc(self.fn), code,
                      max_stack=256, max_locals=max_locals)


class WrapperCompiler:
    def __init__(self, owner: str, module_by_name, entry, cp: ConstantPool):
        self.owner = owner
        self.module = module_by_name
        self.entry = entry
        self.cp = cp
        self.em = Emitter()

    def compile(self) -> Method:
        em = self.em
        n = len(self.entry.params)
        # if (args.length < n) { System.err.println("..."); return; }
        ok = "args_ok"
        em.load(0, "a")
        em.op(0xBE)                         # arraylength
        em.iconst(n)
        em.branch(0xA2, ok)                 # if_icmpge: arraylength >= n
        em.getstatic("java/lang/System", "err", "Ljava/io/PrintStream;")
        em.ldc_string(f"usage: java {self.owner} " + " ".join(
            f"<{p}:{self.entry.types.get(p, 'int')}>" for p in self.entry.params))
        em.invokevirtual("java/io/PrintStream", "println", "(Ljava/lang/String;)V")
        em.op(0xB1)
        em.label(ok)
        for i, p in enumerate(self.entry.params):
            t = self.entry.types.get(p, "int")
            em.load(0, "a"); em.iconst(i); em.op(0x32)  # aaload
            if t.endswith("[]"):
                em.invokestatic("funny/runtime/FunnyRuntime", "parseArray",
                                f"(Ljava/lang/String;)L{RUNTIME};")
            elif t == "bool":
                em.invokestatic("java/lang/Boolean", "parseBoolean", "(Ljava/lang/String;)Z")
            else:
                em.invokestatic("java/lang/Integer", "parseInt", "(Ljava/lang/String;)I")
        em.invokestatic(self.owner, self.entry.name, method_desc(self.entry))
        ret = return_desc(self.entry)
        if ret == "V":
            pass
        elif ret == "I":
            em.store(1, "i")
            em.getstatic("java/lang/System", "out", "Ljava/io/PrintStream;")
            em.load(1, "i")
            is_bool = bool(self.entry.return_types) and self.entry.return_types[0] == "bool"
            em.invokevirtual("java/io/PrintStream", "println",
                             "(Z)V" if is_bool else "(I)V")
        elif ret == f"L{RUNTIME};":
            em.invokestatic("funny/runtime/FunnyRuntime", "printArray",
                            f"(L{RUNTIME};)V")
        elif ret == "[I":
            em.invokestatic("funny/runtime/FunnyRuntime", "printArray", "([I)V")
        em.op(0xB1)
        code = em.resolve(self.cp)
        return Method(0x0009, "main", "([Ljava/lang/String;)V", code,
                      max_stack=256, max_locals=2)


def compile_module(module, class_name: str, outdir: str, *,
                   check_assume: bool = False, emit_runtime: bool = True) -> str:
    """Скомпилировать ModuleIR в <outdir>/<class_name>.class.

    Возвращает путь к главному class-файлу.
    """
    os.makedirs(outdir, exist_ok=True)
    by_name = {f.name: f for f in module.functions}
    cp = ConstantPool()

    # Конструктор по умолчанию.
    ctor = Emitter()
    ctor.load(0, "a")
    ctor.invokespecial("java/lang/Object", "<init>", "()V")
    ctor.op(0xB1)
    methods = [Method(0x0001, "<init>", "()V", ctor.resolve(cp), 1, 1)]

    for fn in module.functions:
        methods.append(FunctionCompiler(class_name, fn, by_name, class_name,
                                        cp, check_assume).compile())

    entry = by_name.get("main") or (module.functions[0] if module.functions else None)
    if entry is not None:
        methods.append(WrapperCompiler(class_name, by_name, entry, cp).compile())

    path = os.path.join(outdir, class_name + ".class")
    ClassFile(class_name, methods).write(path, cp)

    if emit_runtime:
        emit_runtime_classes(outdir)
    return path


# ---------------------------------------------------------------------------
# Рантайм: ImmutableIntArray и FunnyRuntime, также генерируются байт-кодом.
# ---------------------------------------------------------------------------

def _immutable_array_class():
    cp = ConstantPool()
    methods = []
    ctor = Emitter()
    ctor.load(0, "a")
    ctor.invokespecial("java/lang/Object", "<init>", "()V")
    ctor.load(0, "a"); ctor.load(1, "a")
    ctor.putfield(RUNTIME, "data", "[I")
    ctor.op(0xB1)
    methods.append(Method(0x0001, "<init>", "([I)V", ctor.resolve(cp), 2, 2))

    length = Emitter()
    length.load(0, "a"); length.getfield(RUNTIME, "data", "[I")
    length.op(0xBE); length.op(0xAC)
    methods.append(Method(0x0001, "length", "()I", length.resolve(cp), 2, 1))

    get = Emitter()
    get.load(0, "a"); get.getfield(RUNTIME, "data", "[I")
    get.load(1, "i"); get.op(0x2E); get.op(0xAC)   # iaload, ireturn
    methods.append(Method(0x0001, "get", "(I)I", get.resolve(cp), 2, 2))

    set_ = Emitter()
    set_.load(0, "a"); set_.getfield(RUNTIME, "data", "[I")
    set_.invokevirtual("[I", "clone", "()Ljava/lang/Object;")
    set_.checkcast("[I"); set_.store(3, "a")
    set_.load(3, "a"); set_.load(1, "i"); set_.load(2, "i"); set_.op(0x4F)  # iastore
    set_.new(RUNTIME); set_.op(0x59)
    set_.load(3, "a")
    set_.invokespecial(RUNTIME, "<init>", "([I)V")
    set_.op(0xB0)
    methods.append(Method(0x0001, "set", f"(II)L{RUNTIME};",
                          set_.resolve(cp), 4, 4))

    to_array = Emitter()
    to_array.load(0, "a"); to_array.getfield(RUNTIME, "data", "[I")
    to_array.invokevirtual("[I", "clone", "()Ljava/lang/Object;")
    to_array.checkcast("[I"); to_array.op(0xB0)
    methods.append(Method(0x0001, "toArray", "()[I", to_array.resolve(cp), 2, 1))

    # Поле data объявлено в ClassFile вручную: расширим writer ниже.
    return cp, methods


def _funny_runtime_class():
    cp = ConstantPool()
    fr = "funny/runtime/FunnyRuntime"
    methods = []

    # parseArray(String) -> ImmutableIntArray
    e = Emitter()
    e.load(0, "a")
    e.invokevirtual("java/lang/String", "trim", "()Ljava/lang/String;")
    e.store(1, "a")
    e.load(1, "a")
    e.invokevirtual("java/lang/String", "isEmpty", "()Z")
    e.ifeq("nonempty")
    e.iconst(0); e.anewarray("java/lang/String"); e.store(3, "a")
    e.goto("alloc")
    e.label("nonempty")
    e.load(1, "a")
    e.ldc_string("[,;\\s]+")
    e.invokevirtual("java/lang/String", "split", "(Ljava/lang/String;)[Ljava/lang/String;")
    e.store(3, "a")
    e.label("alloc")
    e.load(3, "a"); e.op(0xBE); e.newarray_int(); e.store(2, "a")
    e.iconst(0); e.store(4, "i")
    e.label("loop")
    e.load(4, "i"); e.load(3, "a"); e.op(0xBE)
    e.branch(0xA2, "done")                 # if_icmpge
    e.load(2, "a"); e.load(4, "i")
    e.load(3, "a"); e.load(4, "i"); e.op(0x32)  # aaload
    e.invokestatic("java/lang/Integer", "parseInt", "(Ljava/lang/String;)I")
    e.op(0x4F)                             # iastore
    e.iinc(4, 1)
    e.goto("loop")
    e.label("done")
    e.new(RUNTIME); e.op(0x59); e.load(2, "a")
    e.invokespecial(RUNTIME, "<init>", "([I)V")
    e.op(0xB0)
    methods.append(Method(0x0009, "parseArray",
                          f"(Ljava/lang/String;)L{RUNTIME};",
                          e.resolve(cp), 6, 5))

    # printArray(ImmutableIntArray)
    e = Emitter()
    e.getstatic("java/lang/System", "out", "Ljava/io/PrintStream;")
    e.ldc_string("["); e.invokevirtual("java/io/PrintStream", "print", "(Ljava/lang/String;)V")
    e.iconst(0); e.store(1, "i")
    e.label("ploop")
    e.load(1, "i"); e.load(0, "a")
    e.invokevirtual(RUNTIME, "length", "()I")
    e.branch(0xA2, "pdone")
    e.load(1, "i"); e.ifeq("pcomma")
    e.getstatic("java/lang/System", "out", "Ljava/io/PrintStream;")
    e.ldc_string(", "); e.invokevirtual("java/io/PrintStream", "print", "(Ljava/lang/String;)V")
    e.label("pcomma")
    e.getstatic("java/lang/System", "out", "Ljava/io/PrintStream;")
    e.load(0, "a"); e.load(1, "i")
    e.invokevirtual(RUNTIME, "get", "(I)I")
    e.invokevirtual("java/io/PrintStream", "print", "(I)V")
    e.iinc(1, 1); e.goto("ploop")
    e.label("pdone")
    e.getstatic("java/lang/System", "out", "Ljava/io/PrintStream;")
    e.ldc_string("]"); e.invokevirtual("java/io/PrintStream", "println", "(Ljava/lang/String;)V")
    e.op(0xB1)
    methods.append(Method(0x0009, "printArray", f"(L{RUNTIME};)V",
                          e.resolve(cp), 4, 2))

    # printArray(int[]) для многозначного возврата
    e = Emitter()
    e.getstatic("java/lang/System", "out", "Ljava/io/PrintStream;")
    e.load(0, "a")
    e.invokestatic("java/util/Arrays", "toString", "([I)Ljava/lang/String;")
    e.invokevirtual("java/io/PrintStream", "println", "(Ljava/lang/String;)V")
    e.op(0xB1)
    methods.append(Method(0x0009, "printArray", "([I)V", e.resolve(cp), 2, 1))

    return cp, methods


def emit_runtime_classes(outdir: str) -> None:
    """Сгенерировать funny/runtime/*.class в каталог вывода."""
    rt_dir = os.path.join(outdir, "funny", "runtime")
    os.makedirs(rt_dir, exist_ok=True)

    cp, methods = _immutable_array_class()
    # ClassFile пока не умеет поля; расширим через приватный writer.
    _write_class_with_field(os.path.join(rt_dir, "ImmutableIntArray.class"),
                            RUNTIME, methods, cp,
                            field=("data", "[I", 0x0012))  # private final

    cp2, methods2 = _funny_runtime_class()
    ClassFile("funny/runtime/FunnyRuntime", methods2).write(
        os.path.join(rt_dir, "FunnyRuntime.class"), cp2)


def _write_class_with_field(path, name, methods, cp, field):
    """ClassFile + одно поле (для ImmutableIntArray.data)."""
    import struct
    from .classfile import ConstantPool as _CP
    cp = cp or _CP()
    this_cls = cp.class_(name)
    super_cls = cp.class_("java/lang/Object")
    fname, fdesc, faccess = field
    fname_idx, fdesc_idx = cp.utf8(fname), cp.utf8(fdesc)
    method_infos = []
    for m in methods:
        name_idx, desc_idx = cp.utf8(m.name), cp.utf8(m.desc)
        code_name = cp.utf8("Code")
        code = (struct.pack(">HHI", m.max_stack, m.max_locals, len(m.code)) + m.code
                + struct.pack(">HH", 0, 0))
        method_infos.append((m.access, name_idx, desc_idx,
                             struct.pack(">HI", code_name, len(code)) + code))
    with open(path, "wb") as out:
        out.write(struct.pack(">IHH", 0xCAFEBABE, 0, 49))
        cp.write(out)
        out.write(struct.pack(">HHH", 0x0031, this_cls, super_cls))  # public final super
        out.write(struct.pack(">H", 0))
        out.write(struct.pack(">H", 1))                                # fields
        out.write(struct.pack(">HHHH", faccess, fname_idx, fdesc_idx, 0))
        out.write(struct.pack(">H", len(method_infos)))
        for access, name_idx, desc_idx, code_attr in method_infos:
            out.write(struct.pack(">HHH", access, name_idx, desc_idx))
            out.write(struct.pack(">H", 1))
            out.write(code_attr)
        out.write(struct.pack(">H", 0))
