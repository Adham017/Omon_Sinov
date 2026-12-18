"""Test natijalarini Google Sheets jadvaliga yuborish.

Jadvalga Google Apps Script veb-ilovasi orqali yoziladi (google_sheets/Code.gs).
Muhit o'zgaruvchilari:
  GSHEET_WEBHOOK_URL  — Apps Script veb-ilovasining manzili (.../exec). Manzilning
                        o'zi taxmin qilib bo'lmaydigan kalit: uni maxfiy saqlang.
  GSHEET_SECRET       — ixtiyoriy qo'shimcha himoya: skript sozlamalaridagi SECRET
                        bilan bir xil satr. Skriptda SECRET o'rnatilsa, majburiy.
Manzil berilmasa, yuborish o'chiq: test odatdagidek ishlaydi.

Har bir urinish jadvalda bitta qator; qator ID bo'yicha yangilanadi, shuning
uchun qayta yuborish takroriy qator hosil qilmaydi.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request

from formatting import fmt_birth, fmt_duration, fmt_time, status

log = logging.getLogger(__name__)

TIMEOUT = 20  # soniya; Apps Script birinchi chaqiruvda 5–8 s kechikadi

HEADERS = ["ID", "Familiya", "Ism", "Otasining ismi", "Tug'ilgan sana", "Universitet",
           "Viloyat", "Tuman / shahar", "Telefon", "Email", "Boshlangan", "Yakunlangan",
           "Matematika", "Dasturlash", "Mantiqiy dasturlash", "Jami", "Maks.", "Holat",
           "Oyna almashtirish", "Sarflangan vaqt"]


def _config() -> tuple[str, str]:
    return (os.environ.get("GSHEET_WEBHOOK_URL", "").strip(),
            os.environ.get("GSHEET_SECRET", "").strip())


def enabled() -> bool:
    url, _ = _config()
    return url.startswith("https://")


def attempt_row(a) -> list:
    label, _ = status(a)
    return [a["id"], a["last_name"] or a["full_name"], a["first_name"], a["middle_name"],
            fmt_birth(a["birth_date"]), a["university"], a["region"], a["district"],
            a["phone"], a["email"], fmt_time(a["started_at"]), fmt_time(a["finished_at"]),
            a["score_math"], a["score_prog"], a["score_logic"], a["total"], a["total_max"],
            label, a["tab_switches"], fmt_duration(a)]


def _post(payload: dict) -> dict:
    url, secret = _config()
    if secret:
        payload = {"secret": secret, **payload}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    # Apps Script javobni 302 bilan boshqa manzilga yo'naltiradi; urllib uni kuzatadi.
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        text = resp.read().decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except ValueError:
        raise RuntimeError("Google Sheets javobi tushunarsiz: " + text[:120])
    if not data.get("ok"):
        raise RuntimeError("Google Sheets xatosi: " + str(data.get("error", data))[:200])
    return data


def send_rows(attempts) -> int:
    """Yakunlangan urinishlarni yuboradi. Yuborilgan qatorlar sonini qaytaradi.
    Xato bo'lsa istisno ko'taradi (admin tugmasi uni ko'rsatadi)."""
    rows = [attempt_row(a) for a in attempts if a["status"] == "finished" and a["total"] is not None]
    if not rows:
        return 0
    _post({"action": "upsert", "headers": HEADERS, "rows": rows})
    return len(rows)


def send_attempt(attempt) -> bool:
    """Test yakunlanganda chaqiriladi. Xato testni buzmaydi, faqat logga yoziladi."""
    if not enabled():
        return False
    try:
        return send_rows([attempt]) == 1
    except Exception as exc:  # tarmoq, Google yoki sozlama xatosi
        log.warning("Google Sheets'ga yuborilmadi (urinish %s): %s", attempt["id"], exc)
        return False


def delete_attempt(attempt_id: int) -> None:
    """Admin natijani o'chirganda jadvaldagi qatorni ham o'chiradi."""
    if not enabled():
        return
    try:
        _post({"action": "delete", "ids": [attempt_id]})
    except Exception as exc:
        log.warning("Google Sheets'dan o'chirilmadi (urinish %s): %s", attempt_id, exc)
