# HW6. Логика Хоара и слабейшие предусловия

Папка кладётся рядом с `Lexer/`, `Parser/`, `Semantics/` (как остальные этапы TVDSL). Python 3.10+; z3 (`pip install z3-solver`) и pytest — необязательны.

```bash
cd Hoare
python3 hoare_cli.py examples/max3.fun                  # P, Q и условия верификации (VC)
python3 hoare_cli.py examples/sum_to.fun --trace        # + вывод wp справа налево
python3 hoare_cli.py examples/*.fun --all               # + запуск на входах, перебор VC на малых областях, z3 (если есть)
python3 hoare_cli.py examples/negative/*.fun --all      # ожидаемые провалы (слабые инварианты/постусловие)
python3 -m pytest tests -q
```

Флаги: `--trace`, `--raw` (wp без упрощения), `--compact` (упрощение с учётом известных конъюнктов), `--test`, `--bounded`, `--smt`, `--markdown PATH`, `--function NAME`.
Условие завершения цикла — комментарий `// variant: <выражение>` строкой выше `while`.

| файл | назначение |
|---|---|
| `REPORT.md` | отчёт: спецификации, вывод wp, доказательства, сложности, связь с проектом |
| `logic.py` | формулы: подстановка `Q[x:=e]`, печать, упрощатель |
| `normalize.py` | снятие затенения имён, карта типов, привязка `// variant:` |
| `wp.py` | правила wp, условия определённости `safe`, VC циклов, правило вызова |
| `vcgen.py` | главное VC `P ⇒ wp(body, Q)`, нумерация VC, вывод |
| `interp.py`, `testing.py` | интерпретатор и проверки на входах/малых областях (бонус) |
| `smt.py` | необязательные доказательства VC в z3 |
| `hoare_cli.py` | CLI |
| `examples/`, `examples/negative/` | 4 процедуры + вызовы; три негативных примера |
| `generated/` | выводы инструмента (`derivations.md`, `run_all.log`) |

Модуль использует `Semantics/checker.check_text` и AST из `Parser/ast_nodes.py`; `proj_paths.py` подключает эти папки к `sys.path`.
