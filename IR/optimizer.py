"""Локальные оптимизации: constant folding/propagation, algebraic, DCE, CSE."""
from .ir import Instruction

PURE = {"const", "move", "neg", "not", "+", "-", "*", "/", "<", "<=", ">", ">=",
        "==", "!=", "and", "or", "load"}
COMMUTATIVE = {"+", "*", "==", "!=", "and", "or"}

def _replace(x, constants):
    return constants.get(x, x) if isinstance(x, str) else x

def _eval(op, a, b=None):
    try:
        if op == "neg": return -a
        if op == "not": return not a
        return {
            "+": lambda: a+b, "-": lambda: a-b, "*": lambda: a*b,
            "/": lambda: a//b, "<": lambda: a<b, "<=": lambda: a<=b,
            ">": lambda: a>b, ">=": lambda: a>=b, "==": lambda: a==b,
            "!=": lambda: a!=b, "and": lambda: bool(a and b),
            "or": lambda: bool(a or b)
        }[op]()
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None

def constant_propagation(code):
    consts, out = {}, []
    for ins in code:
        args = tuple(_replace(a, consts) for a in ins.args)
        if ins.op == "const":
            consts.pop(ins.dst, None)
            consts[ins.dst] = args[0]
            out.append(Instruction(ins.op, ins.dst, args, ins.label, ins.comment, ins.line, ins.col))
        elif ins.op == "move":
            if args and isinstance(args[0], (int, bool)):
                consts[ins.dst] = args[0]
            else:
                consts.pop(ins.dst, None)
            out.append(Instruction(ins.op, ins.dst, args, ins.label, ins.comment, ins.line, ins.col))
        else:
            if ins.dst: consts.pop(ins.dst, None)
            out.append(Instruction(ins.op, ins.dst, args, ins.label, ins.comment, ins.line, ins.col))
            # Любой вызов/запись памяти может сделать неизвестными значения,
            # но SSA-подобные временные не переопределяются.
            if ins.op in ("call", "call_void", "store"):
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
            key=(ins.op, tuple(sorted(args)) if ins.op in COMMUTATIVE else args)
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

def dead_code_elimination(code):
    live=set()
    result=[]
    for ins in reversed(code):
        defs=ins.defs()
        needed=bool(defs & live) or ins.has_side_effect() or ins.op not in PURE
        if needed:
            result.append(ins)
            live.difference_update(defs)
            live.update(ins.uses())
    return list(reversed(result))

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
