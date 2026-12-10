# Финальный отчёт — полная кодогенерация, CLI, тесты

## 1. Что реализовано

Чек-лист финала закрыт:

* **Полная кодогенерация**: выражения, присваивания, `if/else`, `while`,
  вызовы (включая рекурсивные и чистые функции), `assert/assume`, возвраты,
  кортежные (многозначные) возвраты через `int[]`, массивы через
  `ImmutableIntArray`, обессахаривание `a[i] = e` в `a = store(a,i,e)`.
* **CLI/рантайм**: `.funny → .class → java`. Один `.funny` компилируется в
  класс с тем же именем, что и файл; генерируется синтетический
  `public static void main(String[])`, который разбирает аргументы и печатает
  результат. `javac` не нужен: class-файлы пишутся напрямую (`funnyc/classfile.py`).
* **Тесты**: позитивные — сверка вывода с эталоном; негативные — семантика и
  запись в параметры; JVM-исключения — деление на ноль, выход за границы,
  `assert`. Всего в репозитории 390 тестов, включая 26 сквозных.
* **Отчётность**: README, `docs/report-t0.md`, `docs/report-t1.md`,
  `docs/report-final.md`.

Ключевые файлы: `funnyc/cli.py`, `funnyc/driver.py`, `funnyc/jvm.py`,
`funnyc/classfile.py`, `tests/test_integration.py`, `examples/sqrt.funny`,
`examples/reverse.funny`.

## 2. Архитектура

```
Lexer/      regex → НКА → ДКА → min-ДКА; позиции line:col
Parser/     LL(1) recursive descent; AST; Store-сахар для a[i]=v
Semantics/  типы, области, контракты, кванторы, strict_params
IR/         TAC funny-tac-v1, CFG, constant propagation/folding,
            algebraic, CSE, CFG-aware DCE
funnyc/     driver: склейка стадий
            jvm.py: TAC → JVM байт-код
            classfile.py: constant pool, Code, метки, class major 49
```

### Массивы: `ImmutableIntArray`

`int[]`/`bool[]` отображаются в `funny.runtime.ImmutableIntArray` — класс
рантайма, который также генерируется нашим classfile-writer'ом. Внутри:
`private final int[] data`; методы `length()`, `get(i)`, `set(i,v)`,
`toArray()`. `set` копирует массив и возвращает новый объект, поэтому
`m = arr` не мутирует аргумент, а `a[i] = e` — чистое функциональное
обновление. Выход за границы проверяет JVM на `iaload`/`iastore` и бросает
`ArrayIndexOutOfBoundsException`.

### Многозначный возврат

Функция с несколькими результатами возвращает `int[]`: в конце метода
значения именованных результатов упаковываются (`newarray int; iastore;
areturn`), а вызывающая сторона получает `int[]`. Язык не имеет
деструктуризации, поэтому многозначный вызов допустим только как оператор;
это соответствует семантике ТЗ. Скалярные `int`/`bool` упаковываются в
`int[]`; массивы в многозначном результате не поддерживаются (ограничение
описано в README).

### Проверки времени выполнения

Выбрана гибридная стратегия:

* **компилятор**: типы, арность, области видимости, неизменяемость
  параметров, контракты/инварианты (статические проверки);
* **JVM**: границы массивов, деление на ноль, `assert` (генерируется
  `AssertionError`), переполнение `int` — стандартная семантика JVM;
* `assume` по умолчанию no-op, с `--check-assume` компилируется как `assert`
  (бонус «runtime-assert/assume по флагу»).

Пример байт-кода (схематично, `sqrt.main`): `iload` параметра, `invokestatic
minus`, сравнения через `if_icmp*` + `iconst 0/1`, цикл через `goto`, в конце
`iload x; ireturn`.

## 3. Как собрать и запустить

```bash
cd TVDSL
python3 -m pip install -r requirements.txt        # pytest
python3 -m pytest -q Lexer Parser Semantics IR tests

python3 -m funnyc compile examples/sqrt.funny -o build
java -cp build sqrt 10                            # 3

python3 -m funnyc run examples/reverse.funny 1,2,3,4,5 5
# [5, 4, 3, 2, 1]

python3 -m funnyc runtime --jar funny-runtime.jar
java -cp "build:funny-runtime.jar" sqrt 10        # Windows: build;funny-runtime.jar
```

Демонстрация по стадиям:

```bash
python3 -m funnyc tokens examples/sqrt.funny
python3 -m funnyc ast    examples/sqrt.funny
python3 -m funnyc check  examples/sqrt.funny
python3 -m funnyc ir     examples/sqrt.funny
python3 -m funnyc opt    examples/sqrt.funny
python3 -m funnyc cfg    examples/sqrt.funny
python3 -m funnyc compile examples/sqrt.funny -o build
java -cp build sqrt 10
```

## 4. Ограничения

* Нет строк, вложенных массивов, кортежей как значений и деструктуризации.
* `bool[]` физически хранится в `ImmutableIntArray`; CLI-аргументы для него
  задаются целыми (`1,0`), а не `true,false`.
* `and`/`or` не short-circuit (унаследовано от IR HW4).
* Один `.funny` — один класс; нет импортов/раздельной компиляции.
* Оптимизации локальные/CFG-aware, без SSA и межпроцедурного анализа.
* `assume` не проверяется без `--check-assume`.
* Class-файлы версии 49 (Java 5), чтобы не строить StackMapTable; JVM 8+
  загружает их. `javac`/JDK не требуются, достаточно JRE.
* Исторические HW-тесты не изменялись; строгий запрет записи в параметры
  включается финальным CLI, чтобы не ломать эталонные тесты HW3.

## 5. Бонусы

* **Runtime assert/assume по флагу** — реализован: `assert` всегда, `assume`
  при `--check-assume`.
* Дополнительно в репозитории сохранены исследовательские этапы `Hoare/`
  (wp/VC, интерпретатор, опциональный z3) и `Verification/` (NuSMV) /
  `ModelChecking/` (Spin). Они не входят в обязательный конвейер и не
  заявляются как полностью интегрированные бонусы.
* Остальные бонусы (SMT-валидация, record/POJO, LLVM, регистровая VM,
  параметризованные массивы) не реализованы.
