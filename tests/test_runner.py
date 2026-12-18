"""runner.py — kodni xavfsiz ishga tushirish testlari."""
import time

import pytest

import runner

SUM_CODE = "sonlar = [4, 8, 15]\njami = 0\nfor s in sonlar:\n    jami ____ s\nprint(jami)"


def test_simple_code_runs():
    res = runner.run_code("print(2 + 3)")
    assert res.ok
    assert res.stdout == "5\n"
    assert not res.timed_out


def test_fill_blank_correct_answer():
    res = runner.run_fill(SUM_CODE, "+=")
    assert res.ok and res.stdout.strip() == "27"


def test_fill_blank_wrong_answer_gives_other_output():
    res = runner.run_fill(SUM_CODE, "-=")
    assert res.ok and res.stdout.strip() == "-27"


def test_syntax_error_is_not_ok():
    res = runner.run_fill(SUM_CODE, "+==")
    assert not res.ok
    assert "SyntaxError" in res.stderr


def test_infinite_loop_times_out():
    start = time.monotonic()
    res = runner.run_code("while True:\n    pass")
    assert res.timed_out
    assert not res.ok
    assert time.monotonic() - start < 6


def test_infinite_loop_via_answer_times_out():
    code = "x = 0\nwhile ____:\n    x += 1\nprint(x)"
    res = runner.run_fill(code, "True")
    assert res.timed_out and not res.ok


def test_huge_output_is_limited():
    res = runner.run_code("while True:\n    print('x' * 1000)")
    assert not res.ok
    assert len(res.stdout) <= runner.MAX_OUTPUT_BYTES


def test_stdin_is_empty():
    res = runner.run_code("import sys\nprint(repr(sys.stdin.read()))")
    assert res.ok and res.stdout.strip() == "''"


def test_runs_in_temp_dir():
    res = runner.run_code("import os\nprint(os.listdir('.'))")
    assert res.ok
    assert "app.py" not in res.stdout


@pytest.mark.parametrize("answer", [
    "__import__('os')",
    "import os",
    "open('x')",
    "exec('1')",
    "eval('1')",
    "os.system('ls')",
    "sys.exit()",
    "subprocess",
    "().__class__",
    "getattr(x, 'y')",
    "globals()",
    "IMPORT",
])
def test_forbidden_words_are_rejected(answer):
    assert runner.check_answer(answer) is not None
    res = runner.run_fill(SUM_CODE, answer)
    assert res.rejected is not None
    assert not res.ok
    assert res.stdout == ""


@pytest.mark.parametrize("answer", ["+=", "return", "range", "pos", "cost", "x.sort()"])
def test_harmless_answers_are_allowed(answer):
    assert runner.check_answer(answer) is None


def test_long_answer_rejected():
    assert runner.check_answer("a" * 41) is not None
    assert runner.check_answer("a" * 40) is None


def test_multiline_answer_rejected():
    assert runner.check_answer("1\nprint(2)") is not None


def test_memory_limit():
    res = runner.run_code("x = 'a' * (1024 * 1024 * 1024)\nprint(len(x))")
    assert not res.ok


# ------------------------------------------------------------ write_code
def test_student_code_runs():
    res = runner.run_student_code("a = 12\nb = 5\nprint(a + b)")
    assert res.ok and res.stdout.strip() == "17"


@pytest.mark.parametrize("code", [
    "import os\nprint(1)",
    "print(open('app.py').read())",
    "print(().__class__)",
    "exec('print(1)')",
])
def test_student_code_forbidden(code):
    res = runner.run_student_code(code)
    assert res.rejected and not res.ok and res.stdout == ""


def test_student_code_limits():
    assert runner.check_code("") is not None
    assert runner.check_code("x = 1\n" * 31) is not None
    assert runner.check_code("print(1)  # " + "a" * 600) is not None
    assert runner.check_code("for i in range(3):\n    print(i)") is None


def test_student_code_infinite_loop():
    res = runner.run_student_code("while True:\n    x = 1")
    assert res.timed_out and not res.ok


def test_student_code_with_hidden_checker():
    code = "def kvadrat(x):\n    return x * x"
    res = runner.run_student_code(code, "print(kvadrat(3))\nprint(kvadrat(-2))")
    assert res.ok and res.stdout == "9\n4\n"


def test_checker_not_scanned_but_student_code_is():
    # tekshiruvchi kod admin tomonidan yoziladi — unda "import" bo'lishi mumkin
    res = runner.run_student_code("x = 2", "import math\nprint(math.sqrt(x * 8))")
    assert res.ok and res.stdout.strip() == "4.0"
    assert runner.run_student_code("import math", "print(1)").rejected
