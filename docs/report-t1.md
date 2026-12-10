# Отчёт T1 — семантика, IR/CFG, прототип кодогенерации

## 1. Что реализовано

* **Семантика и типы.** `int`, `bool`, `int[]`, `bool[]`, `void`, несколько
  именованных результатов; вывод типа локальной переменной по первому
  присваиванию (`var x;`), явные типы параметров/результатов; области
  видимости; два прохода по функциям (взаимная рекурсия); диагностика с
  `line:col`.
* **Контракты.** `requires/ensures`, инварианты циклов, `forall/exists`;
  проверка типа условия `bool`; типизация кванторной переменной.
* **Запрет записи в параметры.** В финальном режиме (`check_text(...,
  strict_params=True)`, используется CLI) запрещены и `p = ...`, и
  `p[i] = ...`. Исторические HW3-тесты сохраняют прежний режим, поэтому не
  изменялись.
* **IR.** `funny-tac-v1`: `const/move/neg/not/арифметика/сравнения/and/or/
  load/store/call/call_void/assert/assume/branch/jump/return/label`, позиции
  исходника. Для каждой функции печатаются TAC и CFG.
* **Оптимизации.** Распространение констант (только по SSA-подобным `%t`,
  сброс на границах блоков), constant folding, алгебраические упрощения,
  CSE, **CFG-aware DCE** с итеративным liveness по базовым блокам. Это
  исправляет классическую ошибку линейного DCE в циклах.
* **Прототип кодогенерации.** `funnyc/jvm.py` уже выдаёт валидный байт-код
  для выражений, присваиваний, `if/while`, вызовов и возвратов; на T1 этого
  достаточно для запуска `sqrt`.
* **Тесты.** 88 тестов семантики + 4 теста IR; сквозные тесты компилируют
  примеры и запускают JVM.

## 2. Архитектура

```
Semantics/checker.py   Checker.run(): сигнатуры → тела → диагностика
Semantics/ftypes.py    INT/BOOL/VOID/Array/Multi/TVar, unify/prune
Semantics/symtab.py    Symbol/Scope/FuncSig
IR/ir_generator.py     AST → ModuleIR; типы IR-имён в FunctionIR.types,
                       именованные результаты в FunctionIR.result_names
IR/optimizer.py        constant propagation/folding, algebraic, CSE, DCE
IR/cfg.py              build_cfg: базовые блоки, successors/predecessors
funnyc/jvm.py          TAC → JVM-инструкции, локальные слоты, вызовы
```

Пример TAC (`sqrt.main`):

```text
while_head1:
  %t3 = @y#7:6
  %t5 = <= %t3, @n#4:6
  branch %t5, while_body2, while_end3
while_body2:
  @y#7:6 = ...
  jump while_head1
while_end3:
  return @x#5:9
```

## 3. Как собрать и запустить

```bash
python3 -m pytest -q Semantics IR
python3 -m funnyc ir  examples/sqrt.funny
python3 -m funnyc opt examples/sqrt.funny
python3 -m funnyc cfg examples/sqrt.funny
python3 -m funnyc compile examples/sqrt.funny -o build
java -cp build sqrt 10
```

## 4. Ограничения

* `and/or` пока не short-circuit.
* `assume` по умолчанию не проверяется; включается `--check-assume`.
* Многозначный возврат уже упаковывается в `int[]`; деструктуризация в
  выражениях языком не предусмотрена.
* Оптимизации локальные; глобального analysis/SSA нет.
* Исторический режим семантики (без `strict_params`) сохранён ради
  неизменности эталонных тестов HW3; финальный CLI работает в строгом режиме.

## 5. Бонусы

На T1 заявлен только прототип кодогенерации как часть обязательной программы.
