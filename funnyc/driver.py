"""Единый конвейер компилятора Funny."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in ("Lexer", "Parser", "Semantics"):
    _p = str(ROOT / _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from lexer import build_lexer  # noqa: E402
from funny_parser import parse  # noqa: E402
from checker import check_text  # noqa: E402
from IR.ir_generator import generate_ir  # noqa: E402
from IR.optimizer import optimize  # noqa: E402
from IR.cfg import build_cfg, cfg_to_dot  # noqa: E402
from IR.printer import format_ir, json_ir  # noqa: E402
from .jvm import compile_module, emit_runtime_classes  # noqa: E402

JAVA_KEYWORDS = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char",
    "class", "const", "continue", "default", "do", "double", "else", "enum",
    "extends", "final", "finally", "float", "for", "goto", "if", "implements",
    "import", "instanceof", "int", "interface", "long", "native", "new",
    "package", "private", "protected", "public", "return", "short", "static",
    "strictfp", "super", "switch", "synchronized", "this", "throw", "throws",
    "transient", "try", "void", "volatile", "while", "true", "false", "null",
}


def class_name_for(path: str | Path) -> str:
    stem = Path(path).stem
    name = re.sub(r"[^A-Za-z0-9_$]", "_", stem) or "FunnyProgram"
    if name[0].isdigit():
        name = "F" + name
    if name in JAVA_KEYWORDS:
        name = "Funny_" + name
    return name


@dataclass
class CompileResult:
    class_name: str
    outdir: str
    class_path: str
    module: object
    checked: object


def token_lines(source: str):
    lexer = build_lexer()
    tokens, errors = lexer.scan(source)
    out = [f"{t.line}:{t.col}\t{t.name}\t{t.value!r}" for t in tokens]
    out += [f"{e.line}:{e.col}\tLEX_ERROR\t{e.char!r}" for e in errors]
    return out


def parse_source(source: str):
    return parse(source)


def check_source(source: str):
    # strict_params=True включает требование финала: параметры неизменяемы.
    return check_text(source, strict_params=True)


def build_ir(checked):
    return generate_ir(checked.program)


def apply_optimizations(module, enabled: bool = True):
    if enabled:
        for fn in module.functions:
            optimize(fn, const=True, algebraic=True, dce=True, cse=True)
    return module


def compile_source(source: str, filename: str, outdir: str, *,
                   optimize_ir: bool = True, check_assume: bool = False,
                   class_name: str | None = None) -> CompileResult:
    checked = check_source(source)
    if not checked.ok:
        raise CompileError(checked.lines())
    module = build_ir(checked)
    apply_optimizations(module, optimize_ir)
    name = class_name or class_name_for(filename)
    path = compile_module(module, name, outdir, check_assume=check_assume)
    return CompileResult(name, outdir, path, module, checked)


class CompileError(Exception):
    def __init__(self, lines):
        super().__init__("\n".join(lines))
        self.lines = list(lines)


def run_class(result: CompileResult, args: list[str],
              timeout: int = 20) -> subprocess.CompletedProcess:
    cmd = ["java", "-cp", result.outdir, result.class_name, *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def dump_tokens(source: str) -> str:
    return "\n".join(token_lines(source))


def dump_ast(source: str, as_json: bool = False) -> str:
    from ast_nodes import pretty, to_json
    res = parse(source)
    if not res.ok:
        raise CompileError([str(d) for d in res.diagnostics])
    return to_json(res.program) if as_json else pretty(res.program)


def dump_check(source: str, as_json: bool = False) -> str:
    from ast_nodes import pretty, to_json
    res = check_source(source)
    if not res.ok:
        raise CompileError(res.lines())
    return to_json(res.program) if as_json else pretty(res.program)


def dump_ir(source: str, optimized: bool = False, as_json: bool = False) -> str:
    res = check_source(source)
    if not res.ok:
        raise CompileError(res.lines())
    module = build_ir(res)
    apply_optimizations(module, optimized)
    return json_ir(module) if as_json else format_ir(module)


def dump_cfg(source: str, dot: bool = False) -> str:
    res = check_source(source)
    if not res.ok:
        raise CompileError(res.lines())
    module = build_ir(res)
    chunks = []
    for fn in module.functions:
        blocks = build_cfg(fn)
        if dot:
            chunks.append(f"// {fn.name}\n" + cfg_to_dot(blocks))
        else:
            chunks.append(f"function {fn.name}:")
            for b in blocks:
                chunks.append(f"{b.name}:")
                chunks.extend(str(i) for i in b.instructions)
                chunks.append("  successors: " + ", ".join(sorted(b.successors)))
            chunks.append("")
    return "\n".join(chunks)


def build_runtime(outdir: str, jar_path: str | None = None) -> str:
    emit_runtime_classes(outdir)
    if jar_path:
        import zipfile
        os.makedirs(os.path.dirname(os.path.abspath(jar_path)) or ".", exist_ok=True)
        with zipfile.ZipFile(jar_path, "w", zipfile.ZIP_DEFLATED) as z:
            for base, _dirs, files in os.walk(outdir):
                for f in files:
                    if f.endswith(".class"):
                        full = os.path.join(base, f)
                        z.write(full, os.path.relpath(full, outdir))
    return jar_path or outdir
