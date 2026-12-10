# TVDSL — компилятор Funny (.funny → JVM bytecode)

Единый проект курса TVDSL: лексер, парсер, семантический анализ, трёхадресный
IR/CFG, оптимизации и **прямая кодогенерация JVM-байт-кода без `javac`**.
Ранее разрозненные этапы (`Lexer/`, `Parser/`, `Semantics/`, `IR/`) собраны в
один конвейер с общим CLI `funnyc`.

```
.funny
  │  Lexer/   regex → НКА → ДКА → min-ДКА, maximal munch, позиции line:col
  ▼
токены
  │  Parser/  LL(1), рекурсивный спуск, panic mode, AST (+ обессахаривание a[i]=v)
  ▼
AST
  │  Semantics/  имена, типы, области видимости, контракты, кванторы
  ▼
аннотированный AST
  │  IR/  TAC + CFG + constant propagation/folding, algebraic, CSE, CFG-aware DCE
  ▼
funny-tac-v1
  │  funnyc/jvm.py + funnyc/classfile.py
  ▼
.class  →  java  (Java 8+)
```

## Быстрый старт (из чистого клона)

Нужны только **Python 3.10+** и **JRE 8+**. `javac` не требуется: class-файлы
генерируются напрямую. Для тестов нужен `pytest`.

```bash
cd TVDSL
python3 -m pip install -r requirements.txt   # только pytest; можно пропустить, если он есть
python3 -m pytest -q Lexer Parser Semantics IR tests

python3 -m funnyc compile examples/sqrt.funny -o build
java -cp build sqrt 10                       # 3
java -cp build sqrt 1000000                  # 1000

python3 -m funnyc run examples/reverse.funny 1,2,3,4,5 5
# [5, 4, 3, 2, 1]
```

`funnyc run` компилирует во временный `build/`, запускает JVM и печатает
результат. Массивы в аргументах командной строки задаются через запятую или
пробел: `1,2,3` или `1 2 3` (строка в кавычках).

### Сборка рантайма в jar

```bash
python3 -m funnyc runtime --jar funny-runtime.jar
python3 -m funnyc compile examples/sqrt.funny -o build
java -cp "build:funny-runtime.jar" sqrt 10     # Windows: "build;funny-runtime.jar"
```

`compile` и так кладёт `funny/runtime/*.class` в каталог вывода, поэтому jar
нужен только для внешних сценариев. Рантайм (`ImmutableIntArray`,
`FunnyRuntime`) тоже генерируется байт-кодом, без Java-исходников.

## CLI: стадии по отдельности

```bash
python3 -m funnyc tokens examples/sqrt.funny          # токены с line:col
python3 -m funnyc ast    examples/reverse.funny       # AST (можно --json)
python3 -m funnyc check  examples/sqrt.funny          # семантика + типы
python3 -m funnyc ir     examples/sqrt.funny          # TAC
python3 -m funnyc opt    examples/sqrt.funny          # TAC после оптимизаций
python3 -m funnyc cfg    examples/sqrt.funny          # базовые блоки и CFG (--dot)
python3 -m funnyc compile examples/sqrt.funny -o build
python3 -m funnyc run    examples/sqrt.funny 10
python3 -m funnyc demo   examples/sqrt.funny          # tokens → ast → check → tac → opt → cfg → compile
```

Полезные флаги: `compile --no-opt` (без оптимизаций), `--check-assume`
(проверять `assume` в рантайме как `assert`), `--class-name`.

## Язык Funny

Поддерживаются оба варианта синтаксиса:

* исторический, используемый тестами HW2–HW4:
  `function f(a: int) returns int { ... }`;
* финальный синтаксис из ТЗ, включая чистые функции и контракты:
  ```funny
  minus(a: int, b: int, c: int) =>
      (not(a >= b) or (a - b) * (a - b) <= c) and (not(a < b) or 0 <= c)

  main(n: int) requires n >= 0
  returns x: int
  ensures x * x <= n and (x + 1) * (x + 1) > n
  uses y: int {
      x = 0;
      y = 0;
      while (y <= n)
      invariant y == x * x and minus(x, 1, n) {
          y = y + 2 * x + 1;
          x = x + 1;
      }
      x = x - 1;
  }
  ```

Поддержаны: `int`, `bool`, `int[]`, `bool[]`, нескольких именованных
результатов, `uses`-локальные переменные, `requires`/`ensures`, инварианты
циклов, `forall(j: int | ...)`/`exists(j: int | ...)`, `length(a)`,
функциональное обновление `a[i] = e` (десугарится в `a = store(a, i, e)`).

## Модель выполнения

| Funny | JVM |
|---|---|
| `int`, `bool` | `int` (bool — 0/1) |
| `int[]`, `bool[]` | `funny.runtime.ImmutableIntArray` |
| несколько результатов | `int[]` (упаковка в `return`) |
| `assert e` | `if (!e) throw new AssertionError()` |
| `assume e` | no-op; с `--check-assume` — как `assert` |
| `a[i]` | `ImmutableIntArray.get(i)` → JVM bounds check |
| `a[i] = e` | `ImmutableIntArray.set(i, e)` → новый массив |
| `x / y` | `idiv` (усечение к нулю; деление на 0 → `ArithmeticException`) |

`ImmutableIntArray` — персистентный массив: `set` копирует данные и возвращает
новый объект, поэтому присваивание массива (`m = arr`) не мутирует аргумент.
Границы проверяет JVM при `iaload`; отдельный рантайм-хелпер не нужен.

## Структура репозитория

```
funnyc/                 единый CLI и JVM-бэкенд
  cli.py                подкоманды tokens/ast/check/ir/opt/cfg/compile/run/runtime/demo
  driver.py             склейка этапов
  jvm.py                TAC → JVM bytecode, синтетический main, рантайм
  classfile.py          writer class-файлов (constant pool, Code, метки)
Lexer/                  HW1: regex→NFA→DFA→min-DFA, токены, 169 тестов
Parser/                 HW2: LL(1)-парсер, AST, снапшоты, 103 теста
Semantics/              HW3: типы, области видимости, контракты, 88 тестов
IR/                     HW4: TAC, CFG, оптимизации, 4 теста
Hoare/                  HW6: wp/VC, интерпретатор, опционально z3
Verification/           HW5: NuSMV-модели и скрипты
ModelChecking/          HW5: Spin-модели
examples/               sqrt.funny, reverse.funny из ТЗ
tests/                  сквозные тесты .funny → .class → JVM
docs/                   отчёты T0/T1/финал
```

Исторические папки сохранены как отдельные этапы и свои тесты; их эталонные
снапшоты не изменялись.

## Тесты

```bash
python3 -m pytest -q
# 392 passed
```

HW5/HW6 — отдельные исследовательские этапы со своими модулями `checker.py`;
их тесты запускаются отдельными процессами, чтобы не конфликтовали имена:

```bash
make test-all
# или:
cd Hoare && python3 -m pytest -q tests
cd Verification && python3 -m pytest -q
```

Сквозные тесты (`tests/test_integration.py`) компилируют примеры и проверяют:

* `sqrt` на наборе входов (включая 0, 1, 10^6);
* `reverse` для массивов разной длины;
* арифметику/сравнения, bool-результат, `int[]`-упаковку нескольких результатов;
* негативную семантику (запись в параметр);
* JVM-исключения: деление на ноль, выход за границы, `assert`.

## Ограничения

* Нет строк, вложенных массивов, кортежей как значений и деструктуризации:
  многозначный результат можно вернуть, но нельзя использовать в выражении
  (только вызов-оператор); упаковка — `int[]` для скалярных `int`/`bool`.
* `bool[]` физически хранится в `ImmutableIntArray`; CLI разбирает такие
  аргументы как целые (`1,0`), а не `true,false`.
* `and`/`or` не short-circuit (как и в IR HW4); это задокументировано.
* Нет отдельных единиц компиляции/импортов: один `.funny` → один класс.
* Оптимизации локальные/CFG-aware, без SSA и глобального анализа.
* `assume` по умолчанию не проверяется (включается `--check-assume`).
* Для class-файлов используется major version 49 (Java 5), чтобы не строить
  StackMapTable; JVM 8+ такие классы загружает.

## Отчёты

* `docs/report-t0.md` — лексер, парсер, AST, T0.
* `docs/report-t1.md` — семантика, IR/CFG, прототип кодогенерации, T1.
* `docs/report-final.md` — полная кодогенерация, рантайм, тесты, бонусы.

## Бонусы

Реализован бонус «runtime-assert/assume по флагу»: `assert` всегда проверяется,
`assume` — при `--check-assume`. Отдельно в репозитории сохранены
исследовательские этапы `Hoare/` (wp/VC, опционально z3) и `Verification/`
(NuSMV/Spin); они не входят в обязательный конвейер компиляции и не выдаются
за полностью интегрированные бонусы.
