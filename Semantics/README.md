# HW3 — Семантические проверки и типы Funny

Python 3.10+, без внешних зависимостей (для тестов нужен `pytest`).
Работает поверх лексера (HW1) и парсера/AST (HW2): текст → токены → AST → **аннотированный AST + диагностика**.

```
текст ─► Lexer/ ─► Parser/ (AST) ─► Semantics/checker.py ─► AST с типами (node.ty) + список ошибок
```

## Структура (рядом с `Lexer/` и `Parser/`)

| Файл | Назначение |
|---|---|
| `checker.py` | проверки, вывод типов, аннотирование AST. API: `check_text`, `check_program` |
| `ftypes.py` | типы `int/bool/T[]/void/Multi/TVar/<error>`, `unify`, `prune` |
| `symtab.py` | `Symbol`, `Scope` (вложенные области), `FuncSig` (сигнатуры) |
| `semantic_cli.py` | командная строка |
| `_paths.py` | подключает `../Parser` и `../Lexer` к `sys.path` |
| `tests/test_semantic.py` | 88 тестов (10 позитивных + 12 негативных обязательных, дополнительные, юнит, CLI, фаззинг) |
| `tests/programs/pos_*.fun`, `neg_*.fun` | программы обязательных тестов |
| `examples/` | `ok.fun`, `errors.fun` |
| `REPORT.md` | краткий отчёт о типах и ограничениях |

## Запуск

```bash
cd Semantics
python3 semantic_cli.py examples/ok.fun                 # аннотированный AST (дерево)
python3 semantic_cli.py examples/ok.fun --format json   # аннотированный AST (JSON)
python3 semantic_cli.py examples/ok.fun --symbols       # + таблицы символов
python3 semantic_cli.py examples/errors.fun --no-ast    # только ошибки (stderr, по одной на строку)
python3 -m pytest tests -q                              # тесты HW3
cd .. && python3 -m pytest Lexer Parser Semantics -q    # все тесты проекта (360)
```

Ошибки печатаются в stderr: `строка:столбец: error: сообщение`. Код возврата: `0` — нет ошибок, `1` — есть, `2` — файл не прочитан.
Пример (`examples/errors.fun`):

```
6:13: error: use of undeclared 'y'
7:13: error: function 'add' expects 2 args, got 1
8:9: error: if condition must be bool, got int
9:9: error: cannot infer type of 'v': it is never assigned a value
10:9: error: redeclaration of 'x' (first declared at 6:9)
```

Как библиотека:

```python
from checker import check_text
res = check_text(open("prog.fun").read())
res.ok                 # нет ошибок
res.lines()            # ["3:9: error: ...", ...]
res.program            # аннотированный AST: у каждого выражения node.ty
```

## Поддерживаемые конструкции и типы

**Типы:** `int`, `bool`, массивы `int[]`, `bool[]`, `void` (функция без `returns`), несколько результатов `returns (a: int, b: bool)`.
Строк и функциональных значений нет (в подмножестве, выбранном для лабы, они не нужны: грамматика Funny их не содержит).

**Объявления:** `int x = e;`, `bool b;`, `var x = e;` (тип выводится), `var x;` (по первому присваиванию), `var x: int = e;`.
Параметры и результаты обязаны иметь аннотацию типа; локальные — нет (`var`).

| Конструкция | Правило |
|---|---|
| `+ - * /`, унарный `-` | `int × int → int` |
| `< <= > >=` | `int × int → bool` |
| `== !=` | оба операнда одного типа (в т.ч. массивы) → `bool` |
| `and or`, `not` | `bool → bool` |
| `a[i]` | `a: T[]`, `i: int` → `T` |
| `a[i] = e` | сахар `a = store(a, i, e)`: `e: T`, результат — тип массива |
| `if/while/assert/assume`, `invariant`, `requires`, `ensures` | условие типа `bool` |
| вызов `f(e1..en)` | число аргументов = числу параметров, типы унифицируются; тип вызова — тип результата |
| `length(a)` | встроенная: `T[] → int` |
| `return e;` | `e` совместим с типом результата; `return;` — для `void` и именованных результатов |
| `x = e;` | `e` совместим с типом `x` (для `var x;` — унификация = первое присваивание) |

**Области видимости:** функция (параметры + именованные результаты + верхний уровень тела — одна область),
каждый `{ }` и каждая непарная ветка `if/while` — вложенная. Перекрытие имён во вложенной области разрешено,
повтор в той же — `redeclaration`. Функции видны всем (два прохода): взаимная рекурсия и вызов функции, объявленной ниже, работают.

## Каскады ошибок

Выражение с ошибкой получает тип `<error>`, совместимый со всем, — новых сообщений от него нет. Результат операции после
ошибки берётся «как у оператора» (`<error> + 1` всё равно `int`). Неизвестное имя и неизвестная функция
сообщаются один раз на функцию. Поэтому `neg_no_cascade` даёт ровно 2 ошибки, а не 5.
Если есть **синтаксические** ошибки, печатаются только они (AST частичный — семантика дала бы ложные «необъявленные»).

## Каталог сообщений

| Ситуация | Сообщение (позиция) |
|---|---|
| имя не объявлено | `use of undeclared 'y'` (+ подсказка «declared later at L:C», если объявление ниже) |
| повтор в той же области | `redeclaration of 'x' (first declared at L:C)` (имя в объявлении) |
| повтор функции | `redeclaration of function 'f' (first declared at L:C)` |
| несовместимые типы | `cannot assign bool to int` (начало выражения) |
| условия | `if / while / assert / assume condition must be bool, got T`, `loop invariant …`, `requires/ensures clause …` |
| вызов | `unknown function 'foo'`; `function 'f' expects 2 args, got 1`; `call to 'f': argument 1: expected int, got bool` |
| индексация | `array index must be int, got bool`; `cannot index int` |
| операторы | `operator '+' expects int operands, got int and bool` (позиция оператора) |
| return | `cannot return T from function 'f' returning U`; `missing return value…`; `returns no value, cannot return a value` |
| вывод типов | `cannot infer type of 'x': it is never assigned a value`; `type of 'x' is not known yet…` |
| параметры | `parameter 'n' needs a type annotation` |

Сообщения на английском — как в таблице тестов задания.

## Формат аннотированного AST

Тот же JSON/дерево, что в HW2 (`ast_nodes.to_json`, `pretty`), плюс ключи у узлов:

* `"ty"` — тип узла: у выражений, `Param`, `VarDecl`, `Assign`, а у `Function` — сигнатура `"(int, int) -> int"`
  (ключ именно `ty`, потому что у `Param`/`VarDecl` уже есть поле `type` — аннотация из исходника, оно сохраняется);
* `"symbol"` — у `Var`, `VarDecl`, `Assign`: `{"kind": "param|result|local", "declared": "L:C", "scope": глубина}`;
* `"callee"` — у `Call`: `"add(int, int) -> int"` или `"builtin (T[]) -> int"`.

В памяти: `node.ty` (объект типа; `str(node.ty)` — текст, `prune(node.ty)` — разыменованный тип), `node.sym` (`Symbol`), `node.callee`.
У разобранного, но непроверенного AST этих ключей нет — снимки HW2 не меняются.

## Что изменено в Lexer/ и Parser/ (для `var` и аннотаций)

* `Lexer/lexer.py`: новое ключевое слово `var` (`KW_VAR`); `Lexer/tests/test_lexer.py` — тест на него.
* `Parser/funny_parser.py`: оператор `var x [: type] [= expr];`; у `VarDecl` запоминается `name_pos` (позиция имени для диагностик).
* `Parser/ast_nodes.py`: `VarDecl.type` может быть `None`; `to_dict`/`pretty` печатают аннотации, если они есть.
* `Parser/grammar.txt`, `Parser/tests/test_parser.py` — грамматика и 4 теста на `var`.
