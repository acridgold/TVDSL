"""CLI единого компилятора Funny.

Примеры:
    python3 -m funnyc tokens examples/sqrt.funny
    python3 -m funnyc ast    examples/sqrt.funny
    python3 -m funnyc check  examples/sqrt.funny
    python3 -m funnyc ir     examples/sqrt.funny --opt
    python3 -m funnyc cfg    examples/sqrt.funny
    python3 -m funnyc compile examples/sqrt.funny -o build
    python3 -m funnyc run    examples/sqrt.funny 10
    python3 -m funnyc demo   examples/sqrt.funny
    python3 -m funnyc runtime --jar funny-runtime.jar
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

from .driver import (CompileError, build_runtime, check_source, class_name_for,
                     compile_source, dump_ast, dump_cfg, dump_check, dump_ir,
                     dump_tokens, parse_source, run_class)


def _read(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return open(path, encoding="utf-8").read()


def _diag(lines) -> int:
    for line in lines:
        print(line, file=sys.stderr)
    return 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="funnyc", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name, help_text in [
        ("tokens", "печать потока токенов"),
        ("ast", "печать AST"),
        ("check", "семантическая проверка и аннотированный AST"),
        ("ir", "печать трёхадресного IR"),
        ("opt", "печать IR после оптимизаций"),
        ("cfg", "печать CFG"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("file")
        if name in ("ast", "check"):
            p.add_argument("--json", action="store_true")
        if name == "ir":
            p.add_argument("--opt", action="store_true", help="после оптимизаций")
            p.add_argument("--json", action="store_true")
        if name == "cfg":
            p.add_argument("--dot", action="store_true")

    p = sub.add_parser("compile", help=".funny -> .class")
    p.add_argument("file")
    p.add_argument("-o", "--out", default="build")
    p.add_argument("--class-name")
    p.add_argument("--no-opt", action="store_true")
    p.add_argument("--check-assume", action="store_true",
                   help="проверять assume в рантайме (как assert)")

    p = sub.add_parser("run", help="скомпилировать и запустить на JVM")
    p.add_argument("file")
    p.add_argument("-o", "--out", default="build")
    p.add_argument("--no-opt", action="store_true")
    p.add_argument("--check-assume", action="store_true")
    p.add_argument("args", nargs=argparse.REMAINDER,
                   help="аргументы функции main (массив: 1,2,3)")

    p = sub.add_parser("runtime", help="сгенерировать funny-runtime.jar")
    p.add_argument("--out", default="build/runtime")
    p.add_argument("--jar", default="funny-runtime.jar")

    p = sub.add_parser("demo", help="показать все стадии на одном примере")
    p.add_argument("file")
    p.add_argument("-o", "--out", default="build")

    args = ap.parse_args(argv)

    try:
        if args.cmd == "tokens":
            print(dump_tokens(_read(args.file)))
            return 0
        if args.cmd == "ast":
            print(dump_ast(_read(args.file), args.json))
            return 0
        if args.cmd == "check":
            source = _read(args.file)
            res = check_source(source)
            if not res.ok:
                return _diag(res.lines())
            print(dump_check(source, args.json))
            return 0
        if args.cmd in ("ir", "opt"):
            print(dump_ir(_read(args.file), optimized=(args.cmd == "opt"
                  or getattr(args, "opt", False)), as_json=getattr(args, "json", False)))
            return 0
        if args.cmd == "cfg":
            print(dump_cfg(_read(args.file), args.dot))
            return 0
        if args.cmd == "compile":
            source = _read(args.file)
            res = compile_source(source, args.file, args.out,
                                 optimize_ir=not args.no_opt,
                                 check_assume=args.check_assume,
                                 class_name=args.class_name)
            print(f"OK: {res.class_path}")
            print(f"run: java -cp {res.outdir} {res.class_name} <args>")
            return 0
        if args.cmd == "run":
            source = _read(args.file)
            res = compile_source(source, args.file, args.out,
                                 optimize_ir=not args.no_opt,
                                 check_assume=args.check_assume)
            proc = run_class(res, list(args.args))
            if proc.stdout:
                sys.stdout.write(proc.stdout)
            if proc.stderr:
                sys.stderr.write(proc.stderr)
            return proc.returncode
        if args.cmd == "runtime":
            jar = build_runtime(args.out, args.jar)
            print(f"OK: {jar}")
            return 0
        if args.cmd == "demo":
            source = _read(args.file)
            print("===== TOKENS =====")
            print(dump_tokens(source))
            print("===== AST =====")
            print(dump_ast(source))
            print("===== CHECK =====")
            res = check_source(source)
            if not res.ok:
                return _diag(res.lines())
            print(dump_check(source))
            print("===== TAC (IR) =====")
            print(dump_ir(source, optimized=False))
            print("===== TAC (OPT) =====")
            print(dump_ir(source, optimized=True))
            print("===== CFG =====")
            print(dump_cfg(source))
            print("===== COMPILE =====")
            cres = compile_source(source, args.file, args.out, optimize_ir=True)
            print(f"OK: {cres.class_path}")
            print(f"run: java -cp {cres.outdir} {cres.class_name} <args>")
            return 0
    except CompileError as e:
        return _diag(e.lines)
    except FileNotFoundError as e:
        print(f"Не удалось прочитать файл: {e}", file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        print("JVM: превышено время выполнения", file=sys.stderr)
        return 3
    except Exception as e:  # pragma: no cover - защита CLI от трейсбеков
        print(f"внутренняя ошибка: {type(e).__name__}: {e}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
