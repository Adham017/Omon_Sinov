"""Google Sheets'ga yuborish: tarmoqqa chiqmasdan, sheets._post almashtirilib sinanadi."""
import pytest

import sheets


def _form(phone):
    return {"last_name": "Karimov", "first_name": "Anvar", "middle_name": "Olimovich",
            "birth_date": "2004-07-09", "university": "Al-Xorazmiy, 2-kurs",
            "region": "Xorazm viloyati", "district": "Urganch shahri",
            "phone": phone, "email": "anvar@example.com"}


@pytest.fixture()
def sent(monkeypatch):
    calls = []

    def fake_post(payload):
        calls.append(payload)
        return {"ok": True}

    monkeypatch.setattr(sheets, "_post", fake_post)
    return calls


@pytest.fixture()
def configured(monkeypatch):
    monkeypatch.setenv("GSHEET_WEBHOOK_URL", "https://script.google.com/macros/s/TEST/exec")
    monkeypatch.setenv("GSHEET_SECRET", "test-secret")


@pytest.fixture()
def app(tmp_path):
    import app as app_module
    application = app_module.create_app(db_path=str(tmp_path / "test.db"))
    application.config["TESTING"] = True
    return application


def _admin(app):
    c = app.test_client()
    c.post("/admin/login", data={"password": app.config["ADMIN_PASSWORD"]})
    return c


def test_disabled_without_config(app, sent, monkeypatch):
    monkeypatch.delenv("GSHEET_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("GSHEET_SECRET", raising=False)
    c = app.test_client()
    c.post("/start", data=_form("+998 90 555 00 01"))
    assert c.post("/api/finish").get_json()["ok"]
    assert sent == []
    assert "Google Sheets" not in _admin(app).get("/admin/").get_data(as_text=True)


def test_finish_sends_one_row(app, sent, configured):
    c = app.test_client()
    c.post("/start", data=_form("+998 90 555 00 02"))
    assert c.post("/api/finish").get_json()["ok"]
    assert len(sent) == 1
    payload = sent[0]
    assert payload["action"] == "upsert" and payload["headers"] == sheets.HEADERS
    row = dict(zip(sheets.HEADERS, payload["rows"][0]))
    assert row["Familiya"] == "Karimov" and row["Ism"] == "Anvar"
    assert row["Otasining ismi"] == "Olimovich" and row["Tug'ilgan sana"] == "09.07.2004"
    assert row["Universitet"] == "Al-Xorazmiy, 2-kurs" and row["Viloyat"] == "Xorazm viloyati"
    assert row["Telefon"] == "+998905550002" and row["Email"] == "anvar@example.com"
    assert row["Jami"] == 0 and row["Maks."] == 30 and row["Holat"] == "O'tmadi"
    assert row["Yakunlangan"]
    # qayta yakunlash so'rovi ikkinchi qator yubormaydi
    c.post("/api/finish")
    assert len(sent) == 1


def test_sheets_error_does_not_break_finish(app, configured, monkeypatch):
    def broken(payload):
        raise OSError("tarmoq yo'q")

    monkeypatch.setattr(sheets, "_post", broken)
    c = app.test_client()
    c.post("/start", data=_form("+998 90 555 00 03"))
    assert c.post("/api/finish").get_json()["ok"]
    assert "0</b> / 30" in c.get("/result").get_data(as_text=True)


def test_admin_sync_and_delete(app, sent, configured):
    for phone in ("+998 90 555 00 04", "+998 90 555 00 05"):
        c = app.test_client()
        c.post("/start", data=_form(phone))
        c.post("/api/finish")
    active = app.test_client()
    active.post("/start", data=_form("+998 90 555 00 06"))  # hali yakunlanmagan
    sent.clear()

    admin = _admin(app)
    page = admin.post("/admin/sheets/sync", follow_redirects=True).get_data(as_text=True)
    assert "2 ta natija yuborildi" in page
    assert len(sent) == 1 and len(sent[0]["rows"]) == 2

    import models
    conn = models.connect()
    first_id = conn.execute("SELECT MIN(id) FROM attempts").fetchone()[0]
    conn.close()
    admin.post(f"/admin/attempt/{first_id}/delete")
    assert sent[-1] == {"action": "delete", "ids": [first_id]}


def test_sync_requires_login(app, sent, configured):
    r = app.test_client().post("/admin/sheets/sync")
    assert r.status_code == 302 and "/admin/login" in r.headers["Location"]
    assert sent == []


def test_post_reports_script_error(configured, monkeypatch):
    class Resp:
        def __init__(self, text):
            self.text = text

        def read(self):
            return self.text.encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    seen = {}

    def fake_urlopen(req, timeout):
        seen["body"] = req.data.decode()
        return Resp('{"ok": false, "error": "Ruxsat yo\'q"}')

    monkeypatch.setattr(sheets.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(RuntimeError, match="Ruxsat"):
        sheets._post({"action": "upsert", "rows": []})
    assert '"secret": "test-secret"' in seen["body"]


def test_secret_is_optional(monkeypatch):
    monkeypatch.setenv("GSHEET_WEBHOOK_URL", "https://script.google.com/macros/s/TEST/exec")
    monkeypatch.setenv("GSHEET_SECRET", "")
    assert sheets.enabled()
    monkeypatch.setenv("GSHEET_WEBHOOK_URL", "http://example.com/exec")
    assert not sheets.enabled()  # faqat https
