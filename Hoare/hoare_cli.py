#!/usr/bin/env python3
"""
CLI HW6: логика Хоара, слабейшие предусловия, генерация VC для Funny.

    python3 hoare_cli.py examples/max3.fun                # P, Q, список VC (упрощённые)
    python3 hoare_cli.py examples/sum_to.fun --trace      # + вывод wp по операторам (справа налево)
    python3 hoare_cli.py examples/*.fun --all             # + запуск на входах и проверка VC на малых областях
    python3 hoare_cli.py examples/*.fun --smt             # + z3 (если установлен)
    python3 hoare_cli.py examples/sum_to.fun --markdown out.md

Условие завершения цикла: комментарий `// variant: <выражение>` строкой выше `while`.
Код возврата: 0 — всё проверенное прошло, 1 — есть контрпример/ошибка, 2 — файл не прочитан.
Проверки на областях и z3 — вспомогательные, они НЕ заменяют ручное доказательство из REPORT.md.
"""
import argparse
import sys
from pathlib import Path

import proj_paths  # noqa: F401
import smt
from logic import fmt, simplify
from testing import check_contract, check_vc
from interp import Machine
from vcgen import SourceError, analyze_source, render_spec, render_trace, render_vcs
from wp import Unsupported


def markdown(path, fr, compact=False) -> str:
    n = fr.norm
    L = [f"### `{n.name}` ({path})", "",
         f"- **P**: `{fmt(simplify(n.pre))}`", f"- **Q**: `{fmt(simplify(n.post))}`", "",
         "**Вывод wp (справа налево):**", "", "```text"] + render_trace(fr, False, compact) + ["```", "",
         "**Условия верификации:**", "", "```text"] + render_vcs(fr, compact) + ["```", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--function")
    ap.add_argument("--trace", action="store_true", help="показать вывод wp по операторам")
    ap.add_argument("--raw", action="store_true", help="в trace добавить wp без упрощения")
    ap.add_argument("--test", action="store_true", help="запустить функции на входах (P ⇒ Q, инварианты, variant)")
    ap.add_argument("--bounded", action="store_true", help="искать контрпримеры к VC на малых областях")
    ap.add_argument("--smt", action="store_true", help="доказывать VC в z3")
    ap.add_argument("--all", action="store_true", help="--trace --test --bounded и --smt, если z3 есть")
    ap.add_argument("--compact", action="store_true", help="упрощать формулы сильнее (учитывать известные конъюнкты)")
    ap.add_argument("--markdown", metavar="PATH")
    args = ap.parse_args(argv)
    if args.all:
        args.trace = args.test = args.bounded = True
        args.smt = smt.available()
    bad, md = 0, []
    for path in args.files:
        try:
            src = Path(path).read_text(encoding="utf-8")
        except OSError as e:
            print(f"не удалось прочитать {path}: {e}", file=sys.stderr)
            return 2
        try:
            reports, norms = analyze_source(src, args.function)
        except SourceError as e:
            print(f"{path}: ошибки разбора/семантики:\n{e}", file=sys.stderr)
            return 1
        except Unsupported as e:
            print(f"{path}: не поддержано: {e}", file=sys.stderr)
            return 1
        for fr in reports:
            print(f"=== {fr.norm.name}  ({path}) ===")
            for line in render_spec(fr):
                print(line)
            for w in fr.warnings:
                print(f"предупреждение: {w}")
            if args.trace:
                print("\n-- вывод wp --")
                print("\n".join(render_trace(fr, args.raw, args.compact)))
            for v in fr.vcs:
                res = fr.results.setdefault(v.id, {})
                if args.bounded:
                    res["bounded"] = check_vc(v.formula, fr.types, norms)
                    bad += not res["bounded"]["valid"]
                if args.smt:
                    res["smt"] = smt.prove(v.formula, fr.types)
                    bad += res["smt"]["status"] in ("counterexample", "unknown")
            print("\n-- условия верификации --")
            print("\n".join(render_vcs(fr, args.compact)))
            if args.test:
                fr.contract = check_contract(fr.norm, norms)
                c = fr.contract
                print(f"\n-- запуск на входах: наборов {c['cases']}, P выполнено {c['pre_ok']}, "
                      f"Q+инварианты ок {c['passed']}, провалов {len(c['failures'])}")
                for f in c["failures"]:
                    print(f"   провал: вход {f['input']}: {f['error']}")
                bad += not c["ok"]
            print()
            md.append(markdown(path, fr, args.compact))
    if args.markdown:
        Path(args.markdown).write_text("\n".join(md), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
