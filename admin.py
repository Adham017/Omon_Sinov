"""Admin paneli: natijalar, savollar, sozlamalar, import/eksport."""
from __future__ import annotations

import hmac
import io
import json
import time
from datetime import datetime
from functools import wraps

from flask import (Blueprint, Response, current_app, flash, g, jsonify,
                   redirect, render_template, request, send_file, session,
                   url_for)

import grading
import models
import runner

bp = Blueprint("admin", __name__, url_prefix="/admin")

FINISH_REASONS = {"submitted": "O'quvchi yakunladi", "timeout": "Vaqt tugadi"}


def fmt_time(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M") if ts else ""


def fmt_birth(value: str) -> str:
    """2005-03-14 -> 14.03.2005"""
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d.%m.%Y")
    except (TypeError, ValueError):
        return value or ""


def fmt_duration(attempt) -> str:
    end = attempt["finished_at"] or time.time()
    secs = int(end - attempt["started_at"])
    return f"{secs // 60} daq {secs % 60:02d} s"


@bp.app_template_filter("dt")
def _dt_filter(ts):
    return fmt_time(ts)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            if request.path.startswith("/admin/api/"):
                return jsonify(error="Avval tizimga kiring."), 401
            return redirect(url_for("admin.login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        given = request.form.get("password", "")
        expected = current_app.config["ADMIN_PASSWORD"]
        if not expected:
            error = "Admin paroli sozlanmagan: serverda ADMIN_PASSWORD muhit o'zgaruvchisini o'rnating."
            return render_template("admin/login.html", error=error)
        if hmac.compare_digest(given.encode(), expected.encode()):
            session["is_admin"] = True
            target = request.args.get("next") or ""
            if not target.startswith("/admin"):
                target = url_for("admin.results")
            return redirect(target)
        time.sleep(1)  # parolni tez-tez sinab ko'rishni sekinlashtiradi
        error = "Parol noto'g'ri."
    return render_template("admin/login.html", error=error)


@bp.post("/logout")
def logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin.login"))


# ------------------------------------------------------------------ results

def _status(attempt) -> tuple[str, str]:
    if attempt["status"] == "active":
        return "Jarayonda", "active"
    if attempt["total"] is None:
        return "Hisoblanmoqda", "active"
    return ("O'tdi", "pass") if attempt["passed"] else ("O'tmadi", "fail")


@bp.get("/")
@login_required
def results():
    models.finish_expired(g.db)
    rows = []
    for a in models.list_attempts(g.db):
        label, css = _status(a)
        rows.append({"a": a, "status": label, "status_css": css})
    return render_template("admin/results.html", rows=rows)


@bp.get("/attempt/<int:attempt_id>")
@login_required
def attempt_detail(attempt_id):
    models.finish_expired(g.db)
    a = models.get_attempt(g.db, attempt_id=attempt_id)
    if a is None:
        return redirect(url_for("admin.results"))
    questions = models.attempt_questions(a)
    answers = models.get_answers(g.db, a["id"])
    items = []
    for i, q in enumerate(questions, 1):
        ans = answers.get(q["id"]) or {}
        given = ans.get("answer")
        items.append({"n": i, "q": q, "given": given, "flagged": ans.get("flagged"),
                      "is_correct": ans.get("is_correct"), "run_output": ans.get("run_output")})
    label, css = _status(a)
    return render_template("admin/attempt.html", a=a, items=items, status=label, status_css=css,
                           reason=FINISH_REASONS.get(a["finish_reason"] or "", ""),
                           duration=fmt_duration(a), letters=grading.LETTERS,
                           birth=fmt_birth(a["birth_date"]))


@bp.post("/attempt/<int:attempt_id>/delete")
@login_required
def attempt_delete(attempt_id):
    models.delete_attempt(g.db, attempt_id)
    flash("Natija o'chirildi. O'quvchi testni qayta topshirishi mumkin.")
    return redirect(url_for("admin.results"))


@bp.post("/attempt/<int:attempt_id>/finish")
@login_required
def attempt_force_finish(attempt_id):
    a = models.get_attempt(g.db, attempt_id=attempt_id)
    if a is not None and a["status"] == "active":
        models.finish_attempt(g.db, a, reason="submitted")
        flash("Test majburan yakunlandi.")
    return redirect(url_for("admin.attempt_detail", attempt_id=attempt_id))


@bp.get("/export.xlsx")
@login_required
def export_xlsx():
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    models.finish_expired(g.db)
    wb = Workbook()
    ws = wb.active
    ws.title = "Natijalar"
    headers = ["№", "Familiya", "Ism", "Otasining ismi", "Tug'ilgan sana", "Universitet",
               "Viloyat", "Tuman / shahar", "Telefon", "Email", "Sana", "Matematika", "Dasturlash",
               "Mantiqiy dasturlash", "Jami", "Maks.", "Holat", "Oyna almashtirish", "Sarflangan vaqt"]
    ws.append(headers)
    head_fill = PatternFill("solid", fgColor="017C43")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, a in enumerate(models.list_attempts(g.db), 1):
        label, _ = _status(a)
        ws.append([i, a["last_name"] or a["full_name"], a["first_name"], a["middle_name"],
                   fmt_birth(a["birth_date"]), a["university"], a["region"], a["district"],
                   a["phone"], a["email"], fmt_time(a["started_at"]),
                   a["score_math"], a["score_prog"], a["score_logic"], a["total"], a["total_max"],
                   label, a["tab_switches"], fmt_duration(a)])
    widths = [5, 18, 14, 18, 13, 28, 20, 20, 16, 26, 17, 12, 12, 12, 8, 8, 12, 12, 15]
    for idx, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = w
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"omon_sinov_natijalar_{datetime.now():%Y%m%d_%H%M}.xlsx"
    return send_file(buf, as_attachment=True, download_name=name,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ------------------------------------------------------------------ questions

@bp.get("/questions")
@login_required
def questions():
    grouped = {s: models.list_questions(g.db, s) for s in grading.SECTIONS}
    return render_template("admin/questions.html", grouped=grouped)


def _form_to_question(form) -> dict:
    qtype = form.get("type", "multiple_choice")
    return {
        "section": form.get("section", ""),
        "type": qtype,
        "text": form.get("text", ""),
        "code": form.get("code", ""),
        "options": [form.get(f"option_{l}", "") for l in grading.LETTERS],
        "correct": form.get("correct", ""),
        "expected_output": form.get("expected_output", ""),
        "accepted_answers": [line for line in form.get("accepted_answers", "").splitlines() if line.strip()],
        "solution": form.get("solution", ""),
        "checker": form.get("checker", ""),
        "explanation": form.get("explanation", ""),
    }


@bp.route("/questions/new", methods=["GET", "POST"])
@bp.route("/questions/<int:qid>/edit", methods=["GET", "POST"])
@login_required
def question_form(qid=None):
    question = models.get_question(g.db, qid) if qid else None
    if qid and question is None:
        return redirect(url_for("admin.questions"))
    errors = []
    if request.method == "POST":
        data = _form_to_question(request.form)
        errors = grading.validate_question(models.clean_question(data))
        if not errors:
            models.save_question(g.db, data, qid)
            flash("Savol saqlandi.")
            return redirect(url_for("admin.questions") + f"#sec-{data['section']}")
        question = data
    if question is None:
        question = {"section": request.args.get("section", "prog"),
                    "type": request.args.get("type", "multiple_choice"),
                    "text": "", "code": "", "options": ["", "", "", ""], "correct": "A",
                    "expected_output": "", "accepted_answers": [], "solution": "", "checker": "", "explanation": ""}
    return render_template("admin/question_form.html", q=question, qid=qid, errors=errors,
                           letters=grading.LETTERS, sections=grading.SECTIONS,
                           types=grading.QUESTION_TYPES)


@bp.post("/questions/<int:qid>/delete")
@login_required
def question_delete(qid):
    models.delete_question(g.db, qid)
    flash("Savol o'chirildi.")
    return redirect(url_for("admin.questions"))


@bp.post("/api/check")
@login_required
def api_check():
    """'Tekshirish' tugmasi: kodni (to'g'ri javob bilan) ishga tushiradi."""
    data = request.get_json(silent=True) or {}
    qtype = data.get("type")
    code = (data.get("code") or "").replace("\r\n", "\n")
    expected = data.get("expected_output") or ""
    if qtype == "fill_code":
        count = code.count(runner.BLANK)
        if count != 1:
            return jsonify(ok=False, error="Kodda aynan bitta ____ bo'lishi kerak."), 400
        answers = [a.strip() for a in (data.get("accepted_answers") or []) if a.strip()]
        if not answers:
            return jsonify(ok=False, error="Qabul qilinadigan javob kiriting."), 400
        results = []
        for ans in answers:
            # Admin javobi ishonchli, lekin baribir sandboxda ishlaydi.
            res = runner.run_code(runner.fill_blank(code, ans))
            results.append({"answer": ans, "output": res.display,
                            "match": res.ok and grading.outputs_match(res.stdout, expected)})
        return jsonify(ok=True, results=results, all_match=all(r["match"] for r in results))
    if qtype == "write_code":
        solution = (data.get("solution") or "").replace("\r\n", "\n")
        if not solution.strip():
            return jsonify(ok=False, error="Namuna yechimni kiriting."), 400
        checker = (data.get("checker") or "").replace("\r\n", "\n").strip()
        program = solution.rstrip() + ("\n\n" + checker + "\n" if checker else "")
        res = runner.run_code(program)
        match = res.ok and grading.outputs_match(res.stdout, expected)
        warn = runner.check_code(solution)
        out = res.display + (f"\n[diqqat: o'quvchi shunday yozsa rad etiladi — {warn}]" if warn else "")
        return jsonify(ok=True, results=[{"answer": None, "output": out, "match": match}], all_match=match)
    if qtype == "output":
        res = runner.run_code(code)
        return jsonify(ok=True, results=[{"answer": None, "output": res.display,
                                          "match": res.ok and grading.outputs_match(res.stdout, expected)}],
                       all_match=res.ok and grading.outputs_match(res.stdout, expected))
    return jsonify(ok=False, error="Bu savol turi uchun tekshirish yo'q."), 400


@bp.get("/questions/export.json")
@login_required
def questions_export():
    payload = json.dumps(models.export_questions(g.db), ensure_ascii=False, indent=2)
    return Response(payload, mimetype="application/json",
                    headers={"Content-Disposition":
                             f"attachment; filename=omon_savollar_{datetime.now():%Y%m%d}.json"})


@bp.post("/questions/import")
@login_required
def questions_import():
    file = request.files.get("file")
    if not file or not file.filename:
        flash("JSON faylni tanlang.", "error")
        return redirect(url_for("admin.questions"))
    try:
        items = json.loads(file.read().decode("utf-8-sig"))
        count = models.import_questions(g.db, items, replace=request.form.get("mode") == "replace")
    except (ValueError, UnicodeDecodeError) as exc:
        flash(f"Import xatosi: {exc}", "error")
        return redirect(url_for("admin.questions"))
    flash(f"{count} ta savol import qilindi.")
    return redirect(url_for("admin.questions"))


# ------------------------------------------------------------------ settings

@bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings_page():
    errors = []
    counts = {s: len(models.list_questions(g.db, s)) for s in grading.SECTIONS}
    if request.method == "POST":
        values = {}
        limits = {"duration_minutes": (1, 600), "pass_score": (0, 1000),
                  "count_math": (0, 500), "count_prog": (0, 500), "count_logic": (0, 500)}
        for key, (lo, hi) in limits.items():
            try:
                v = int(request.form.get(key, ""))
            except ValueError:
                errors.append(f"{key}: butun son kiriting.")
                continue
            if not lo <= v <= hi:
                errors.append(f"{key}: {lo}..{hi} oralig'ida bo'lsin.")
            values[key] = v
        if not errors:
            for s in grading.SECTIONS:
                if values[f"count_{s}"] > counts[s]:
                    errors.append(f"{grading.SECTION_NAMES[s]}: bazada faqat {counts[s]} ta savol bor.")
            total = sum(values[f"count_{s}"] for s in grading.SECTIONS)
            if total == 0:
                errors.append("Kamida bitta savol olinishi kerak.")
            if values["pass_score"] > total:
                errors.append("O'tish bali jami savollar sonidan katta bo'lmasin.")
        if not errors:
            models.save_settings(g.db, values)
            flash("Sozlamalar saqlandi. Yangi boshlangan testlarga qo'llanadi.")
            return redirect(url_for("admin.settings_page"))
    return render_template("admin/settings.html", errors=errors, counts=counts,
                           form=request.form if errors else None)
