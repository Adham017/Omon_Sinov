"""Butun oqim: kirish → javoblar → yakunlash → natija (Flask test client)."""
import json
import os

import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import app as app_module
    application = app_module.create_app(db_path=str(tmp_path / "test.db"))
    application.config["TESTING"] = True
    return application.test_client()


def _form(phone=None, **extra):
    data = {"last_name": "Aliyev", "first_name": "Vali", "middle_name": "Salimovich",
            "birth_date": "2005-03-14", "university": "TATU, 2-kurs",
            "district": "Chilonzor tumani", "phone": phone}
    data.update(extra)
    return data


def _correct_answer(q_full):
    if q_full["type"] == "multiple_choice":
        return q_full["correct"]
    if q_full["type"] == "fill_code":
        return q_full["accepted_answers"][0]
    if q_full["type"] == "write_code":
        return q_full["solution"]
    return q_full["expected_output"]


def test_full_flow(client):
    import models
    r = client.post("/start", data=_form("+998 90 111 22 33"))
    assert r.status_code == 302
    state = client.get("/api/state").get_json()
    assert len(state["questions"]) == 30
    # kalit o'quvchiga yuborilmaydi
    raw = json.dumps(state)
    assert '"correct"' not in raw and "accepted_answers" not in raw and '"solution"' not in raw
    sections = [q["section"] for q in state["questions"]]
    assert sections == ["math"] * 10 + ["prog"] * 10 + ["logic"] * 10
    assert sum(q["type"] == "write_code" for q in state["questions"]) == 2
    # yashirin tekshiruvli savollarda kutilgan natija o'quvchiga yuborilmaydi
    assert all("expected_output" not in q and "checker" not in q
               for q in state["questions"] if q["type"] == "write_code")

    conn = models.connect()
    attempt = conn.execute("SELECT * FROM attempts").fetchone()
    assert attempt["full_name"] == "Aliyev Vali Salimovich"
    assert attempt["university"] == "TATU, 2-kurs" and attempt["district"] == "Chilonzor tumani"
    assert attempt["birth_date"] == "2005-03-14" and attempt["phone"] == "+998901112233"
    full = {q["id"]: q for q in models.attempt_questions(attempt)}
    conn.close()

    # 20 ta to'g'ri, 5 ta noto'g'ri, 5 ta javobsiz
    for i, q in enumerate(state["questions"]):
        if i % 6 == 5:
            continue
        ans = _correct_answer(full[q["id"]]) if i % 6 != 4 else "notogri"
        r = client.post("/api/answer", json={"question_id": q["id"], "answer": ans})
        assert r.status_code == 200
    r = client.post("/api/finish")
    assert r.get_json()["ok"]
    page = client.get("/result").get_data(as_text=True)
    assert "20</b> / 30" in page and "To'g'ri javoblar" in page
    assert all(w not in page.replace("&#39;", "'") for w in ("O'tdi", "O'tmadi", "O'tish bali"))

    # yakunlangandan keyin javob qabul qilinmaydi
    r = client.post("/api/answer", json={"question_id": state["questions"][0]["id"], "answer": "A"})
    assert r.status_code == 409


def test_same_phone_resumes_active_attempt(client):
    client.post("/start", data=_form("901112233"))
    first = client.get("/api/state").get_json()
    client.post("/logout")
    client.post("/start", data=_form("901112233"))
    second = client.get("/api/state").get_json()
    assert [q["id"] for q in first["questions"]] == [q["id"] for q in second["questions"]]


def test_admin_requires_login(client):
    assert client.get("/admin/").status_code == 302
    r = client.post("/admin/login", data={"password": os.environ.get("ADMIN_PASSWORD", "omon2026")})
    assert r.status_code == 302
    assert client.get("/admin/").status_code == 200
    assert client.get("/admin/export.xlsx").status_code == 200


@pytest.mark.parametrize("field,value,message", [
    ("middle_name", "", "Otasining ismi"),
    ("birth_date", "", "Tug'ilgan sana"),
    ("birth_date", "2024-01-01", "Tug'ilgan sana"),
    ("university", "", "universitet"),
    ("district", "", "Tuman"),
    ("phone", "90 123", "Telefon"),
])
def test_start_requires_full_profile(client, field, value, message):
    r = client.post("/start", data=_form(**{"phone": "+998 90 555 44 33", field: value}))
    assert r.status_code == 400
    assert message in r.get_data(as_text=True).replace("&#39;", "'")


def test_phone_prefix_added(client):
    import models
    r = client.post("/start", data=_form("90 777 66 55"))
    assert r.status_code == 302
    conn = models.connect()
    assert conn.execute("SELECT phone FROM attempts").fetchone()["phone"] == "+998907776655"
    conn.close()


@pytest.mark.parametrize("phone, ok", [
    ("90 123 45 67", True), ("+998 91 555 44 33", True), ("33 765 43 21", True),
    ("88 204 11 09", True), ("998 99 301 22 18", True),
    ("12 345 67 89", False),   # bunday operator kodi yo'q
    ("71 234 56 78", False),   # shahar raqami, mobil emas
    ("90 000 00 00", False),   # bir xil raqamlar
    ("90 123 45 6", False),    # 8 ta raqam
    ("90 1234567", True),
    ("90 123 45 678", False),  # 10 ta raqam
])
def test_phone_validation(client, phone, ok):
    r = client.post("/start", data=_form(phone))
    assert (r.status_code == 302) == ok, r.get_data(as_text=True)[:300]
