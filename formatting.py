"""Natijalarni ko'rsatish uchun umumiy formatlash (admin paneli, Excel, Google Sheets)."""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

try:
    from zoneinfo import ZoneInfo
    # Vercel serveri UTC'da ishlaydi; vaqtlar doim Toshkent vaqtida ko'rsatiladi.
    TZ = ZoneInfo(os.environ.get("OMON_TZ", "Asia/Tashkent"))
except Exception:  # tzdata topilmasa: Toshkent UTC+5, yozgi vaqt yo'q
    from datetime import timedelta
    TZ = timezone(timedelta(hours=5))

FINISH_REASONS = {"submitted": "O'quvchi yakunladi", "timeout": "Vaqt tugadi"}


def now() -> datetime:
    return datetime.now(TZ)


def fmt_time(ts) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y %H:%M") if ts else ""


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


def status(attempt) -> tuple[str, str]:
    if attempt["status"] == "active":
        return "Jarayonda", "active"
    if attempt["total"] is None:
        return "Hisoblanmoqda", "active"
    return ("O'tdi", "pass") if attempt["passed"] else ("O'tmadi", "fail")
