"""Omon Sinov — Omon School treningga qabul testi.

Ishga tushirish:  python app.py
"""
from __future__ import annotations

import os
import secrets
import time
from datetime import date
from functools import wraps

from dotenv import load_dotenv
from flask import (Flask, g, jsonify, redirect, render_template, request,
                   session, url_for)

import grading
import models
import sheets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
GRACE_SECONDS = 5  # tarmoq kechikishi uchun vaqt tugagandan keyingi zaxira
ON_VERCEL = bool(os.environ.get("VERCEL"))  # Vercel serverida ishlayaptimi


def _ensure_env() -> None:
    """Birinchi ishga tushishda .env faylini standart qiymatlar bilan yaratadi.
    Vercel'da fayl yozilmaydi: sozlamalar Vercel muhit o'zgaruvchilaridan olinadi."""
    if not ON_VERCEL and not os.path.exists(ENV_PATH):
        try:
            with open(ENV_PATH, "w", encoding="utf-8") as f:
                f.write("# Omon Sinov sozlamalari\n"
                        "ADMIN_PASSWORD=omon2026\n"
                        f"SECRET_KEY={secrets.token_hex(32)}\n"
                        "HOST=0.0.0.0\n"
                        "PORT=5000\n")
        except OSError:
            pass
    if os.path.exists(ENV_PATH):
        load_dotenv(ENV_PATH)


def create_app(db_path: str | None = None) -> Flask:
    _ensure_env()
    if db_path:
        models.DB_PATH = db_path
    app = Flask(__name__)

    conn = models.connect()
    models.init_db(conn)
    # SECRET_KEY berilmasa, bazada saqlanadigan kalit ishlatiladi: bir nechta
    # server nusxasi (Vercel) bir xil sessiya kalitiga ega bo'ladi.
    secret_key = os.environ.get("SECRET_KEY") or models.get_secret(conn, "secret_key")
    conn.close()

    app.config.update(
        SECRET_KEY=secret_key,
        # Internetda (Vercel) standart parol ishlatilmaydi: ADMIN_PASSWORD majburiy.
        ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD") or ("" if ON_VERCEL else "omon2026"),
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=ON_VERCEL,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        JSON_AS_ASCII=False,
    )
    app.json.ensure_ascii = False
    # Yakunlangan test natijasi Google Sheets'ga yuboriladi (sozlangan bo'lsa).
    models.on_finish = sheets.send_attempt

    @app.before_request
    def _open_db():
        g.db = models.connect()

    @app.teardown_request
    def _close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.context_processor
    def _globals():
        settings = models.get_settings(g.db) if "db" in g else models.DEFAULT_SETTINGS
        total = settings["count_math"] + settings["count_prog"] + settings["count_logic"]
        return {
            "has_logo": os.path.exists(os.path.join(app.static_folder, "img", "logo.png")),
            "SECTION_NAMES": grading.SECTION_NAMES,
            "TYPE_NAMES": grading.TYPE_NAMES,
            "settings": settings,
            "total_questions": total,
        }

    register_student_routes(app)
    from admin import bp as admin_bp
    app.register_blueprint(admin_bp)
    return app


# ------------------------------------------------------------------ helpers

def current_attempt():
    token = session.get("attempt_token")
    if not token:
        return None
    return models.get_attempt(g.db, token=token)


def finish_if_expired(attempt):
    if attempt and attempt["status"] == "active" and time.time() > attempt["deadline"] + GRACE_SECONDS:
        return models.finish_attempt(g.db, attempt, reason="timeout")
    return attempt


def require_active_attempt(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        attempt = finish_if_expired(current_attempt())
        if attempt is None:
            return jsonify(error="Sessiya topilmadi. Qaytadan kiring."), 401
        if attempt["status"] != "active":
            return jsonify(error="Test yakunlangan.", finished=True), 409
        g.attempt = attempt
        return view(*args, **kwargs)
    return wrapper


# O'zbekiston mobil operatorlari kodlari (+998 dan keyingi 2 raqam):
# Beeline 90, 91, 20 · Ucell 93, 94, 50 · Mobiuz 88, 97 · Uzmobile 77, 95, 99
# · Perfectum 98 · Humans 33 · 55. Yangi kod chiqsa, shu ro'yxatga va
# static/js/start.js dagi PHONE_CODES ga qo'shing.
PHONE_CODES = ("20", "33", "50", "55", "77", "88", "90", "91", "93", "94", "95", "97", "98", "99")


def phone_problem(phone: str) -> str:
    """+998XXXXXXXXX raqamini tekshiradi. To'g'ri bo'lsa bo'sh satr, aks holda xato matni."""
    if not (len(phone) == 13 and phone.startswith("+998") and phone[1:].isdigit()):
        return ("Telefon raqamini to'liq kiriting: +998 dan keyin 9 ta raqam "
                "(masalan, 90 123 45 67).")
    code, rest = phone[4:6], phone[6:]
    if code not in PHONE_CODES:
        return (f"\"{code}\" — bunday operator kodi yo'q. Raqamning boshini tekshiring "
                "(masalan, 90, 91, 93, 94, 97, 99, 33, 88).")
    if len(set(rest)) == 1:
        return "Telefon raqami haqiqiyga o'xshamaydi. O'z raqamingizni kiriting."
    return ""


def uz_phone(raw: str) -> str:
    """Formadagi raqamni +998XXXXXXXXX ko'rinishiga keltiradi.

    Formada +998 oldindan yozilgan, o'quvchi faqat 9 ta raqamni kiritadi.
    """
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if len(digits) == 9:
        digits = "998" + digits
    return "+" + digits if digits else ""


def validate_profile(form) -> tuple[dict, list[str]]:
    """Kirish formasidagi shaxsiy ma'lumotlarni tozalaydi va tekshiradi."""
    def clean(name, limit=100):
        return " ".join((form.get(name) or "").split())[:limit]

    p = {
        "last_name": clean("last_name", 50),
        "first_name": clean("first_name", 50),
        "middle_name": clean("middle_name", 50),
        "birth_date": clean("birth_date", 10),
        "university": clean("university", 150),
        "district": clean("district", 100),
    }
    errors = []
    for key, label in (("last_name", "Familiya"), ("first_name", "Ism"),
                       ("middle_name", "Otasining ismi")):
        if len(p[key]) < 2:
            errors.append(f"{label}ni kiriting.")
    try:
        born = date.fromisoformat(p["birth_date"])
        age = (date.today() - born).days / 365.25
        if not 10 <= age <= 80:
            errors.append("Tug'ilgan sanani tekshiring.")
    except ValueError:
        errors.append("Tug'ilgan sanani (kun, oy, yil) kiriting.")
    if len(p["university"]) < 2:
        errors.append("Qaysi universitetda o'qishingizni kiriting.")
    if len(p["district"]) < 2:
        errors.append("Tuman yoki shaharni kiriting.")
    return p, errors


def public_question(q: dict, number: int) -> dict:
    """O'quvchiga yuboriladigan savol: to'g'ri javob va kalit YO'Q."""
    item = {
        "id": q["id"],
        "number": number,
        "section": q["section"],
        "section_name": grading.SECTION_NAMES[q["section"]],
        "type": q["type"],
        "text": q["text"],
        "code": q.get("code") or "",
    }
    if q["type"] == "multiple_choice":
        letters = q.get("opt_order") or list(grading.LETTERS)
        item["options"] = [{"value": letter, "text": q["options"][grading.LETTERS.index(letter)]}
                           for letter in letters]
    elif q["type"] == "write_code" and (q.get("checker") or "").strip():
        pass  # yashirin tekshiruv: kutilgan natija ko'rsatilmaydi (misollar matnda)
    elif q["type"] in ("fill_code", "write_code"):
        item["expected_output"] = q.get("expected_output", "")
    return item


def remaining_seconds(attempt) -> int:
    return max(0, int(attempt["deadline"] - time.time()))


# ------------------------------------------------------------------ routes

def register_student_routes(app: Flask) -> None:

    @app.get("/")
    def index():
        attempt = finish_if_expired(current_attempt())
        if attempt is not None:
            return redirect(url_for("test_page" if attempt["status"] == "active" else "result_page"))
        return render_template("index.html", today=date.today().isoformat())

    @app.post("/start")
    def start():
        profile, errors = validate_profile(request.form)
        full_name = " ".join(p for p in (profile["last_name"], profile["first_name"],
                                         profile["middle_name"]) if p)
        phone = uz_phone(request.form.get("phone"))
        phone_error = phone_problem(phone)
        if phone_error:
            errors.append(phone_error)
        if not models.list_questions(g.db):
            errors.append("Bazada savollar yo'q. Administratorga murojaat qiling.")
        if errors:
            return render_template("index.html", errors=errors, form=request.form,
                                   today=date.today().isoformat()), 400

        existing = finish_if_expired(models.find_attempt_by_phone(g.db, phone))
        if existing is not None and existing["status"] == "active":
            # Kompyuter o'chib qolgan bo'lsa — shu joydan davom etadi.
            attempt = existing
        elif existing is not None:
            return render_template(
                "index.html", form=request.form, today=date.today().isoformat(),
                errors=["Bu telefon raqami bilan test allaqachon topshirilgan. "
                        "Qayta topshirish uchun administratorga murojaat qiling."]), 409
        else:
            attempt = models.create_attempt(g.db, full_name, phone, profile)
        session.clear()
        session["attempt_token"] = attempt["token"]
        session.permanent = True
        return redirect(url_for("test_page"))

    @app.get("/test")
    def test_page():
        attempt = finish_if_expired(current_attempt())
        if attempt is None:
            return redirect(url_for("index"))
        if attempt["status"] != "active":
            return redirect(url_for("result_page"))
        return render_template("test.html", attempt=attempt)

    @app.get("/result")
    def result_page():
        attempt = finish_if_expired(current_attempt())
        if attempt is None:
            return redirect(url_for("index"))
        if attempt["status"] == "active":
            return redirect(url_for("test_page"))
        questions = models.attempt_questions(attempt)
        maxima = {s: sum(1 for q in questions if q["section"] == s) for s in grading.SECTIONS}
        return render_template("result.html", attempt=attempt, maxima=maxima)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    # ---------------------------------------------------------- JSON API

    @app.get("/api/state")
    @require_active_attempt
    def api_state():
        attempt = g.attempt
        questions = models.attempt_questions(attempt)
        answers = models.get_answers(g.db, attempt["id"])
        return jsonify(
            name=attempt["full_name"],
            remaining=remaining_seconds(attempt),
            questions=[public_question(q, i + 1) for i, q in enumerate(questions)],
            answers={str(qid): a["answer"] for qid, a in answers.items() if a["answer"] not in (None, "")},
            flags=[qid for qid, a in answers.items() if a["flagged"]],
        )

    def _question_ids(attempt) -> set:
        return {q["id"] for q in models.attempt_questions(attempt)}

    @app.post("/api/answer")
    @require_active_attempt
    def api_answer():
        data = request.get_json(silent=True) or {}
        qid = data.get("question_id")
        answer = data.get("answer")
        if qid not in _question_ids(g.attempt) or not isinstance(answer, str):
            return jsonify(error="Noto'g'ri so'rov."), 400
        if len(answer) > 2000:
            return jsonify(error="Javob juda uzun."), 400
        models.save_answer(g.db, g.attempt["id"], qid, answer=answer)
        return jsonify(ok=True, remaining=remaining_seconds(g.attempt))

    @app.post("/api/flag")
    @require_active_attempt
    def api_flag():
        data = request.get_json(silent=True) or {}
        qid = data.get("question_id")
        if qid not in _question_ids(g.attempt):
            return jsonify(error="Noto'g'ri so'rov."), 400
        models.save_answer(g.db, g.attempt["id"], qid, flagged=bool(data.get("flagged")))
        return jsonify(ok=True)

    @app.post("/api/event")
    @require_active_attempt
    def api_event():
        data = request.get_json(silent=True) or {}
        if data.get("type") == "hidden":
            count = models.add_tab_switch(g.db, g.attempt["id"])
            return jsonify(ok=True, tab_switches=count)
        return jsonify(ok=True, remaining=remaining_seconds(g.attempt))

    @app.post("/api/finish")
    def api_finish():
        attempt = current_attempt()
        if attempt is None:
            return jsonify(error="Sessiya topilmadi."), 401
        if attempt["status"] == "active":
            reason = "timeout" if time.time() >= attempt["deadline"] else "submitted"
            models.finish_attempt(g.db, attempt, reason=reason)
        return jsonify(ok=True, redirect=url_for("result_page"))


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    print(f"Omon Sinov ishga tushdi: http://{host}:{port}  (admin: /admin)")
    try:
        from waitress import serve
        serve(app, host=host, port=port, threads=48)
    except ImportError:
        app.run(host=host, port=port, threaded=True, debug=False)
