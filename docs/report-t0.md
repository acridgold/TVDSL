# Отчёт T0 — лексер, парсер, AST

## 1. Что реализовано

Чек-лист T0 закрыт полностью:

* **Лексер по спецификации Funny.** Конвейер `regex → ε-НКА (Томпсон) →
  ДКА (subset construction) → min-ДКА (Хопкрофт)`; сканирование методом
  maximal munch, позиции `line:col`, восстановление после недопустимого
  символа. Токены: ключевые слова (`function`, `returns`, `while`, `if`,
  `else`, `assert`, `assume`, `invariant`, `length`, `uses`, `requires`,
  `ensures`, `return`, `true`, `false`, `not`, `and`, `or`, `int`, `bool`,
  `var`, `forall`, `exists`), идентификаторы, целые, `(){}[],;:`, `|`, `=>`,
  операторы и комментарии `//...`.
* **Парсер LL(1), рекурсивный спуск, panic mode.** Поддержаны оба синтаксиса:
  исторический `function f(...) ... { ... }` и финальный из ТЗ —
  `f(...) requires ... returns x: int ensures ... uses y: int { ... }`,
  а также чистые функции `f(...) => expr`.
* **AST.** Узлы `Program, Function, Param, Block, VarDecl, Assign, If, While,
  Assert, Assume, Return, CallStmt`, выражения `IntLit, BoolLit, Var, Unary,
  Binary, Index, Store, Call, Quantifier`; сериализация в JSON/дерево с
  позициями.
* **Обессахаривание `a[i] = v`** в `Assign(sugar=True, value=Store(a,i,v))`.
* **Тесты.** Лексер — 169 тестов, парсер — 103 теста (позитивные, негативные,
  снапшоты AST, фаззинг); отдельно проверены оба файла из ТЗ (`sqrt.funny`,
  `reverse.funny`).

## 2. Архитектура

```
Lexer/     regex_ast.py → thompson.py → automata.py → minimize.py
           lexer.py: TOKEN_DEFS + CombinedLexer.scan
Parser/    funny_parser.py: Parser (рекурсивный спуск)
           ast_nodes.py: dataclass-узлы, to_json/pretty
funnyc/    единый CLI: tokens/ast/check/ir/opt/cfg/compile/run
```

Пример AST для `a[i] = e + 1`:

```text
Assign target='a' sugar=True
  Store
    Var a
    Var i
    Binary op='+' (Var e, IntLit 1)
```

## 3. Как собрать и запустить

```bash
python3 -m pytest -q Lexer Parser
python3 -m funnyc tokens examples/sqrt.funny
python3 -m funnyc ast    examples/reverse.funny
python3 -m funnyc check  examples/sqrt.funny
```

## 4. Ограничения

* Кириллица в комментариях — лексическая ошибка: алфавит ДКА ASCII (по ТЗ HW1).
* `else` привязывается к ближайшему `if`; сравнения неассоциативны.
* `forall/exists` поддержаны только с переменной типа `int`.
* Строк, вложенных массивов и кортежей в грамматике нет.

## 5. Бонусы

На T0 бонусы не заявлялись.
