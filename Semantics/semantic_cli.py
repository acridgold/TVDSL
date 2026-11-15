#!/usr/bin/env python3
import argparse
import sys

import _paths  # noqa: F401
from ast_nodes import pretty, to_json
from checker import check_text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="файл с программой ('-' — stdin)")
    ap.add_argument("--format", choices=["tree", "json"], default="tree")
    ap.add_argument("--no-pos", action="store_true")
    ap.add_argument("--symbols", action="store_true", help="напечатать таблицы символов")
    ap.add_argument("--no-ast", action="store_true", help="не печатать AST")
    args = ap.parse_args(argv)

    try:
        text = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()
    except OSError as e:
        print(f"не удалось прочитать файл: {e}", file=sys.stderr)
        return 2

    res = check_text(text)
    if res.semantic_ran and not args.no_ast:
        with_pos = not args.no_pos
        print(to_json(res.program, with_pos) if args.format == "json" else pretty(res.program, with_pos))
    if res.semantic_ran and args.symbols:
        print(res.symbol_report())
    for line in res.lines():
        print(line, file=sys.stderr)
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
