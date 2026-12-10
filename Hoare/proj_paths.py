"""Подключает соседние папки проекта (Lexer, Parser, Semantics) к sys.path.

Папка Hoare/ стоит рядом с Parser/ и Semantics/, как остальные этапы.
Имя файла не `_paths`, чтобы не конфликтовать с Semantics/_paths.py.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _sub in ("Lexer", "Parser", "Semantics"):
    _p = str(ROOT / _sub)
    if _p not in sys.path:
        sys.path.append(_p)
