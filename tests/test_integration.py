"""Сквозные тесты финального компилятора: .funny -> .class -> JVM."""
from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from funnyc.driver import (CompileError, build_runtime, check_source,
                           compile_source, dump_ast, dump_cfg, dump_ir,
                           dump_tokens, parse_source, run_class)

ROOT = Path(__file__).resolve().parent.parent
EX = ROOT / "examples"
JAVA = shutil.which("java")
pytestmark = pytest.mark.skipif(JAVA is None, reason="JVM not installed")


def _compile(tmp_path, source: str, filename="prog.funny"):
    return compile_source(source, filename, str(tmp_path / "out"))


def _run(tmp_path, source: str, args, filename="prog.funny"):
    res = _compile(tmp_path, source, filename)
    return run_class(res, [str(a) for a in args])


def test_spec_examples_parse():
    for name in ("sqrt.funny", "reverse.funny"):
        res = parse_source((EX / name).read_text())
        assert res.ok, [str(d) for d in res.diagnostics]
        assert res.program.functions


def test_stage_dumps_work():
    src = (EX / "sqrt.funny").read_text()
    tokens = dump_tokens(src)
    assert "KW_FUNCTION" not in tokens and "IDENT" in tokens
    assert "Quantifier" not in dump_ast(src)
    assert "function main" in dump_ir(src)
    assert "function main" in dump_ir(src, optimized=True)
    assert "while_head" in dump_cfg(src)


@pytest.mark.parametrize("n,expected", [(0, 0), (1, 1), (2, 1), (4, 2),
                                        (9, 3), (10, 3), (16, 4), (17, 4),
                                        (1000000, 1000)])
def test_sqrt(tmp_path, n, expected):
    src = (EX / "sqrt.funny").read_text()
    proc = _run(tmp_path, src, [n], "sqrt.funny")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == str(expected)


@pytest.mark.parametrize("arr,n,expected", [
    ("1,2,3,4,5", 5, "[5, 4, 3, 2, 1]"),
    ("1,2,3,4", 4, "[4, 3, 2, 1]"),
    ("7", 1, "[7]"),
    ("9,8", 2, "[8, 9]"),
])
def test_reverse(tmp_path, arr, n, expected):
    src = (EX / "reverse.funny").read_text()
    proc = _run(tmp_path, src, [arr, n], "reverse.funny")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == expected


def test_int_division_and_comparison(tmp_path):
    src = """
div(a: int, b: int) => a / b
eq(a: int, b: int) => a == b
main(a: int, b: int) returns r: int { r = div(a, b); }
"""
    assert _run(tmp_path, src, [7, 2]).stdout.strip() == "3"
    assert _run(tmp_path, src, [-7, 2]).stdout.strip() == "-3"


def test_bool_result_prints_true_false(tmp_path):
    src = """
main(a: int, b: int) returns r: bool {
if (a == b) { r = true; } else { r = false; }
}
"""
    assert _run(tmp_path, src, [1, 1]).stdout.strip() == "true"
    assert _run(tmp_path, src, [1, 2]).stdout.strip() == "false"


def test_multi_return_is_int_array(tmp_path):
    src = """
pair(a: int) requires a >= 0 returns (x: int, y: int) uses t: int {
x = a;
y = a + 1;
}
"""
    proc = _run(tmp_path, src, [5], "pair.funny")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "[5, 6]"


def test_quantifier_requires_bool_body(tmp_path):
    src = "main(a: int) returns r: int requires forall(j: int | j) { r = a; }\n"
    with pytest.raises(CompileError) as e:
        _compile(tmp_path, src)
    assert any("quantifier body must be bool" in x for x in e.value.lines)


def test_quantified_variable_is_scoped(tmp_path):
    src = "main(a: int) returns r: int ensures j >= 0 { r = a; }\n"
    with pytest.raises(CompileError) as e:
        _compile(tmp_path, src)
    assert any("use of undeclared 'j'" in x for x in e.value.lines)


def test_pure_function_result_inference(tmp_path):
    src = """
minus(a: int, b: int, c: int) =>
(not(a >= b) or (a - b) * (a - b) <= c) and (not(a < b) or 0 <= c)
main(n: int) returns r: bool { r = minus(n, 2, 3); }
"""
    assert _run(tmp_path, src, [1]).stdout.strip() == "true"
    assert _run(tmp_path, src, [5]).stdout.strip() == "false"


def test_type_error_has_position(tmp_path):
    src = "main(n: int) returns r: int {\n  r = true;\n}\n"
    with pytest.raises(CompileError) as e:
        _compile(tmp_path, src)
    assert any("2:" in x and "cannot assign bool to int" in x
               for x in e.value.lines)


def test_syntax_error_has_position(tmp_path):
    src = "main(n: int) returns r: int {\n  r = (n + 1;\n}\n"
    with pytest.raises(CompileError) as e:
        _compile(tmp_path, src)
    assert any("2:" in x for x in e.value.lines)


def test_param_write_is_rejected(tmp_path):
    src = 'function f(a: int[]) {\n  a[0] = 1;\n}\n'
    with pytest.raises(CompileError) as e:
        _compile(tmp_path, src)
    assert any("cannot assign to parameter 'a'" in x for x in e.value.lines)
    assert any("2:3" in x or "2:5" in x for x in e.value.lines)


def test_division_by_zero_is_jvm_exception(tmp_path):
    src = 'div(a: int, b: int) => a / b\nmain(a: int, b: int) returns r: int { r = div(a, b); }\n'
    proc = _run(tmp_path, src, [1, 0])
    assert proc.returncode != 0
    assert "ArithmeticException" in proc.stderr


def test_array_out_of_bounds_is_jvm_exception(tmp_path):
    src = (EX / "reverse.funny").read_text()
    proc = _run(tmp_path, src, ["1,2", 5], "reverse.funny")
    assert proc.returncode != 0
    assert "ArrayIndexOutOfBoundsException" in proc.stderr


def test_assert_false_throws(tmp_path):
    src = 'main(a: int) returns r: int { assert a > 0; r = a; }\n'
    assert _run(tmp_path, src, [1]).stdout.strip() == "1"
    proc = _run(tmp_path, src, [0])
    assert proc.returncode != 0
    assert "AssertionError" in proc.stderr


def test_runtime_jar(tmp_path):
    jar = tmp_path / "funny-runtime.jar"
    build_runtime(str(tmp_path / "rt"), str(jar))
    assert jar.exists()
    with zipfile.ZipFile(jar) as z:
        names = z.namelist()
    assert "funny/runtime/ImmutableIntArray.class" in names
    assert "funny/runtime/FunnyRuntime.class" in names
