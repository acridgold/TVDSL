#!/usr/bin/env python3
"""CLI HW4: Funny source -> semantic AST -> TAC -> optimizations/CFG/register allocation."""
import argparse, json, sys
from pathlib import Path

# Поддержка запуска из корня проекта: python -m IR.ir_cli file.fun
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/"Semantics"))
sys.path.insert(0,str(ROOT/"Parser"))
sys.path.insert(0,str(ROOT/"Lexer"))

from checker import check_text
from .ir_generator import generate_ir
from .optimizer import optimize
from .cfg import build_cfg, cfg_to_dot
from .interference_graph import build_interference_graph, graph_to_dot
from .register_allocator import allocate_registers
from .printer import format_ir, json_ir

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", help="исходный .fun файл или '-' для stdin")
    ap.add_argument("--format",choices=("text","json"),default="text")
    ap.add_argument("--dump-ir",action="store_true")
    ap.add_argument("--dump-optimized",action="store_true")
    ap.add_argument("--dump-cfg",action="store_true")
    ap.add_argument("--dump-interference",action="store_true")
    ap.add_argument("--cfg-dot",metavar="PATH")
    ap.add_argument("--interference-dot",metavar="PATH")
    ap.add_argument("--no-opt",action="store_true")
    ap.add_argument("--opt-const",action="store_true")
    ap.add_argument("--opt-algebraic",action="store_true")
    ap.add_argument("--opt-dce",action="store_true")
    ap.add_argument("--opt-cse",action="store_true")
    ap.add_argument("--all-opt",action="store_true")
    ap.add_argument("--stats",action="store_true")
    ap.add_argument("--registers",action="store_true")
    args=ap.parse_args(argv)
    try:
        source=sys.stdin.read() if args.file=="-" else Path(args.file).read_text(encoding="utf-8")
    except OSError as e:
        print(f"Не удалось прочитать файл: {e}",file=sys.stderr); return 2
    checked=check_text(source)
    if not checked.ok:
        for line in checked.lines(): print(line,file=sys.stderr)
        return 1
    module=generate_ir(checked.program)
    before={f.name:len(f.instructions) for f in module.functions}
    if args.dump_ir:
        print(format_ir(module) if args.format=="text" else json_ir(module))
    for fn in module.functions:
        enabled=args.all_opt or (args.opt_const or args.opt_algebraic or args.opt_dce or args.opt_cse)
        if not args.no_opt and enabled:
            optimize(fn,const=args.all_opt or args.opt_const,
                     algebraic=args.all_opt or args.opt_algebraic,
                     dce=args.all_opt or args.opt_dce,
                     cse=args.all_opt or args.opt_cse)
    if args.dump_optimized or not args.dump_ir:
        print(format_ir(module) if args.format=="text" else json_ir(module))
    if args.dump_cfg or args.cfg_dot:
        for fn in module.functions:
            blocks=build_cfg(fn)
            if args.dump_cfg:
                for b in blocks:
                    print(f"\n{b.name}:")
                    for ins in b.instructions: print(str(ins))
                    print("  successors:",", ".join(sorted(b.successors)))
            if args.cfg_dot: Path(args.cfg_dot).write_text(cfg_to_dot(blocks),encoding="utf-8")
    if args.dump_interference or args.interference_dot or args.registers:
        for fn in module.functions:
            graph=build_interference_graph(fn)
            if args.dump_interference:
                for v, ns in sorted(graph.items()): print(f"{v}: {', '.join(sorted(ns))}")
            if args.interference_dot:
                Path(args.interference_dot).write_text(graph_to_dot(graph),encoding="utf-8")
            if args.registers:
                alloc=allocate_registers(fn)
                print(f"{fn.name}: {alloc['color_count']} цветов")
                for v,c in sorted(alloc["colors"].items()): print(f"  {v} -> r{c}")
    if args.stats:
        for fn in module.functions:
            old=before[fn.name]; new=len(fn.instructions)
            alloc=allocate_registers(fn)
            print(f"{fn.name}: instructions {old} -> {new}; temporaries {len(alloc['graph'])}; colors {alloc['color_count']}")
    return 0

if __name__=="__main__": raise SystemExit(main())
