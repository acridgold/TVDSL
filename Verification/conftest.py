"""Изоляция импорта `checker` для HW5.

В репозитории есть несколько модулей с именем checker (Semantics/checker.py и
Verification/checker.py). При запуске pytest из корня Hoare/ добавляет
Semantics/ в sys.path, из-за чего `import checker` в тестах HW5 мог взять не
тот модуль. Этот conftest включается до сбора тестов Verification и
возвращает локальный модуль.
"""
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.insert(0, _here)
sys.modules.pop("checker", None)
