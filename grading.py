"""Javoblarni baholash. Uch xil savol turi: multiple_choice, fill_code, output."""
from __future__ import annotations

import re
from typing import Callable

import runner

SECTIONS = ("math", "prog", "logic")
SECTION_NAMES = {
    "math": "Matematika",
    "prog": "Dasturlash (Python)",
    "logic": "Mantiqiy dasturlash",
}
QUESTION_TYPES = ("multiple_choice", "fill_code", "output", "write_code")
TYPE_NAMES = {
    "multiple_choice": "Test (A/B/C/D)",
    "fill_code": "Tushib qolgan kod",
    "output": "Natijani top",
    "write_code": "Kod yozish",
}
LETTERS = ("A", "B", "C", "D")


def normalize_output(text: str | None) -> str:
    """Qator oxiridagi bo'sh joylar va oxirgi bo'sh qatorlarni olib tashlaydi."""
    if text is None:
        return ""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = [line.rstrip() for line in lines]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def outputs_match(actual: str | None, expected: str | None) -> bool:
    return normalize_output(actual) == normalize_output(expected)


def grade_multiple_choice(question: dict, answer: str | None) -> bool:
    if not answer:
        return False
    return answer.strip().upper() == str(question.get("correct", "")).strip().upper()


def grade_output(question: dict, answer: str | None) -> bool:
    if answer is None or answer.strip() == "":
        return False
    return outputs_match(answer, question.get("expected_output", ""))


def grade_fill_code(question: dict, answer: str | None,
                    run: Callable[[str, str], runner.RunResult] = runner.run_fill
                    ) -> tuple[bool, str | None]:
    """(to'g'rimi, ishga tushirilgan bo'lsa natija matni)."""
    if answer is None or answer.strip() == "":
        return False, None
    squashed = _squash(answer)
    for accepted in question.get("accepted_answers") or []:
        if squashed == _squash(accepted):
            return True, None
    result = run(question.get("code", ""), answer.strip())
    correct = (result.ok and not result.rejected
               and outputs_match(result.stdout, question.get("expected_output", "")))
    return correct, result.display


def grade_write_code(question: dict, answer: str | None,
                     run: Callable[..., runner.RunResult] = runner.run_student_code
                     ) -> tuple[bool, str | None]:
    """O'quvchi yozgan dastur ishga tushiriladi, natija expected_output bilan solishtiriladi."""
    if answer is None or answer.strip() == "":
        return False, None
    starter = (question.get("code") or "").strip()
    if starter and answer.strip() == starter:
        return False, "[o'zgartirilmagan boshlang'ich kod]"
    result = run(answer, question.get("checker") or "")
    correct = (result.ok and not result.rejected
               and outputs_match(result.stdout, question.get("expected_output", "")))
    return correct, result.display


def grade_answer(question: dict, answer: str | None) -> dict:
    qtype = question.get("type")
    if qtype == "multiple_choice":
        return {"is_correct": grade_multiple_choice(question, answer), "run_output": None}
    if qtype == "output":
        return {"is_correct": grade_output(question, answer), "run_output": None}
    if qtype == "fill_code":
        ok, out = grade_fill_code(question, answer)
        return {"is_correct": ok, "run_output": out}
    if qtype == "write_code":
        ok, out = grade_write_code(question, answer)
        return {"is_correct": ok, "run_output": out}
    raise ValueError(f"Noma'lum savol turi: {qtype}")


def section_scores(questions: list[dict], results: dict) -> dict:
    """results: {question_id: is_correct}. Bo'limlar bo'yicha ball va maksimum."""
    scores = {s: 0 for s in SECTIONS}
    maxima = {s: 0 for s in SECTIONS}
    for q in questions:
        sec = q["section"]
        maxima[sec] = maxima.get(sec, 0) + 1
        if results.get(q["id"]):
            scores[sec] = scores.get(sec, 0) + 1
    return {"scores": scores, "max": maxima, "total": sum(scores.values()),
            "total_max": sum(maxima.values())}


def validate_question(data: dict) -> list[str]:
    """Admin formasi va JSON import uchun savolni tekshiradi. Xatolar ro'yxati."""
    errors = []
    if data.get("section") not in SECTIONS:
        errors.append("Bo'lim noto'g'ri.")
    qtype = data.get("type")
    if qtype not in QUESTION_TYPES:
        errors.append("Savol turi noto'g'ri.")
        return errors
    if qtype != "multiple_choice" and data.get("section") != "prog":
        errors.append("Kodli savollar faqat Dasturlash bo'limida bo'ladi.")
    if not (data.get("text") or "").strip():
        errors.append("Savol matni bo'sh.")
    if qtype == "multiple_choice":
        opts = data.get("options") or []
        if len(opts) != 4 or any(not str(o).strip() for o in opts):
            errors.append("4 ta variantning hammasi to'ldirilishi kerak.")
        if str(data.get("correct", "")).upper() not in LETTERS:
            errors.append("To'g'ri javob A, B, C yoki D bo'lishi kerak.")
    else:
        code = data.get("code") or ""
        if not code.strip() and qtype != "write_code":
            errors.append("Kod bo'sh.")
        if not normalize_output(data.get("expected_output")):
            errors.append("Kutilgan natija (expected_output) bo'sh.")
    if qtype == "write_code" and not (data.get("solution") or "").strip():
        errors.append("Namuna yechimni kiriting (Tekshirish uchun kerak).")
    if qtype == "fill_code":
        count = (data.get("code") or "").count(runner.BLANK)
        if count == 0:
            errors.append("Kodda bo'sh joy ____ yo'q.")
        elif count > 1:
            errors.append("Kodda faqat bitta ____ bo'lishi kerak.")
        if not [a for a in (data.get("accepted_answers") or []) if str(a).strip()]:
            errors.append("Kamida bitta qabul qilinadigan javob kiriting.")
    return errors
