# HW4 — IR, CFG и базовые оптимизации Funny

## Интеграция

Папку `IR/` поместить в корень проекта рядом с `Lexer/`, `Parser/`, `Semantics/`.
Модули HW2/HW3 не изменяются. Входом служит AST после `Semantics.checker.check_text`.
При синтаксических или семантических ошибках генерация IR не запускается.

## Запуск

Из корня проекта:

```bash
python -m IR.ir_cli Semantics/examples/ok.fun --dump-ir --dump-optimized --all-opt --stats
python -m IR.ir_cli Parser/examples/fib.fun --dump-ir --dump-cfg --registers
python -m IR.ir_cli Semantics/examples/ok.fun --all-opt --cfg-dot cfg.dot --interference-dot interference.dot
python -m IR.ir_cli Semantics/examples/ok.fun --cfg-dot cfg_n.dot --interference-dot interference.dot
python -m IR.ir_cli - --format json --dump-ir < program.fun
```

Флаги:
- `--dump-ir` — исходный IR;
- `--dump-optimized` — IR после включённых оптимизаций;
- `--no-opt` — отключить оптимизации;
- `--opt-const`, `--opt-algebraic`, `--opt-dce`, `--opt-cse` — включить выбранные этапы;
- `--all-opt` — включить все этапы;
- `--dump-cfg`, `--cfg-dot PATH` — CFG;
- `--dump-interference`, `--interference-dot PATH` — граф конфликтов;
- `--registers` — жадная раскраска;
- `--stats` — число инструкций/временных/цветов.

По умолчанию CLI строит и печатает IR без оптимизаций. Для оптимизаций укажите флаги.

## Формат IR: funny-tac-v1

Инструкция:
`Instruction(op, dst=None, args=(), label=None, line=0, col=0)`.

Операнды:
- `%tN` — временная;
- `@name#ID` — переменная, ID соответствует объекту Symbol HW3;
- `int` / `bool` — константы;
- строка — имя функции или метка.

Основные операции:
`const`, `move`, `neg`, `not`, арифметика и сравнения, `and`, `or`,
`load`, `store`, `call`, `call_void`, `assert`, `assume`, `branch`,
`jump`, `return`, `label`.

JSON содержит `format`, `functions`, `params`, `return_types`, `instructions`.
Позиции исходника сохраняются в каждой инструкции.

## API

```python
from Semantics.checker import check_text
from IR.ir_generator import generate_ir
from IR.optimizer import optimize
from IR.cfg import build_cfg

result = check_text(source)
if not result.ok:
    raise ValueError(result.lines())
module = generate_ir(result.program)
fn = module.functions[0]
optimize(fn, const=True, algebraic=True, dce=True, cse=False)
blocks = build_cfg(fn)
```

## Ограничения и примечания

- `and`/`or` сейчас представлены как обычные трехадресные операции, а не short-circuit control flow.
- Массивы представлены операциями `load`/`store`; конкретная модель памяти должна быть закреплена на этапе JVM backend.
- `assert`/`assume` сохраняются как операции с побочными эффектами.
- DCE теперь CFG-aware: liveness итеративно считается по базовым блокам, поэтому значения, используемые в заголовке цикла на следующей итерации, не теряются. Инструкции `load` и `/` не удаляются, так как могут бросить наблюдаемое JVM-исключение.
- `id(sym)` обеспечивает различение одноимённых переменных в пределах одного процесса; для стабильного JSON ABI следует заменить на постоянный Symbol ID в HW3.
- Деление в constant folding использует целочисленное `//`; если семантика Funny требует другого округления, скорректируйте `_eval`.
- Оптимизации констант намеренно консервативны относительно вызовов и store.
