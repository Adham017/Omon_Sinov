"""Ma'lumotlar bazasi: savollar, sozlamalar, urinishlar va javoblar.

Odatda SQLite fayli ishlatiladi. DATABASE_URL (yoki POSTGRES_URL) berilsa,
o'sha PostgreSQL bazasi ishlatiladi (masalan, Vercel + Neon). Qolgan kod
ikkalasi uchun bir xil: Postgres ulanishi sqlite3 interfeysiga moslashtirilgan."""
from __future__ import annotations

import json
import os
import random
import secrets
import sqlite3
import time

import grading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("OMON_DB", os.path.join(BASE_DIR, "omon_sinov.db"))
DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""
SEED_PATH = os.path.join(BASE_DIR, "seed.json")

DEFAULT_SETTINGS = {
    "duration_minutes": 60,
    "pass_score": 18,
    "count_math": 10,
    "count_prog": 10,
    "count_logic": 10,
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    section          TEXT NOT NULL CHECK (section IN ('math','prog','logic')),
    type             TEXT NOT NULL CHECK (type IN ('multiple_choice','fill_code','output','write_code')),
    text             TEXT NOT NULL,
    code             TEXT NOT NULL DEFAULT '',
    options          TEXT NOT NULL DEFAULT '[]',
    correct          TEXT NOT NULL DEFAULT '',
    expected_output  TEXT NOT NULL DEFAULT '',
    accepted_answers TEXT NOT NULL DEFAULT '[]',
    solution         TEXT NOT NULL DEFAULT '',
    checker          TEXT NOT NULL DEFAULT '',
    explanation      TEXT NOT NULL DEFAULT '',
    position         INTEGER NOT NULL DEFAULT 0,
    created_at       REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_questions_section ON questions(section, position);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    token          TEXT NOT NULL UNIQUE,
    full_name      TEXT NOT NULL,
    phone          TEXT NOT NULL,
    last_name      TEXT NOT NULL DEFAULT '',
    first_name     TEXT NOT NULL DEFAULT '',
    middle_name    TEXT NOT NULL DEFAULT '',
    birth_date     TEXT NOT NULL DEFAULT '',
    university     TEXT NOT NULL DEFAULT '',
    region         TEXT NOT NULL DEFAULT '',
    district       TEXT NOT NULL DEFAULT '',
    email          TEXT NOT NULL DEFAULT '',
    started_at     REAL NOT NULL,
    deadline       REAL NOT NULL,
    finished_at    REAL,
    status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','finished')),
    finish_reason  TEXT,
    tab_switches   INTEGER NOT NULL DEFAULT 0,
    questions_json TEXT NOT NULL,
    pass_score     INTEGER NOT NULL,
    score_math     INTEGER,
    score_prog     INTEGER,
    score_logic    INTEGER,
    total          INTEGER,
    total_max      INTEGER,
    passed         INTEGER
);
CREATE INDEX IF NOT EXISTS idx_attempts_phone ON attempts(phone);

CREATE TABLE IF NOT EXISTS answers (
    attempt_id  INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL,
    answer      TEXT,
    flagged     INTEGER NOT NULL DEFAULT 0,
    is_correct  INTEGER,
    run_output  TEXT,
    updated_at  REAL NOT NULL,
    PRIMARY KEY (attempt_id, question_id)
);
"""


def use_postgres() -> bool:
    return bool(DATABASE_URL)


def _pg_schema() -> str:
    return (SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
                  .replace(" REAL", " DOUBLE PRECISION"))


class _Row(dict):
    """sqlite3.Row kabi: row["ustun"], row[0] va dict(row) ishlaydi."""
    __slots__ = ("_values",)

    def __init__(self, columns, values):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return dict.__getitem__(self, key)


class _PGCursor:
    def __init__(self, cur, returning: bool):
        self._cur = cur
        self.rowcount = cur.rowcount
        self.lastrowid = None
        self._cols = [d.name for d in cur.description] if cur.description else None
        if returning and self._cols:
            row = cur.fetchone()
            self.lastrowid = row[0] if row else None
            self._cols = None

    def fetchone(self):
        if not self._cols:
            return None
        row = self._cur.fetchone()
        return _Row(self._cols, row) if row is not None else None

    def fetchall(self):
        if not self._cols:
            return []
        return [_Row(self._cols, r) for r in self._cur.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


_RETURNING_TABLES = ("INSERT INTO questions", "INSERT INTO attempts")


def _pg_sql(sql: str) -> tuple[str, bool]:
    """SQLite so'rovini PostgreSQL ko'rinishiga o'giradi."""
    q = sql.strip().replace("?", "%s")
    if q.startswith("INSERT OR IGNORE INTO"):
        q = "INSERT INTO" + q[len("INSERT OR IGNORE INTO"):] + " ON CONFLICT DO NOTHING"
    elif q.startswith("INSERT OR REPLACE INTO settings"):
        q = ("INSERT INTO settings" + q[len("INSERT OR REPLACE INTO settings"):]
             + " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value")
    returning = q.startswith(_RETURNING_TABLES)
    if returning:
        q += " RETURNING id"
    return q, returning


class PGConnection:
    """psycopg ulanishi, sqlite3.Connection o'rniga ishlatiladi."""
    is_postgres = True

    def __init__(self, url: str):
        import psycopg
        # prepare_threshold=None: Neon/PgBouncer pooler bilan mos ishlash uchun
        self._conn = psycopg.connect(url, prepare_threshold=None, connect_timeout=15)

    def execute(self, sql: str, args=()):
        q, returning = _pg_sql(sql)
        cur = self._conn.cursor()
        cur.execute(q, tuple(args) if args else None)
        return _PGCursor(cur, returning)

    def executescript(self, script: str) -> None:
        self._conn.execute(script)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def connect(path: str | None = None):
    if use_postgres():
        return PGConnection(DATABASE_URL)
    conn = sqlite3.connect(path or DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def _is_pg(conn) -> bool:
    return getattr(conn, "is_postgres", False)


PROFILE_FIELDS = ("last_name", "first_name", "middle_name", "birth_date",
                  "university", "region", "district", "email")

REGIONS = (
    "Toshkent shahri", "Toshkent viloyati", "Andijon viloyati", "Buxoro viloyati",
    "Farg'ona viloyati", "Jizzax viloyati", "Xorazm viloyati", "Namangan viloyati",
    "Navoiy viloyati", "Qashqadaryo viloyati", "Samarqand viloyati", "Sirdaryo viloyati",
    "Surxondaryo viloyati", "Qoraqalpog'iston Respublikasi", "Boshqa (xorij)",
)


QUESTION_COLUMNS = ("id", "section", "type", "text", "code", "options", "correct",
                    "expected_output", "accepted_answers", "explanation", "position", "created_at")


def _migrate(conn) -> None:
    """Eski bazani yangi tuzilmaga keltiradi (ma'lumotlar saqlanadi)."""
    if _is_pg(conn):
        return  # Postgres bazasi doim yangi tuzilma bilan yaratiladi
    have = {r["name"] for r in conn.execute("PRAGMA table_info(attempts)")}
    for col in PROFILE_FIELDS:
        if col not in have:
            conn.execute(f"ALTER TABLE attempts ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
    # questions: 'write_code' turi va 'solution' ustuni. SQLite CHECK cheklovini
    # o'zgartira olmaydi, shuning uchun jadval qayta quriladi.
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'questions'").fetchone()[0]
    if "write_code" not in sql:
        cols = ", ".join(QUESTION_COLUMNS)
        conn.execute("ALTER TABLE questions RENAME TO questions_old")
        conn.executescript(SCHEMA)
        conn.execute(f"INSERT INTO questions ({cols}) SELECT {cols} FROM questions_old")
        conn.execute("DROP TABLE questions_old")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_questions_section ON questions(section, position)")
        conn.commit()
    have_q = {r["name"] for r in conn.execute("PRAGMA table_info(questions)")}
    for col in ("solution", "checker"):
        if col not in have_q:
            conn.execute(f"ALTER TABLE questions ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
    conn.commit()


# Dasturlash bo'limidan olib tashlangan (eng oson) test savollari.
REMOVED_PROG_MC = ("1 bayt necha bitga teng?",
                   "Dasturdagi xatolarni topish va tuzatish jarayoni qanday ataladi?")


def _sync_prog_section(conn) -> None:
    """Mavjud bazani bir marta yangilaydi: eski oson 'Kod yozish' savollari
    seed.json dagi funksiya yozish savollari bilan almashtiriladi, 2 ta oson
    test savoli olib tashlanadi, Dasturlash yana 10 ta savol bo'ladi."""
    done = conn.execute("SELECT 1 FROM settings WHERE key = 'migration_prog_v2'").fetchone()
    if done:
        return
    if conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] and os.path.exists(SEED_PATH):
        conn.execute("DELETE FROM questions WHERE type = 'write_code' AND checker = ''")
        if not conn.execute("SELECT COUNT(*) FROM questions WHERE type = 'write_code'").fetchone()[0]:
            with open(SEED_PATH, encoding="utf-8") as f:
                items = [q for q in json.load(f) if q.get("type") == "write_code"]
            import_questions(conn, items, replace=False)
        marks = ",".join("?" * len(REMOVED_PROG_MC))
        conn.execute(f"DELETE FROM questions WHERE section = 'prog' AND type = 'multiple_choice'"
                     f" AND text IN ({marks})", REMOVED_PROG_MC)
        s = get_settings(conn)
        if s["count_prog"] == 12:
            conn.execute("UPDATE settings SET value = '10' WHERE key = 'count_prog'")
        if s["pass_score"] == 19:
            conn.execute("UPDATE settings SET value = '18' WHERE key = 'pass_score'")
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('migration_prog_v2', '1')")
    conn.commit()


def init_db(conn) -> None:
    if _is_pg(conn):
        _init_postgres(conn)
        return
    conn.execute("PRAGMA journal_mode = WAL")  # bir vaqtda ko'p o'quvchi uchun
    conn.executescript(SCHEMA)
    _migrate(conn)
    _init_data(conn)


def _init_postgres(conn) -> None:
    """Postgres: jadvallarni yaratadi va bo'sh bazaga savollarni bir marta yuklaydi.
    Bir nechta server nusxasi bir vaqtda ishga tushsa ham savollar ikki marta
    yozilmaydi: yuklash huquqini 'seeded' belgisini birinchi qo'ygan nusxa oladi."""
    for attempt in range(3):
        try:
            conn.executescript(_pg_schema())
            conn.commit()
            break
        except Exception:
            conn.rollback()
            if attempt == 2:
                raise
            time.sleep(0.5)
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (key, str(value)))
    # Yangi Postgres bazasi seed.json ning joriy ko'rinishidan yuklanadi,
    # shuning uchun eski SQLite migratsiyasi kerak emas.
    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('migration_prog_v2', '1')")
    claimed = conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('seeded', '1')").rowcount
    conn.commit()
    if claimed and os.path.exists(SEED_PATH) \
            and conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0:
        with open(SEED_PATH, encoding="utf-8") as f:
            import_questions(conn, json.load(f), replace=False)


def _init_data(conn) -> None:
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                     (key, str(value)))
    conn.commit()
    if conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0 \
            and os.path.exists(SEED_PATH):
        with open(SEED_PATH, encoding="utf-8") as f:
            import_questions(conn, json.load(f), replace=False)
    _sync_prog_section(conn)


def get_secret(conn, key: str) -> str:
    """Bazada saqlanadigan tasodifiy maxfiy qiymat (bir marta yaratiladi)."""
    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                 (key, secrets.token_hex(32)))
    conn.commit()
    return conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()[0]


# ---------------------------------------------------------------- settings

def get_settings(conn) -> dict:
    data = dict(DEFAULT_SETTINGS)
    for row in conn.execute("SELECT key, value FROM settings"):
        if row["key"] in data:
            data[row["key"]] = int(row["value"])
    return data


def save_settings(conn, values: dict) -> None:
    for key in DEFAULT_SETTINGS:
        if key in values:
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)",
                         (key, str(int(values[key]))))
    conn.commit()


# ---------------------------------------------------------------- questions

def _row_to_question(row) -> dict:
    return {
        "id": row["id"],
        "section": row["section"],
        "type": row["type"],
        "text": row["text"],
        "code": row["code"],
        "options": json.loads(row["options"]),
        "correct": row["correct"],
        "expected_output": row["expected_output"],
        "accepted_answers": json.loads(row["accepted_answers"]),
        "solution": row["solution"],
        "checker": row["checker"],
        "explanation": row["explanation"],
        "position": row["position"],
    }


def list_questions(conn, section: str | None = None) -> list[dict]:
    sql = "SELECT * FROM questions"
    args = ()
    if section:
        sql += " WHERE section = ?"
        args = (section,)
    sql += " ORDER BY CASE section WHEN 'math' THEN 0 WHEN 'prog' THEN 1 ELSE 2 END, position, id"
    return [_row_to_question(r) for r in conn.execute(sql, args)]


def get_question(conn, qid: int) -> dict | None:
    row = conn.execute("SELECT * FROM questions WHERE id = ?", (qid,)).fetchone()
    return _row_to_question(row) if row else None


def clean_question(data: dict) -> dict:
    """Kiruvchi savolni bazaga mos ko'rinishga keltiradi."""
    qtype = data.get("type", "multiple_choice")
    q = {
        "section": data.get("section", ""),
        "type": qtype,
        "text": (data.get("text") or "").strip(),
        "code": (data.get("code") or "").replace("\r\n", "\n").rstrip(),
        "options": [str(o).strip() for o in (data.get("options") or [])],
        "correct": str(data.get("correct") or "").strip().upper(),
        "expected_output": grading.normalize_output(data.get("expected_output")),
        "accepted_answers": [str(a).strip() for a in (data.get("accepted_answers") or [])
                             if str(a).strip()],
        "solution": (data.get("solution") or "").replace("\r\n", "\n").rstrip(),
        "checker": (data.get("checker") or "").replace("\r\n", "\n").rstrip(),
        "explanation": (data.get("explanation") or "").strip(),
    }
    if qtype != "write_code":
        q["solution"] = q["checker"] = ""
    if qtype != "multiple_choice":
        q["options"], q["correct"] = [], ""
    if qtype != "fill_code":
        q["accepted_answers"] = []
    if qtype == "multiple_choice":
        q["expected_output"] = ""
    return q


def save_question(conn, data: dict, qid: int | None = None) -> int:
    q = clean_question(data)
    values = (q["section"], q["type"], q["text"], q["code"], json.dumps(q["options"], ensure_ascii=False),
              q["correct"], q["expected_output"],
              json.dumps(q["accepted_answers"], ensure_ascii=False), q["solution"], q["checker"], q["explanation"])
    if qid is None:
        pos = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM questions WHERE section = ?",
                           (q["section"],)).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO questions(section, type, text, code, options, correct, expected_output,"
            " accepted_answers, solution, checker, explanation, position, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            values + (pos, time.time()))
        qid = cur.lastrowid
    else:
        conn.execute(
            "UPDATE questions SET section=?, type=?, text=?, code=?, options=?, correct=?,"
            " expected_output=?, accepted_answers=?, solution=?, checker=?, explanation=? WHERE id=?",
            values + (qid,))
    conn.commit()
    return qid


def delete_question(conn, qid: int) -> None:
    conn.execute("DELETE FROM questions WHERE id = ?", (qid,))
    conn.commit()


def export_questions(conn) -> list[dict]:
    out = []
    for q in list_questions(conn):
        item = {k: q[k] for k in ("section", "type", "text", "code", "options", "correct",
                                  "expected_output", "accepted_answers", "solution", "checker",
                                  "explanation")}
        if q["type"] != "multiple_choice":
            item.pop("options"); item.pop("correct")
        if q["type"] != "fill_code":
            item.pop("accepted_answers")
        if q["type"] != "write_code":
            item.pop("solution"); item.pop("checker")
        elif not item.get("checker"):
            item.pop("checker")
        if q["type"] == "multiple_choice":
            item.pop("expected_output")
        if not item.get("code"):
            item.pop("code", None)
        out.append(item)
    return out


def import_questions(conn, items, replace: bool = False) -> int:
    """JSON ro'yxatdan savollarni yuklaydi. Xato bo'lsa ValueError, hech narsa yozilmaydi."""
    if isinstance(items, dict):
        items = items.get("questions", [])
    if not isinstance(items, list):
        raise ValueError("JSON savollar ro'yxati bo'lishi kerak.")
    cleaned = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"{i}-element obyekt emas.")
        errors = grading.validate_question(clean_question(item))
        if errors:
            raise ValueError(f"{i}-savol: " + " ".join(errors))
        cleaned.append(item)
    if replace:
        conn.execute("DELETE FROM questions")
    for item in cleaned:
        save_question(conn, item)
    conn.commit()
    return len(cleaned)


# ---------------------------------------------------------------- attempts

def normalize_phone(phone: str) -> str:
    phone = (phone or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    return ("+" if phone.startswith("+") else "") + digits


def find_attempt_by_phone(conn, phone: str):
    return conn.execute("SELECT * FROM attempts WHERE phone = ? ORDER BY id DESC LIMIT 1",
                        (phone,)).fetchone()


def get_attempt(conn, token: str | None = None, attempt_id: int | None = None):
    if token:
        return conn.execute("SELECT * FROM attempts WHERE token = ?", (token,)).fetchone()
    return conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()


def build_question_set(conn, settings: dict, rng: random.Random | None = None) -> list[dict]:
    """Har bo'limdan kerakli sondagi savollarni tasodifiy tartibda oladi.
    Test variantlari ham har o'quvchi uchun aralashtiriladi (opt_order)."""
    rng = rng or random.SystemRandom()
    chosen = []
    for section in grading.SECTIONS:
        pool = list_questions(conn, section)
        n = min(settings.get(f"count_{section}", 10), len(pool))
        picked = rng.sample(pool, n)
        for q in picked:
            q = dict(q)
            if q["type"] == "multiple_choice":
                order = list(grading.LETTERS[:len(q["options"])])
                rng.shuffle(order)
                q["opt_order"] = order
            chosen.append(q)
    return chosen


def create_attempt(conn, full_name: str, phone: str, profile: dict | None = None) -> dict:
    settings = get_settings(conn)
    questions = build_question_set(conn, settings)
    now = time.time()
    token = secrets.token_urlsafe(24)
    profile = profile or {}
    cols = ", ".join(PROFILE_FIELDS)
    marks = ",".join("?" * len(PROFILE_FIELDS))
    conn.execute(
        f"INSERT INTO attempts(token, full_name, phone, started_at, deadline, questions_json, pass_score, {cols})"
        f" VALUES (?,?,?,?,?,?,?,{marks})",
        (token, full_name, phone, now, now + settings["duration_minutes"] * 60,
         json.dumps(questions, ensure_ascii=False), settings["pass_score"])
        + tuple(profile.get(f, "") for f in PROFILE_FIELDS))
    conn.commit()
    return get_attempt(conn, token=token)


def attempt_questions(attempt) -> list[dict]:
    return json.loads(attempt["questions_json"])


def get_answers(conn, attempt_id: int) -> dict:
    return {r["question_id"]: dict(r) for r in
            conn.execute("SELECT * FROM answers WHERE attempt_id = ?", (attempt_id,))}


def save_answer(conn, attempt_id: int, question_id: int, answer=None, flagged=None) -> None:
    now = time.time()
    conn.execute("INSERT OR IGNORE INTO answers(attempt_id, question_id, updated_at) VALUES (?,?,?)",
                 (attempt_id, question_id, now))
    if answer is not None:
        conn.execute("UPDATE answers SET answer = ?, updated_at = ? WHERE attempt_id = ? AND question_id = ?",
                     (answer, now, attempt_id, question_id))
    if flagged is not None:
        conn.execute("UPDATE answers SET flagged = ?, updated_at = ? WHERE attempt_id = ? AND question_id = ?",
                     (1 if flagged else 0, now, attempt_id, question_id))
    conn.commit()


def add_tab_switch(conn, attempt_id: int) -> int:
    conn.execute("UPDATE attempts SET tab_switches = tab_switches + 1 WHERE id = ? AND status = 'active'",
                 (attempt_id,))
    conn.commit()
    return conn.execute("SELECT tab_switches FROM attempts WHERE id = ?", (attempt_id,)).fetchone()[0]


# Test yakunlanganda chaqiriladigan funksiya (masalan, Google Sheets'ga yuborish).
# Ilova uni create_app() da o'rnatadi; testlarda None.
on_finish = None


def finish_attempt(conn, attempt, reason: str = "submitted"):
    """Testni yakunlaydi va baholaydi. Faqat bir marta bajariladi."""
    claimed = conn.execute(
        "UPDATE attempts SET status = 'finished', finished_at = ?, finish_reason = ?"
        " WHERE id = ? AND status = 'active'", (time.time(), reason, attempt["id"]))
    conn.commit()
    if claimed.rowcount == 0:
        return get_attempt(conn, attempt_id=attempt["id"])
    questions = attempt_questions(attempt)
    answers = get_answers(conn, attempt["id"])
    results = {}
    for q in questions:
        given = (answers.get(q["id"]) or {}).get("answer")
        graded = grading.grade_answer(q, given)
        results[q["id"]] = graded["is_correct"]
        if q["id"] in answers:
            conn.execute("UPDATE answers SET is_correct = ?, run_output = ? WHERE attempt_id = ? AND question_id = ?",
                         (1 if graded["is_correct"] else 0, graded["run_output"], attempt["id"], q["id"]))
    summary = grading.section_scores(questions, results)
    s = summary["scores"]
    conn.execute(
        "UPDATE attempts SET score_math=?, score_prog=?, score_logic=?, total=?, total_max=?, passed=?"
        " WHERE id = ?",
        (s["math"], s["prog"], s["logic"], summary["total"], summary["total_max"],
         1 if summary["total"] >= attempt["pass_score"] else 0, attempt["id"]))
    conn.commit()
    finished = get_attempt(conn, attempt_id=attempt["id"])
    if on_finish is not None:
        on_finish(finished)
    return finished


def finish_expired(conn, grace_seconds: float = 5) -> int:
    """Brauzeri yopilib qolgan, vaqti tugagan urinishlarni yakunlaydi."""
    rows = conn.execute("SELECT * FROM attempts WHERE status = 'active' AND deadline + ? < ?",
                        (grace_seconds, time.time())).fetchall()
    for row in rows:
        finish_attempt(conn, row, reason="timeout")
    return len(rows)


def list_attempts(conn) -> list:
    return conn.execute("SELECT * FROM attempts ORDER BY started_at DESC").fetchall()


def delete_attempt(conn, attempt_id: int) -> None:
    conn.execute("DELETE FROM answers WHERE attempt_id = ?", (attempt_id,))
    conn.execute("DELETE FROM attempts WHERE id = ?", (attempt_id,))
    conn.commit()
