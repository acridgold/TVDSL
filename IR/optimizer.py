"""Локальные оптимизации: constant folding/propagation, algebraic, DCE, CSE."""
from .ir import Instruction

PURE = {"const", "move", "neg", "not", "+", "-", "*", "/", "<", "<=", ">", ">=",
        "==", "!=", "and", "or", "load"}
COMMUTATIVE = {"+", "*", "==", "!=", "and", "or"}

def _replace(x, constants):
    return constants.get(x, x) if isinstance(x, str) else x

def _idiv(a, b):
    """JVM idiv: деление целых с усечением к нулю (не floor, как `//`)."""
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _eval(op, a, b=None):
    try:
        if op == "neg": return -a
        if op == "not": return not a
        return {
            "+": lambda: a+b, "-": lambda: a-b, "*": lambda: a*b,
            "/": lambda: _idiv(a, b), "<": lambda: a<b, "<=": lambda: a<=b,
            ">": lambda: a>b, ">=": lambda: a>=b, "==": lambda: a==b,
            "!=": lambda: a!=b, "and": lambda: bool(a and b),
            "or": lambda: bool(a or b)
        }[op]()
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None

def _is_temp(name):
    return isinstance(name, str) and name.startswith("%")


def constant_propagation(code):
    """Распространение констант только для SSA-подобных временных `%t`.

    Локальные переменные `@x` переприсваиваются (особенно в циклах), поэтому
    линейное распространение по ним было бы некорректно без data-flow анализа.
    На границах базовых блоков (label/jump/branch) известные константы
    сбрасываются.
    """
    consts, out = {}, []
    for ins in code:
        if ins.op in ("label", "jump", "branch"):
            consts.clear()
        args = tuple(_replace(a, consts) for a in ins.args)
        if ins.op == "const" and _is_temp(ins.dst):
            consts[ins.dst] = args[0]
        elif ins.op == "move" and _is_temp(ins.dst) and args and isinstance(args[0], (int, bool)):
            consts[ins.dst] = args[0]
        elif ins.dst:
            consts.pop(ins.dst, None)
        out.append(Instruction(ins.op, ins.dst, args, ins.label, ins.comment, ins.line, ins.col))
        if ins.op in ("call", "call_void"):
            consts.clear()
    return out

def constant_folding(code):
    out = []
    for ins in code:
        if ins.op in ("neg", "not") and len(ins.args) == 1 and isinstance(ins.args[0], (int, bool)):
            v = _eval(ins.op, ins.args[0])
            if v is not None: out.append(Instruction("const", ins.dst, (v,), line=ins.line, col=ins.col)); continue
        if ins.op in {"+","-","*","/","<","<=",">",">=","==","!=","and","or"} and len(ins.args)==2:
            a,b=ins.args
            if isinstance(a,(int,bool)) and isinstance(b,(int,bool)):
                v=_eval(ins.op,a,b)
                if v is not None: out.append(Instruction("const",ins.dst,(v,),line=ins.line,col=ins.col)); continue
        out.append(ins)
    return out

def algebraic_simplification(code):
    out=[]
    for i in code:
        if i.op in ("+", "-", "*", "/", "and", "or") and len(i.args)==2:
            a,b=i.args
            replacement=None
            if i.op=="+" and b==0 or i.op=="-" and b==0 or i.op=="*" and b==1 or i.op=="/" and b==1: replacement=a
            elif i.op=="+" and a==0 or i.op=="*" and a==1: replacement=b
            elif i.op=="*" and (a==0 or b==0): replacement=0
            elif i.op=="and" and (a is True or b is True): replacement=b if a is True else a
            elif i.op=="or" and (a is False or b is False): replacement=b if a is False else a
            if replacement is not None:
                out.append(Instruction("move",i.dst,(replacement,),line=i.line,col=i.col)); continue
        out.append(i)
    return out

def common_subexpression_elimination(code):
    table, out = {}, []
    for ins in code:
        if ins.op in PURE and ins.dst and ins.op not in ("const","move"):
            args=ins.args
            key=(ins.op, tuple(sorted(args, key=repr)) if ins.op in COMMUTATIVE else args)
            if key in table:
                out.append(Instruction("move",ins.dst,(table[key],),line=ins.line,col=ins.col))
                continue
            table[key]=ins.dst
        if ins.op in ("call","call_void","store"):
            table.clear()
        # Перезапись операнда инвалидирует выражения, в которых он участвовал.
        if ins.dst:
            table={k:v for k,v in table.items() if ins.dst not in k[1]}
        out.append(ins)
    return out

def _uses(ins):
    return {a for a in ins.args if isinstance(a, str) and a[:1] in ("%", "@")}


def _defs(ins):
    return {ins.dst} if isinstance(ins.dst, str) and ins.dst[:1] in ("%", "@") else set()


def _blocks(code):
    """Границы базовых блоков: (start, end, successors-индексы)."""
    if not code:
        return []
    leaders = {0}
    for i, ins in enumerate(code):
        if ins.op == "label":
            leaders.add(i)
        if ins.op in ("jump", "branch", "return") and i + 1 < len(code):
            leaders.add(i + 1)
    starts = sorted(leaders)
    index = {s: n for n, s in enumerate(starts)}
    label_block = {}
    for n, s in enumerate(starts):
        if code[s].op == "label":
            label_block[code[s].label] = n
    blocks = []
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(code)
        blocks.append([start, end, []])
    for n, (start, end, succ) in enumerate(blocks):
        last = code[end - 1]
        if last.op == "jump":
            t = label_block.get(last.args[0])
            if t is not None:
                succ.append(t)
        elif last.op == "branch":
            for lab in last.args[1:3]:
                t = label_block.get(lab)
                if t is not None:
                    succ.append(t)
        elif last.op != "return" and n + 1 < len(blocks):
            succ.append(n + 1)
    return blocks


def dead_code_elimination(code):
    """CFG-aware локальный DCE: liveness считается по базовым блокам.

    Линейный обратный проход некорректен для циклов (значение, определённое в
    теле и используемое в заголовке на следующей итерации, выглядело бы
    мёртвым), поэтому используется итеративный data-flow по CFG.
    """
    blocks = _blocks(code)
    if not blocks:
        return []
    n = len(blocks)
    use, defs = [], []
    for start, end, _ in blocks:
        u, d = set(), set()
        for ins in code[start:end]:
            u |= _uses(ins) - d
            d |= _defs(ins)
        use.append(u)
        defs.append(d)
    live_in = [set() for _ in range(n)]
    live_out = [set() for _ in range(n)]
    changed = True
    while changed:
        changed = False
        for b in range(n - 1, -1, -1):
            out = set()
            for s in blocks[b][2]:
                out |= live_in[s]
            inn = use[b] | (out - defs[b])
            if out != live_out[b] or inn != live_in[b]:
                live_out[b], live_in[b] = out, inn
                changed = True
    keep = [False] * len(code)
    for b, (start, end, _) in enumerate(blocks):
        live = set(live_out[b])
        for i in range(end - 1, start - 1, -1):
            ins = code[i]
            d = _defs(ins)
            # load/деление удалять нельзя: они могут бросить наблюдаемое
            # JVM-исключение (IndexOutOfBounds / ArithmeticException).
            needed = (bool(d & live) or ins.op in ("load", "/")
                      or ins.has_side_effect() or ins.op not in PURE)
            if needed:
                keep[i] = True
                live -= d
                live |= _uses(ins)
    return [ins for i, ins in enumerate(code) if keep[i]]

def optimize(function, *, const=True, algebraic=True, dce=True, cse=False):
    code=list(function.instructions)
    # До оптимизаций не удаляем control-flow инструкции.
    if const:
        code=constant_propagation(code)
        code=constant_folding(code)
    if algebraic: code=algebraic_simplification(code)
    if cse: code=common_subexpression_elimination(code)
    if dce: code=dead_code_elimination(code)
    function.instructions=code
    return function
