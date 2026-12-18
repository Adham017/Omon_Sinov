"""grading.py — uch xil savol turini baholash testlari."""
import grading
import runner

MC = {"id": 1, "section": "math", "type": "multiple_choice", "text": "2+2?",
      "options": ["3", "4", "5", "6"], "correct": "B"}
FILL_SUM = {"id": 2, "section": "prog", "type": "fill_code", "text": "t",
            "code": "sonlar = [4, 8, 15]\njami = 0\nfor s in sonlar:\n    jami ____ s\nprint(jami)",
            "expected_output": "27", "accepted_answers": ["+="]}
FILL_RANGE = {"id": 3, "section": "prog", "type": "fill_code", "text": "t",
              "code": 'for i in ____(1, 6):\n    print(i, end=" ")',
              "expected_output": "1 2 3 4 5", "accepted_answers": ["range"]}
OUT = {"id": 4, "section": "prog", "type": "output", "text": "t",
       "code": 'ball = 75\nif ball >= 86:\n    print("A\'lo")\nelif ball >= 71:\n    print("Yaxshi")',
       "expected_output": "Yaxshi"}
OUT_MULTI = {"id": 5, "section": "prog", "type": "output", "text": "t",
             "code": "print(1)\nprint(2)", "expected_output": "1\n2"}


# ------------------------------------------------------------ multiple_choice
def test_mc_correct():
    assert grading.grade_answer(MC, "B")["is_correct"]
    assert grading.grade_answer(MC, "b")["is_correct"]


def test_mc_wrong_and_empty():
    assert not grading.grade_answer(MC, "A")["is_correct"]
    assert not grading.grade_answer(MC, "")["is_correct"]
    assert not grading.grade_answer(MC, None)["is_correct"]


# ------------------------------------------------------------ output
def test_output_exact():
    assert grading.grade_answer(OUT, "Yaxshi")["is_correct"]


def test_output_ignores_trailing_spaces_and_last_newline():
    assert grading.grade_answer(OUT, "Yaxshi   \n\n")["is_correct"]
    assert grading.grade_answer(OUT_MULTI, "1  \r\n2 \n")["is_correct"]


def test_output_wrong():
    assert not grading.grade_answer(OUT, "yaxshi")["is_correct"]          # katta-kichik harf muhim
    assert not grading.grade_answer(OUT, " Yaxshi")["is_correct"]         # boshidagi bo'sh joy muhim
    assert not grading.grade_answer(OUT, "Qoniqarli")["is_correct"]
    assert not grading.grade_answer(OUT_MULTI, "1 2")["is_correct"]
    assert not grading.grade_answer(OUT, "")["is_correct"]


# ------------------------------------------------------------ fill_code
def test_fill_accepted_answer_without_running():
    calls = []

    def fake_run(code, answer):
        calls.append(answer)
        return runner.RunResult(ok=True, stdout="")

    ok, out = grading.grade_fill_code(FILL_SUM, " + = ", run=fake_run)
    assert ok and out is None
    assert calls == []          # accepted_answers mos keldi — kod ishga tushirilmadi


def test_fill_alternative_answer_runs_code():
    # "= jami +" ro'yxatda yo'q, lekin ishga tushirilganda 27 chiqaradi
    res = grading.grade_answer(FILL_SUM, "= jami +")
    assert res["is_correct"]
    assert res["run_output"].strip() == "27"


def test_fill_alternative_output_with_spaces():
    code = {"id": 9, "section": "prog", "type": "fill_code", "text": "t",
            "code": "def kvadrat(x):\n    ____ x * x\nprint(kvadrat(5))",
            "expected_output": "25", "accepted_answers": ["return"]}
    assert grading.grade_answer(code, "return")["is_correct"]
    assert not grading.grade_answer(code, "print")["is_correct"]


def test_fill_wrong_answer():
    res = grading.grade_answer(FILL_SUM, "-=")
    assert not res["is_correct"]
    assert res["run_output"].strip() == "-27"


def test_fill_trailing_space_output_matches():
    assert grading.grade_answer(FILL_RANGE, "range")["is_correct"]
    # list(range(...)) bilan ham ishlaydi — natija bir xil
    assert grading.grade_answer(FILL_RANGE, "list(range")["is_correct"] is False  # sintaksis xatosi


def test_fill_forbidden_word_is_wrong_and_not_run():
    res = grading.grade_answer(FILL_SUM, "+= __import__('os').getpid() * 0 +")
    assert not res["is_correct"]
    assert "ishga tushirilmadi" in res["run_output"]


def test_fill_infinite_loop_is_wrong():
    q = {"id": 10, "section": "prog", "type": "fill_code", "text": "t",
         "code": "x = 0\nwhile ____:\n    x += 1\nprint(x)",
         "expected_output": "3", "accepted_answers": ["x < 3"]}
    assert grading.grade_answer(q, "x<3")["is_correct"]
    res = grading.grade_answer(q, "True")
    assert not res["is_correct"]
    assert "vaqt tugadi" in res["run_output"]


def test_fill_empty_answer():
    res = grading.grade_answer(FILL_SUM, "   ")
    assert not res["is_correct"] and res["run_output"] is None


# ------------------------------------------------------------ scores & validation
def test_section_scores():
    qs = [dict(MC, id=1), dict(MC, id=2, section="prog"), dict(MC, id=3, section="logic"),
          dict(MC, id=4, section="logic")]
    summary = grading.section_scores(qs, {1: True, 2: False, 3: True, 4: True})
    assert summary["scores"] == {"math": 1, "prog": 0, "logic": 2}
    assert summary["total"] == 3 and summary["total_max"] == 4


def test_validate_fill_code_requires_blank():
    q = dict(FILL_SUM, code="print(27)")
    assert any("____" in e for e in grading.validate_question(q))
    assert grading.validate_question(FILL_SUM) == []
    two = dict(FILL_SUM, code="____\n____")
    assert grading.validate_question(two)


def test_normalize_output():
    assert grading.normalize_output("a  \nb\t\n\n") == "a\nb"
    assert grading.normalize_output(None) == ""


# ------------------------------------------------------------ write_code
WRITE = {"id": 20, "section": "prog", "type": "write_code", "text": "t",
         "code": "a = 12\nb = 5\n# shu yerga yozing", "expected_output": "17",
         "solution": "a = 12\nb = 5\nprint(a + b)"}
HELLO = {"id": 21, "section": "prog", "type": "write_code", "text": "t", "code": "",
         "expected_output": "Salom, Omon School!", "solution": "print('Salom, Omon School!')"}


def test_write_code_correct():
    res = grading.grade_answer(WRITE, "a = 12\nb = 5\nprint(a + b)")
    assert res["is_correct"] and res["run_output"].strip() == "17"
    assert grading.grade_answer(HELLO, 'print("Salom, Omon School!")  ')["is_correct"]
    # boshqacha yozilgan, lekin natijasi bir xil yechim ham to'g'ri
    assert grading.grade_answer(HELLO, 's = "Salom, Omon School!"\nprint(s)')["is_correct"]


def test_write_code_wrong():
    assert not grading.grade_answer(WRITE, "a = 12\nb = 5\nprint(a - b)")["is_correct"]
    assert not grading.grade_answer(HELLO, 'print("salom, omon school!")')["is_correct"]
    res = grading.grade_answer(WRITE, "print(a +)")
    assert not res["is_correct"] and "SyntaxError" in res["run_output"]


def test_write_code_unchanged_starter_and_empty():
    assert not grading.grade_answer(WRITE, WRITE["code"])["is_correct"]
    assert grading.grade_answer(WRITE, "  ")["run_output"] is None


def test_write_code_forbidden_and_timeout():
    res = grading.grade_answer(HELLO, "import os\nprint('Salom, Omon School!')")
    assert not res["is_correct"] and "ishga tushirilmadi" in res["run_output"]
    res = grading.grade_answer(HELLO, "while True:\n    pass")
    assert not res["is_correct"] and "vaqt tugadi" in res["run_output"]


def test_validate_write_code():
    assert grading.validate_question(WRITE) == []
    assert grading.validate_question(dict(WRITE, solution=""))
    assert grading.validate_question(dict(WRITE, section="math"))


# ------------------------------------------------------------ write_code + yashirin tekshiruv
FUNC = {"id": 30, "section": "prog", "type": "write_code", "text": "t",
        "code": "def juft_yigindi(n):\n    # kodni shu yerga yozing\n    pass",
        "solution": "def juft_yigindi(n):\n    return sum(range(2, n + 1, 2))",
        "checker": "print(juft_yigindi(10))\nprint(juft_yigindi(7))\nprint(juft_yigindi(1))",
        "expected_output": "30\n12\n0"}


def test_checker_correct_solutions():
    assert grading.grade_answer(FUNC, FUNC["solution"])["is_correct"]
    loop = ("def juft_yigindi(n):\n    s = 0\n    for i in range(1, n + 1):\n"
            "        if i % 2 == 0:\n            s += i\n    return s")
    assert grading.grade_answer(FUNC, loop)["is_correct"]


def test_checker_blocks_hardcoded_answer():
    assert not grading.grade_answer(FUNC, "print(30)")["is_correct"]
    only_example = "def juft_yigindi(n):\n    return 30"
    assert not grading.grade_answer(FUNC, only_example)["is_correct"]


def test_checker_off_by_one_is_wrong():
    wrong = "def juft_yigindi(n):\n    return sum(range(2, n, 2))"   # n kirmaydi
    res = grading.grade_answer(FUNC, wrong)
    assert not res["is_correct"] and res["run_output"].startswith("20")


def test_checker_unchanged_starter_is_wrong():
    assert not grading.grade_answer(FUNC, FUNC["code"])["is_correct"]
