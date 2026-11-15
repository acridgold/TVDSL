import json
import os
import random
import sys
from dataclasses import fields

HERE = os.path.dirname(os.path.abspath(__file__))
SEM_DIR = os.path.dirname(HERE)
sys.path.insert(0, SEM_DIR)

import pytest

import _paths  # noqa: F401,E402
from ast_nodes import (Assert, Assign, Assume, Binary, BoolLit, Call, CallStmt, Index, IntLit, Node,
                       Return, Store, Unary, Var, VarDecl, While, pretty, to_json)
from checker import check_program, check_text, expr_start
from ftypes import BOOL, ERR, INT, VOID, Array, TVar, is_err, prune, type_from_name, unify
from semantic_cli import main as cli_main
from symtab import Scope, Symbol

PROG_DIR = os.path.join(HERE, "programs")
EXPR_NODES = (IntLit, BoolLit, Var, Unary, Binary, Index, Store, Call)


def src(name):
    return open(os.path.join(PROG_DIR, name + ".fun"), encoding="utf-8").read()


def check(name):
    return check_text(src(name))


def walk(n):
    if isinstance(n, Node):
        yield n
        for f in fields(n):
            if f.name not in ("line", "col"):
                yield from walk(getattr(n, f.name))
    elif isinstance(n, list):
        for x in n:
            yield from walk(x)


def nodes(res, cls, **attrs):
    out = [n for n in walk(res.program) if isinstance(n, cls)]
    for k, v in attrs.items():
        out = [n for n in out if getattr(n, k) == v]
    return out


def ty(n):
    return str(prune(n.ty))


def assert_clean(res):
    """Нет ошибок и ВСЕ выражения аннотированы настоящим (не <error>) типом."""
    assert res.semantic_ran
    assert res.lines() == []
    assert res.ok
    for n in walk(res.program):
        if isinstance(n, EXPR_NODES):
            assert getattr(n, "ty", None) is not None, f"нет типа у {n}"
            assert not is_err(n.ty), f"тип <error> у {n}"


def assert_errors(res, expected):
    """expected: [(строка, столбец, подстрока сообщения)] — ровно столько ошибок, в этом порядке."""
    got = [(d.line, d.col, d.message) for d in res.diagnostics]
    assert len(got) == len(expected), f"ожидалось {len(expected)} ошибок, получено {len(got)}: {got}"
    for (line, col, part), (l, c, m) in zip(expected, got):
        assert (l, c) == (line, col) and part in m, f"ожидалось {line}:{col} ~ {part!r}, получено {l}:{c} {m!r}"
    for line_text, d in zip(res.lines(), res.diagnostics):
        assert line_text == f"{d.line}:{d.col}: error: {d.message}"


# =====================================================================
# 1. ПОЗИТИВНЫЕ ТЕСТЫ (10)
# =====================================================================

def test_pos_types_ok():
    res = check("pos_types_ok")
    assert_clean(res)
    assert str(res.functions["calc"]) == "(int, int) -> int"
    assert {d.name: ty(d) for d in nodes(res, VarDecl)} == {"x": "int", "y": "int", "z": "int", "w": "int"}
    assert all(ty(b) == "int" for b in nodes(res, Binary))          # вся арифметика — int
    assert ty(nodes(res, Unary)[0]) == "int"


def test_pos_bool():
    res = check("pos_bool")
    assert_clean(res)
    ops = {}
    for b in nodes(res, Binary):
        ops.setdefault(b.op, set()).add(ty(b))
    for op in ("<", "<=", ">", ">=", "==", "!=", "and", "or"):
        assert ops[op] == {"bool"}, op
    assert {d.name: ty(d) for d in nodes(res, VarDecl)}["same"] == "bool"
    assert ty(nodes(res, Unary)[0]) == "bool"                          # not


def test_pos_call():
    res = check("pos_call")
    assert_clean(res)
    assert str(res.functions["add"]) == "(int, int) -> int"
    assert str(res.functions["ping"]) == "() -> void"
    assert str(res.functions["both"]) == "(int, bool) -> bool"
    calls = {}
    for c in nodes(res, Call):
        calls.setdefault(c.name, set()).add(ty(c))
    assert calls == {"add": {"int"}, "ping": {"void"}, "both": {"bool"}}
    assert nodes(res, Call, name="both")[0].callee == "both(int, bool) -> bool"
    assert isinstance(nodes(res, CallStmt)[0].call, Call) and ty(nodes(res, CallStmt)[0].call) == "void"


def test_pos_array():
    res = check("pos_array")
    assert_clean(res)
    assert str(res.functions["sum"]) == "(int[], int) -> int"
    assert str(res.functions["flags"]) == "(bool[], int) -> void"
    types = {(type(n).__name__, ty(n)) for n in walk(res.program) if isinstance(n, (Index, Store, Call))}
    assert ("Index", "int") in types and ("Index", "bool") in types
    assert ("Store", "int[]") in types and ("Store", "bool[]") in types
    assert nodes(res, Call, name="length")[0].callee == "builtin (T[]) -> int"
    # a[i] = e — сахар: Assign(sugar) с типом массива
    sugar = [a for a in nodes(res, Assign) if a.sugar]
    assert len(sugar) == 4 and {ty(a) for a in sugar} == {"int[]", "bool[]"}


def test_pos_nested():
    res = check("pos_nested")
    assert_clean(res)
    ys = nodes(res, VarDecl, name="y")
    assert [d.sym.depth for d in ys] == [2, 2]                         # два соседних блока на одной глубине
    ts = nodes(res, VarDecl, name="t")
    assert sorted(ty(d) for d in ts) == ["bool", "int"]                # одно имя, разные области — разные типы
    assert sorted({d.sym.depth for d in nodes(res, VarDecl)}) == [1, 2, 3]    # x: функция, y/t: блок, z: вложенный блок


def test_pos_shadowing():
    res = check("pos_shadowing")
    assert_clean(res)
    decls = nodes(res, VarDecl, name="x")
    assert [ty(d) for d in decls] == ["bool", "int"]
    assert [d.sym.depth for d in decls] == [2, 3]
    ret = nodes(res, Return)[0]
    final_x = [v for v in walk(ret) if isinstance(v, Var)][0]
    assert ty(final_x) == "int" and final_x.sym.kind == "param"        # снова параметр, не bool/локальная
    # внутри блока x — bool-переменная, а не параметр
    inner_if_x = [v for v in nodes(res, Var, name="x") if v.sym.kind == "local" and ty(v) == "bool"]
    assert inner_if_x


def test_pos_while():
    res = check("pos_while")
    assert_clean(res)
    loops = nodes(res, While)
    assert len(loops) == 2 and len(loops[0].invariants) == 2
    for w in loops:
        assert ty(w.cond) == "bool"
        for inv in w.invariants:
            assert ty(inv) == "bool"
    assert {d.name: ty(d) for d in nodes(res, VarDecl)} == {"i": "int", "acc": "int"}


def test_pos_requires_ensures():
    res = check("pos_requires_ensures")
    assert_clean(res)
    f_abs, f_pre = res.program.functions
    assert str(res.functions["abs"]) == "(int) -> int"
    assert len(f_abs.requires) == 1 and len(f_abs.ensures) == 1
    assert len(f_pre.requires) == 2 and len(f_pre.ensures) == 1
    for f in (f_abs, f_pre):
        for e in f.requires + f.ensures:
            assert ty(e) == "bool"
    # именованный результат r виден в ensures и в теле
    r_vars = nodes(res, Var, name="r")
    assert r_vars and all(v.sym.kind == "result" and ty(v) == "int" for v in r_vars)
    assert [type(s).__name__ for s in f_pre.body.stmts] == ["Assert", "Assume"]


def test_pos_mutual_recursion():
    res = check("pos_mutual_recursion")
    assert_clean(res)
    assert set(res.functions) == {"is_even", "is_odd"}
    assert {c.name: ty(c) for c in nodes(res, Call)} == {"is_odd": "bool", "is_even": "bool"}
    # второй проход: порядок объявления не важен
    swapped = ("function is_odd(n: int) returns bool { if (n == 0) return false; return is_even(n - 1); }\n"
               "function is_even(n: int) returns bool { if (n == 0) return true; return is_odd(n - 1); }\n")
    assert_clean(check_text(swapped))
    # вызов функции, объявленной НИЖЕ
    assert_clean(check_text("function a() returns int { return b(); }\nfunction b() returns int { return 1; }"))


def test_pos_var_infer():
    res = check("pos_var_infer")
    assert_clean(res)
    got = {d.name: ty(d) for d in nodes(res, VarDecl)}
    assert got == {"x": "int", "b": "bool", "a": "int", "c": "bool",       # var c; c = b and true;  -> bool
                   "copy": "int[]", "first": "int", "q": "int"}
    c = nodes(res, VarDecl, name="c")[0]
    assert c.type is None and c.init is None                              # аннотации в исходнике нет
    assert prune(c.ty) == BOOL


# =====================================================================
# 2. НЕГАТИВНЫЕ ТЕСТЫ (12)
# =====================================================================

def test_neg_undeclared():
    assert_errors(check("neg_undeclared"), [(3, 9, "use of undeclared 'y'")])


def test_neg_redecl():
    assert_errors(check("neg_redecl"), [(3, 9, "redeclaration of 'x'")])
    assert "first declared at 2:9" in check("neg_redecl").diagnostics[0].message


def test_neg_type_mismatch():
    assert_errors(check("neg_type_mismatch"), [(3, 9, "cannot assign bool to int")])


def test_neg_cond_type():
    assert_errors(check("neg_cond_type"), [(3, 9, "if condition must be bool")])


def test_neg_while_cond():
    assert_errors(check("neg_while_cond"), [(2, 12, "while condition must be bool")])


def test_neg_wrong_argc():
    assert_errors(check("neg_wrong_argc"), [(4, 13, "expects 2 args, got 1")])


def test_neg_wrong_arg_type():
    assert_errors(check("neg_wrong_arg_type"), [(4, 17, "argument 1: expected int, got bool")])


def test_neg_unknown_func():
    assert_errors(check("neg_unknown_func"), [(2, 13, "unknown function 'foo'")])


def test_neg_array_index():
    assert_errors(check("neg_array_index"), [(2, 15, "array index must be int")])


def test_neg_not_array():
    assert_errors(check("neg_not_array"), [(3, 13, "cannot index int")])


def test_neg_multiple_errors(capsys):
    """Три независимые ошибки — три строки в выводе, а не одна."""
    res = check("neg_multiple_errors")
    assert_errors(res, [(2, 13, "use of undeclared 'y'"),
                        (3, 14, "cannot assign int to bool"),
                        (4, 13, "unknown function 'foo'")])
    assert len(res.lines()) == 3
    assert cli_main([os.path.join(PROG_DIR, "neg_multiple_errors.fun"), "--no-ast"]) == 1
    err_lines = capsys.readouterr().err.strip().split("\n")
    assert len(err_lines) == 3                                          # 3 строки в выводе


def test_neg_no_cascade(capsys):
    """Одно необъявленное имя, использованное трижды, и одна неизвестная функция —
    ровно 2 ошибки (а не 5): <error> не порождает новых сообщений."""
    res = check("neg_no_cascade")
    assert_errors(res, [(2, 13, "use of undeclared 'z'"), (5, 13, "unknown function 'bar'")])
    assert len(res.lines()) == 2
    assert cli_main([os.path.join(PROG_DIR, "neg_no_cascade.fun"), "--no-ast"]) == 1
    assert len(capsys.readouterr().err.strip().split("\n")) == 2        # 2 строки в выводе


# =====================================================================
# 3. ДОПОЛНИТЕЛЬНЫЕ НЕГАТИВНЫЕ ТЕСТЫ: (имя, исходник, [(строка, столбец, подстрока)])
# =====================================================================

EXTRA = [
    ("use_before_decl", "function f() {\n    x = 1;\n    int x = 0;\n}",
     [(2, 5, "use of undeclared 'x' (a variable with this name is declared later at 3:9)")]),
    ("own_initializer", "function f() {\n    int x = x + 1;\n}",
     [(2, 13, "cannot be used in its own initializer")]),
    ("untyped_param", "function f(n) returns int { return 1; }", [(1, 12, "parameter 'n' needs a type annotation")]),
    ("untyped_result", "function f() returns (r) { }", [(1, 23, "result 'r' needs a type annotation")]),
    ("return_mismatch", "function f() returns int {\n    return true;\n}",
     [(2, 12, "cannot return bool from function 'f' returning int")]),
    ("return_missing", "function f() returns int {\n    return;\n}", [(2, 5, "missing return value")]),
    ("return_in_void", "function f() {\n    return 1;\n}", [(2, 12, "returns no value, cannot return a value")]),
    ("return_multi", "function f() returns (a: int, b: int) {\n    return 1;\n}", [(2, 12, "has 2 results")]),
    ("requires_not_bool", "function f(n: int)\nrequires n + 1\n{ }", [(2, 10, "requires clause must be bool, got int")]),
    ("ensures_not_bool", "function f(n: int)\nensures n\n{ }", [(2, 9, "ensures clause must be bool, got int")]),
    ("op_arith", "function f() {\n    int x = 1 + true;\n}", [(2, 15, "operator '+' expects int operands, got int and bool")]),
    ("op_logic", "function f() {\n    bool b = 1 and true;\n}", [(2, 16, "operator 'and' expects bool operands")]),
    ("op_not", "function f() {\n    bool b = not 1;\n}", [(2, 14, "operator 'not' expects bool operand, got int")]),
    ("op_neg", "function f() {\n    int x = -true;\n}", [(2, 13, "operator '-' expects int operand, got bool")]),
    ("eq_mismatch", "function f() {\n    bool b = 1 == true;\n}", [(2, 16, "operator '==' expects operands of the same type")]),
    ("void_in_expr", "function ping() { }\nfunction f() {\n    int x = ping();\n}",
     [(3, 13, "cannot use the result of 'ping'")]),
    ("dup_function", "function f() { }\nfunction f() { }", [(2, 1, "redeclaration of function 'f' (first declared at 1:1)")]),
    ("dup_param", "function f(a: int, a: int) { }", [(1, 20, "redeclaration of 'a' (first declared at 1:12)")]),
    ("param_vs_local", "function f(x: int) {\n    int x = 1;\n}", [(2, 9, "redeclaration of 'x' (first declared at 1:12)")]),
    ("var_contradiction", "function f() {\n    var x = 1;\n    x = true;\n}", [(3, 9, "cannot assign bool to int")]),
    ("var_never_assigned", "function f() {\n    var x;\n}", [(2, 9, "cannot infer type of 'x'")]),
    ("var_read_before_assign", "function f() {\n    var x;\n    int y = x + 1;\n    x = 1;\n}",
     [(3, 13, "type of 'x' is not known yet")]),
    ("var_void_init", "function ping() { }\nfunction f() {\n    var x = ping();\n}",
     [(3, 13, "cannot infer type of 'x': the initializer returns no value")]),
    ("array_elem", "function f(a: int[]) {\n    a[0] = true;\n}", [(2, 12, "cannot assign bool to int")]),
    ("store_not_array", "function f() {\n    int n = 0;\n    n[0] = 1;\n}", [(3, 5, "cannot index int")]),
    ("store_undeclared", "function f() {\n    q[0] = 1;\n}", [(2, 5, "use of undeclared 'q'")]),
    ("length_arg", "function f() {\n    int n = length(5);\n}", [(2, 20, "call to 'length': argument 1: expected array, got int")]),
    ("length_argc", "function f(a: int[]) {\n    int n = length(a, a);\n}", [(2, 13, "function 'length' expects 1 args, got 2")]),
    ("assert_not_bool", "function f() {\n    assert 1;\n}", [(2, 12, "assert condition must be bool, got int")]),
    ("assume_not_bool", "function f() {\n    assume 1 + 1;\n}", [(2, 12, "assume condition must be bool, got int")]),
    ("invariant_not_bool", "function f() {\n    while (true) invariant 5 { }\n}", [(2, 28, "loop invariant must be bool, got int")]),
    ("multi_in_expr", "function two() returns (a: int, b: int) { }\nfunction f() {\n    int x = two();\n}",
     [(3, 13, "returns 2 values and cannot be used as an expression")]),
    ("uses_unknown", "function f() uses ghost { }", [(1, 1, "unknown function 'ghost' in uses clause")]),
    ("scope_leak", "function f() {\n    {\n        int inner = 1;\n    }\n    inner = 2;\n}",
     [(5, 5, "use of undeclared 'inner'")]),
    ("array_arg_mismatch", "function g(a: int[]) { }\nfunction f() {\n    g(1);\n}",
     [(3, 7, "call to 'g': argument 1: expected int[], got int")]),
    ("array_to_int", "function f(a: int[]) {\n    int x = a;\n}", [(2, 13, "cannot assign int[] to int")]),
    ("array_elem_kinds", "function f(b: bool[]) {\n    int[] x = b;\n}", [(2, 15, "cannot assign bool[] to int[]")]),
    ("two_functions_two_errors", "function a() { int x = true; }\nfunction b() { int y = false; }",
     [(1, 24, "cannot assign bool to int"), (2, 24, "cannot assign bool to int")]),
]


@pytest.mark.parametrize("name,source,expected", EXTRA, ids=[e[0] for e in EXTRA])
def test_extra_negative(name, source, expected):
    assert_errors(check_text(source), expected)


def test_same_unknown_name_reported_once_per_function_but_again_in_next():
    res = check_text("function a() { x = 1; x = 2; }\nfunction b() { x = 3; }")
    assert [(d.line, d.col) for d in res.diagnostics] == [(1, 16), (2, 16)]


def test_errors_in_different_functions_are_all_reported():
    res = check_text("function a() { q = 1; }\nfunction b() { r = 2; }\nfunction c() { s = 3; }")
    assert len(res.diagnostics) == 3


def test_diagnostics_sorted_by_position():
    res = check_text("function f() {\n    int a = 1 + true;\n    int b = nope;\n}\nfunction g() { bool c = 5; }")
    pos = [(d.line, d.col) for d in res.diagnostics]
    assert pos == sorted(pos) and len(pos) == 3


def test_syntax_errors_stop_semantics():
    res = check_text("function f() { x = ; }")
    assert not res.ok and not res.semantic_ran and res.diagnostics == []
    assert len(res.syntax) == 1 and "ожидалось выражение" in res.lines()[0]


# =====================================================================
# 4. Юнит-тесты: унификация, таблица символов
# =====================================================================

def test_unify_primitives_and_arrays():
    assert unify(INT, INT) and unify(BOOL, BOOL)
    assert not unify(INT, BOOL)
    assert unify(Array(INT), Array(INT)) and not unify(Array(INT), Array(BOOL))
    assert not unify(Array(INT), INT)
    assert not unify(VOID, INT)


def test_unify_error_type_is_compatible_with_everything():
    for t in (INT, BOOL, Array(INT), VOID):
        assert unify(ERR, t) and unify(t, ERR)


def test_unify_binds_type_variable_once():
    v = TVar()
    assert str(v) == "?"
    assert unify(v, INT) and prune(v) == INT and str(v) == "int"
    assert unify(v, INT)                    # повторное совпадение — ок
    assert not unify(v, BOOL)               # противоречие: уже int


def test_unify_two_type_variables():
    a, b = TVar(), TVar()
    assert unify(a, b) and unify(b, INT)
    assert prune(a) == INT


def test_type_from_name():
    assert type_from_name("int") == INT and type_from_name("bool") == BOOL
    assert type_from_name("int[]") == Array(INT) and type_from_name("bool[]") == Array(BOOL)
    assert type_from_name(None) is None and type_from_name("string") is None


def test_scope_declare_lookup_and_shadowing():
    outer = Scope(None, "outer")
    inner = Scope(outer, "inner")
    assert (outer.depth, inner.depth) == (1, 2)
    x1 = Symbol("x", INT, "local", (1, 1), 1)
    x2 = Symbol("x", BOOL, "local", (2, 2), 2)
    assert outer.declare(x1) is None
    assert inner.lookup("x") is x1                     # видно из вложенной области
    assert inner.declare(x2) is None                   # перекрытие во вложенной области — можно
    assert inner.lookup("x") is x2 and outer.lookup("x") is x1
    assert inner.declare(Symbol("x", INT, "local", (3, 3), 2)) is x2      # повтор в той же области
    assert outer.lookup("nope") is None


def test_expr_start_points_to_leftmost_token():
    prog = check_text("function f(a: int) {\n    int x = a + 2 * 3;\n}").program
    init = prog.functions[0].body.stmts[0].init
    assert (init.line, init.col) == (2, 15)                   # позиция оператора '+'
    assert expr_start(init) == (2, 13)                        # начало выражения — 'a'


# =====================================================================
# 5. Формат аннотированного AST
# =====================================================================

def test_annotated_json_format():
    res = check("pos_call")
    data = json.loads(to_json(res.program))
    f_add = data["functions"][0]
    assert f_add["node"] == "Function" and f_add["ty"] == "(int, int) -> int"
    ret = f_add["body"]["stmts"][0]
    assert ret["node"] == "Return" and ret["value"]["node"] == "Binary"
    assert ret["value"]["ty"] == "int" and ret["value"]["left"]["ty"] == "int"
    var = ret["value"]["left"]
    assert var["symbol"] == {"kind": "param", "declared": "1:14", "scope": 1}
    # аннотация вызова
    main_fn = data["functions"][3]
    call = main_fn["body"]["stmts"][0]["init"]
    assert call["node"] == "Call" and call["callee"] == "add(int, int) -> int" and call["ty"] == "int"


def test_annotated_json_keeps_source_type_field():
    data = json.loads(to_json(check("pos_var_infer").program))
    decl = data["functions"][0]["body"]["stmts"][0]
    assert decl["node"] == "VarDecl" and decl["type"] is None and decl["ty"] == "int"   # исходная аннотация и выведенный тип


def test_unannotated_ast_has_no_type_keys():
    from funny_parser import parse
    data = json.loads(to_json(parse("function f() { x = 1; }").program))
    assert "ty" not in json.dumps(data) and "symbol" not in json.dumps(data)


def test_pretty_tree_shows_types():
    text = pretty(check("pos_types_ok").program, with_pos=False)
    assert "Function name='calc' : (int, int) -> int" in text
    assert "Binary op='+' : int" in text and "Var name='a' : int" in text


def test_every_expression_has_type_after_check():
    for name in ("pos_types_ok", "pos_bool", "pos_call", "pos_array", "pos_nested", "pos_shadowing",
                 "pos_while", "pos_requires_ensures", "pos_mutual_recursion", "pos_var_infer"):
        res = check(name)
        exprs = [n for n in walk(res.program) if isinstance(n, EXPR_NODES)]
        assert exprs and all(getattr(n, "ty", None) is not None for n in exprs), name


def test_symbol_report_lists_functions_and_scopes():
    rep = check("pos_shadowing").symbol_report()
    assert "shadow(x: int) -> int" in rep and "x: bool" in rep and "x: int" in rep and "(param," in rep


# =====================================================================
# 6. CLI
# =====================================================================

def test_cli_ok_prints_annotated_ast(capsys):
    assert cli_main([os.path.join(PROG_DIR, "pos_types_ok.fun"), "--no-pos"]) == 0
    out = capsys.readouterr()
    assert "Binary op='+' : int" in out.out and out.err == ""


def test_cli_json_output(capsys):
    assert cli_main([os.path.join(PROG_DIR, "pos_bool.fun"), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["node"] == "Program"


def test_cli_error_goes_to_stderr_one_line_each(capsys):
    assert cli_main([os.path.join(PROG_DIR, "neg_undeclared.fun"), "--no-ast"]) == 1
    cap = capsys.readouterr()
    assert cap.err == "3:9: error: use of undeclared 'y'\n" and cap.out == ""


def test_cli_symbols_flag(capsys):
    assert cli_main([os.path.join(PROG_DIR, "pos_call.fun"), "--no-ast", "--symbols"]) == 0
    assert "add(a: int, b: int) -> int" in capsys.readouterr().out


def test_cli_syntax_error_prints_only_syntax_diagnostics(tmp_path, capsys):
    p = tmp_path / "bad.fun"
    p.write_text("function f() { x = ; }", encoding="utf-8")
    assert cli_main([str(p)]) == 1
    cap = capsys.readouterr()
    assert cap.out == "" and "ожидалось выражение" in cap.err


def test_cli_missing_file(capsys):
    assert cli_main(["/no/such/file.fun"]) == 2


# =====================================================================
# 7. Устойчивость: анализатор не падает на произвольных программах
# =====================================================================

VOCAB = ["function", "returns", "uses", "requires", "ensures", "while", "if", "else", "assert",
         "assume", "invariant", "length", "return", "true", "false", "not", "and", "or", "int",
         "bool", "var", "x", "y", "f", "g", "0", "1", "(", ")", "[", "]", "{", "}", ",", ";", ":",
         "+", "-", "*", "/", "==", "!=", "<=", ">=", "<", ">", "="]


def test_checker_survives_random_token_soup():
    """Мусор из токенов: чаще всего это синтаксическая ошибка — до семантики дело не доходит, но падений нет."""
    rnd = random.Random(2024)
    for _ in range(2000):
        text = " ".join(rnd.choice(VOCAB) for _ in range(rnd.randint(0, 40)))
        res = check_text(text)
        pos = [(d.line, d.col) for d in res.diagnostics]
        assert pos == sorted(pos)


def gen_expr(rnd, depth=0):
    atoms = ["x", "y", "a", "b", "n", "1", "0", "42", "true", "false", "zzz", "length(a)", "a[0]", "f(1)", "g(1, true)", "h()"]
    if depth > 2 or rnd.random() < 0.3:
        return rnd.choice(atoms)
    k = rnd.randrange(7)
    if k == 0:
        return "-(" + gen_expr(rnd, depth + 1) + ")"
    if k == 1:
        return "not " + gen_expr(rnd, depth + 1)
    if k == 2:
        return "(" + gen_expr(rnd, depth + 1) + ")"
    if k == 3:
        return "a[" + gen_expr(rnd, depth + 1) + "]"
    if k == 4:
        return "f(" + gen_expr(rnd, depth + 1) + ")"
    op = rnd.choice(["+", "-", "*", "/", "and", "or", "==", "!=", "<", "<=", ">", ">="])
    left, right = gen_expr(rnd, depth + 1), gen_expr(rnd, depth + 1)
    return f"({left}) {op} ({right})"                                # скобки: приоритеты/неассоциативность не мешают


def gen_stmt(rnd, depth=0):
    e = lambda: gen_expr(rnd)
    kinds = ["x = E;", "int v = E;", "bool w = E;", "var u = E;", "var t;", "assert E;", "assume E;",
             "return E;", "return;", "a[E] = E;", "g(E, E);", "x = E; y = E;", "int x = E;", "t = E;"]
    if depth < 2:
        kinds += ["if (E) S", "if (E) S else S", "while (E) S", "{ S S }", "while (E) invariant E { S }"]
    k = rnd.choice(kinds)
    while "E" in k.replace("else", "").replace("assert", "").replace("assume", "").replace("invariant", "").replace("return", ""):
        k = k.replace("E", "\0", 1)
        k = k.replace("\0", e(), 1)
    while "S" in k:
        k = k.replace("S", "{ " + gen_stmt(rnd, depth + 1) + " }", 1)   # в скобках: шаблон может быть из 2 операторов
    return k


def gen_program(rnd):
    helpers = ("function f(p: int) returns int { return p; }\n"
               "function g(p: int, q: bool) { }\n"
               "function h() returns bool { return true; }\n")
    body = " ".join(gen_stmt(rnd) for _ in range(rnd.randint(1, 6)))
    return helpers + "function m(x: int, y: bool, a: int[], b: bool[], n: int) returns int { " + body + " }"


def test_checker_survives_generated_programs_and_annotates_everything():
    """Синтаксически корректные программы со случайными типовыми ошибками: нет падений,
    диагностики отсортированы, ВСЕ выражения получили тип (даже в ошибочных программах)."""
    rnd = random.Random(31337)
    with_errors = clean = 0
    for _ in range(1500):
        text = gen_program(rnd)
        res = check_text(text)
        assert res.semantic_ran, text                      # генератор даёт верный синтаксис
        pos = [(d.line, d.col) for d in res.diagnostics]
        assert pos == sorted(pos)
        for n in walk(res.program):
            if isinstance(n, EXPR_NODES):
                assert getattr(n, "ty", None) is not None, text
        with_errors += bool(res.diagnostics)
        clean += not res.diagnostics
    assert with_errors > 300 and clean > 5                 # генератор покрывает и ошибочные, и корректные случаи


SAME_CLASS = [["int", "bool"], ["+", "-", "*", "/"], ["<", "<=", ">", ">=", "==", "!="], ["and", "or"],
              ["true", "false", "0", "1", "x", "y", "a", "n"], ["a", "n", "x", "y", "f", "g"]]


def test_checker_survives_class_preserving_mutations_of_valid_programs():
    """Подмена токена на токен того же класса сохраняет синтаксис — анализатор видит много «почти верных» программ."""
    rnd = random.Random(99)
    bases = [src(n).split() for n in ("pos_call", "pos_array", "pos_var_infer", "pos_requires_ensures", "pos_nested",
                                      "pos_while", "pos_bool", "pos_shadowing")]
    ran = 0
    for _ in range(1500):
        toks = list(rnd.choice(bases))
        for _ in range(rnd.randint(1, 3)):
            i = rnd.randrange(len(toks))
            for grp in SAME_CLASS:
                if toks[i] in grp:
                    toks[i] = rnd.choice(grp)
                    break
        res = check_text(" ".join(toks))
        ran += res.semantic_ran
    assert ran > 700


def test_checker_on_hw2_parser_programs_has_no_crash():
    pdir = os.path.join(os.path.dirname(SEM_DIR), "Parser", "tests", "programs")
    for name in sorted(os.listdir(pdir)):
        res = check_text(open(os.path.join(pdir, name), encoding="utf-8").read())
        assert res.semantic_ran                          # программы HW2 синтаксически верны
        assert all(isinstance(d.message, str) and d.message for d in res.diagnostics)


def test_check_program_on_already_parsed_ast():
    from funny_parser import parse
    parsed = parse("function f(a: int) returns int { return a + 1; }")
    res = check_program(parsed.program)
    assert res.ok and str(res.functions["f"]) == "(int) -> int"
