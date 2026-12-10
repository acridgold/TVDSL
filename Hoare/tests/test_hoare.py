"""Тесты HW6. Запуск из папки Hoare/:  python3 -m pytest tests -q"""
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import pytest

import smt
from ast_nodes import Binary, BoolLit, IntLit, Unary, Var
from interp import Fault, Machine
from logic import fmt, simplify, subst
from normalize import normalize, parse_expr_text
from testing import check_contract, check_vc, domain
from vcgen import analyze_source
from wp import WP, Unsupported

EX = HERE / "examples"
POSITIVE = ["max3", "sum_to", "divmod", "clamp_at", "calls"]
NEGATIVE = ["sum_to_weak_inv", "divmod_no_b", "clamp_wrong_post"]


def load(path):
    return analyze_source(Path(path).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", POSITIVE)
def test_positive_vcs_hold_on_domain_and_contract_runs(name):
    reports, norms = load(EX / f"{name}.fun")
    for fr in reports:
        for v in fr.vcs:
            r = check_vc(v.formula, fr.types, norms)
            assert r["valid"], (fr.norm.name, v.id, r)
        c = check_contract(fr.norm, norms)
        assert c["ok"], c["failures"]
        assert c["passed"] > 0


@pytest.mark.skipif(not smt.available(), reason="z3 не установлен")
@pytest.mark.parametrize("name", POSITIVE)
def test_positive_vcs_proved_by_z3(name):
    reports, _ = load(EX / f"{name}.fun")
    for fr in reports:
        for v in fr.vcs:
            assert smt.prove(v.formula, fr.types)["status"] == "proved", (fr.norm.name, v.id)


@pytest.mark.parametrize("name,kind", [("sum_to_weak_inv", "exit"), ("divmod_no_b", "decrease"),
                                       ("clamp_wrong_post", "main")])
def test_negative_examples_are_caught(name, kind):
    reports, norms = load(EX / "negative" / f"{name}.fun")
    failed = [v.kind for fr in reports for v in fr.vcs
              if not check_vc(v.formula, fr.types, norms)["valid"]]
    assert failed == [kind]


def test_vc_counts():
    counts = {n: [len(fr.vcs) for fr in load(EX / f"{n}.fun")[0]] for n in POSITIVE}
    assert counts == {"max3": [1], "sum_to": [5], "divmod": [5], "clamp_at": [1], "calls": [1, 1]}


# ---- свойства подстановки и упрощателя на случайных формулах -------------------------------------------

def rand_int(rng, d=2):
    if d == 0 or rng.random() < 0.3:
        return rng.choice([Var("x"), Var("y"), Var("z"), IntLit(rng.randint(-2, 3))])
    if rng.random() < 0.15:
        return Unary("-", rand_int(rng, d - 1))
    return Binary(rng.choice(["+", "-", "*"]), rand_int(rng, d - 1), rand_int(rng, d - 1))


def rand_bool(rng, d=3):
    if d == 0 or rng.random() < 0.25:
        if rng.random() < 0.15:
            return BoolLit(rng.random() < 0.5)
        return Binary(rng.choice(["<", "<=", ">", ">=", "==", "!="]), rand_int(rng), rand_int(rng))
    r = rng.random()
    if r < 0.2:
        return Unary("not", rand_bool(rng, d - 1))
    return Binary(rng.choice(["and", "or", "=>"]), rand_bool(rng, d - 1), rand_bool(rng, d - 1))


ENVS = [{"x": x, "y": y, "z": z} for x in range(-2, 3) for y in range(-2, 3) for z in range(-2, 3)]


def test_simplify_preserves_meaning():
    rng, m = random.Random(1), Machine({})
    for _ in range(300):
        f = rand_bool(rng)
        g = simplify(f)
        for env in ENVS:
            assert m.eval(f, env) == m.eval(g, env), (fmt(f), fmt(g), env)


def test_substitution_lemma():
    """Q[x := e] в состоянии s  ⇔  Q в состоянии s[x := eval(e)]  (основа правила присваивания)."""
    rng, m = random.Random(2), Machine({})
    for _ in range(300):
        q, e = rand_bool(rng), rand_int(rng)
        for env in ENVS[::7]:
            env2 = dict(env)
            env2["x"] = m.eval(e, env)
            assert m.eval(subst(q, {"x": e}), env) == m.eval(q, env2)


def test_parenthesised_output_reparses():
    rng = random.Random(3)
    from funny_parser import parse
    for _ in range(100):
        f = rand_bool(rng)
        if "=>" in fmt(f):                                   # '=>' не в грамматике Funny
            continue
        res = parse(f"function g() requires {fmt(f)} {{ }}")
        assert res.ok, (fmt(f), res.diagnostics)


# ---- wp точно описывает поведение бесциклового кода (и безопасность) ---------------------------------------

def wp_vs_run(src, name, qs, envs):
    reports, norms = analyze_source(src)
    norm = norms[name]
    m = Machine(norms)
    for qtext in qs:
        q = parse_expr_text(qtext)
        P = WP(norm, norms).wp(norm.body, q)
        for env in envs:
            try:
                final, _ = m.run(norm, [env[p] for p, _ in norm.params])
                expected = bool(m.eval(q, final))
            except Fault:
                expected = False
            assert bool(m.eval(P, dict(env))) == expected, (qtext, env)


def test_wp_is_exact_for_max3():
    src = (EX / "max3.fun").read_text(encoding="utf-8")
    envs = [dict(a=a, b=b, c=c) for a in range(-2, 3) for b in range(-2, 3) for c in range(-2, 3)]
    wp_vs_run(src, "max3", ["m > a", "m == b or m == c", "m >= a and m >= b and m >= c", "false", "true"], envs)


def test_wp_is_exact_for_array_store_with_safety():
    src = (EX / "clamp_at.fun").read_text(encoding="utf-8")
    envs = [dict(a=a, i=i, lo=lo, hi=hi) for a in domain("int[]")[:40] for i in range(-1, 4)
            for lo in (-1, 1) for hi in (0, 2)]
    wp_vs_run(src, "clamp_at", ["a[i] >= lo", "a[i] > hi", "length(a) > 1 and a[0] == a[0]"], envs)


def test_loop_wp_is_the_invariant():
    reports, _ = load(EX / "sum_to.fun")
    fr = reports[0]
    top = [s for s in fr.steps if s.rule == "while"][0]
    assert fmt(simplify(top.pre)) == "0 <= i and i <= n and 2 * s == i * (i + 1)"


def test_shadowing_is_renamed():
    src = """function f(n: int) returns (r: int)
    requires true ensures r == 2 * n
    { int x = n; { int x = x + 1; r = x; } r = x + n; }"""
    # внутренний `int x = x + 1` читает внешний x (объявление видит область снаружи)
    reports, norms = analyze_source(src)
    assert set(norms["f"].types) == {"n", "r", "x", "x_1"}
    for v in reports[0].vcs:
        assert check_vc(v.formula, reports[0].types, norms)["valid"]


def test_nested_call_is_rejected():
    src = "function g(a: int) returns (r: int) { r = a; }\nfunction f(a: int) returns (r: int) { r = g(a) + 1; }"
    with pytest.raises(Unsupported):
        analyze_source(src)


def test_return_statement_discards_continuation():
    src = """function f(a: int) returns (r: int)
    ensures r >= 0
    { if (a < 0) { return 0 - a; } r = a; }"""
    reports, norms = analyze_source(src)
    for v in reports[0].vcs:
        assert check_vc(v.formula, reports[0].types, norms)["valid"]
