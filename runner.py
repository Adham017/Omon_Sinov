"""O'quvchi yozgan kodni xavfsiz ishga tushirish.

Har bir ishga tushirish:
  * alohida subprocess (`python -I`), vaqtinchalik papkada;
  * 3 soniya timeout, bo'sh stdin;
  * Linuxda `resource` orqali CPU, xotira va fayl hajmi cheklovi;
  * stdout/stderr fayllarga yoziladi (RLIMIT_FSIZE bilan cheklangan),
    shuning uchun cheksiz `print` server xotirasini to'ldira olmaydi.

O'quvchi javobi (fill_code) ishga tushirishdan oldin `check_answer` orqali
tekshiriladi: taqiqlangan so'zlar va 40 belgidan uzun javob rad etiladi.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass

BLANK = "____"
TIMEOUT_SECONDS = 3
MAX_ANSWER_LEN = 40
MAX_CODE_LEN = 600     # write_code: o'quvchi yozadigan to'liq dastur
MAX_CODE_LINES = 30
MAX_OUTPUT_BYTES = 64 * 1024
MEMORY_LIMIT_BYTES = 256 * 1024 * 1024
CPU_LIMIT_SECONDS = 3

# Talabdagi taqiqlangan so'zlar. Qisqa so'zlar (os, sys) faqat alohida so'z
# sifatida qidiriladi, aks holda "pos", "cost" kabi oddiy nomlar ham bloklanadi.
FORBIDDEN_SUBSTRINGS = ("import", "open", "exec", "eval", "__", "subprocess")
FORBIDDEN_WORDS = (
    "os", "sys",
    # Qo'shimcha himoya: sandboxdan chiqishga yordam beradigan builtinlar.
    "getattr", "setattr", "delattr", "globals", "locals", "vars",
    "compile", "breakpoint", "input", "help", "memoryview",
)
_FORBIDDEN_WORD_RE = re.compile(r"\b(" + "|".join(FORBIDDEN_WORDS) + r")\b")

# Bir vaqtda ishlaydigan Python jarayonlari soni (30 o'quvchi bir vaqtda
# topshirganda server qotib qolmasligi uchun).
_run_slots = threading.BoundedSemaphore(max(2, min(8, os.cpu_count() or 2)))

# Bola jarayonda birinchi bo'lib ishlaydigan kod: cheklovlarni o'rnatadi,
# so'ng o'quvchi kodini toza nom maydonida bajaradi. preexec_fn ishlatilmaydi,
# chunki u ko'p oqimli serverda xavfli.
_BOOTSTRAP = r'''
import sys
try:
    import resource
    def _lim(kind, value):
        try:
            resource.setrlimit(kind, (value, value))
        except (ValueError, OSError):
            pass
    _lim(resource.RLIMIT_CPU, {cpu})
    _lim(resource.RLIMIT_AS, {mem})
    _lim(resource.RLIMIT_FSIZE, {fsize})
    _lim(resource.RLIMIT_CORE, 0)
except ImportError:
    pass
_path = sys.argv[1]
with open(_path, encoding="utf-8") as _f:
    _src = _f.read()
_code = compile(_src, "main.py", "exec")
exec(_code, {{"__name__": "__main__", "__builtins__": __builtins__}})
'''.format(cpu=CPU_LIMIT_SECONDS, mem=MEMORY_LIMIT_BYTES, fsize=MAX_OUTPUT_BYTES)


@dataclass
class RunResult:
    ok: bool                 # jarayon 0 kod bilan tugadimi
    stdout: str
    stderr: str = ""
    timed_out: bool = False
    rejected: str | None = None   # javob ishga tushirilmagan bo'lsa, sababi

    @property
    def display(self) -> str:
        """Admin sahifasida ko'rsatish uchun qisqa matn."""
        if self.rejected:
            return f"[ishga tushirilmadi: {self.rejected}]"
        if self.timed_out:
            return "[vaqt tugadi: 3 soniyadan oshdi]"
        text = self.stdout
        if not self.ok and self.stderr:
            last = self.stderr.strip().splitlines()[-1:] or [""]
            text = (text + ("\n" if text else "") + f"[xato] {last[0]}")
        return text


def check_answer(answer: str) -> str | None:
    """Javob ishga tushirishga yaroqli bo'lsa None, aks holda sababini qaytaradi."""
    if answer is None:
        return "javob bo'sh"
    if len(answer) > MAX_ANSWER_LEN:
        return f"javob {MAX_ANSWER_LEN} belgidan uzun"
    if "\n" in answer or "\r" in answer:
        return "javob bir qatordan iborat bo'lishi kerak"
    return _forbidden_reason(answer)


def _forbidden_reason(text: str) -> str | None:
    lowered = text.lower()
    for word in FORBIDDEN_SUBSTRINGS:
        if word in lowered:
            return f"taqiqlangan so'z: {word}"
    m = _FORBIDDEN_WORD_RE.search(lowered)
    if m:
        return f"taqiqlangan so'z: {m.group(1)}"
    return None


def check_code(code: str) -> str | None:
    """write_code: o'quvchi yozgan to'liq dasturni tekshiradi."""
    if code is None or not code.strip():
        return "kod bo'sh"
    if len(code) > MAX_CODE_LEN:
        return f"kod {MAX_CODE_LEN} belgidan uzun"
    if code.count("\n") + 1 > MAX_CODE_LINES:
        return f"kod {MAX_CODE_LINES} qatordan uzun"
    return _forbidden_reason(code)


def run_student_code(code: str, checker: str = "",
                     timeout: float = TIMEOUT_SECONDS) -> RunResult:
    """O'quvchi yozgan dasturni tekshirib, sandboxda ishga tushiradi.

    checker — admin yozgan yashirin kod (masalan, funksiyani turli qiymatlar
    bilan chaqiradigan print'lar). U o'quvchi kodidan keyin qo'shiladi;
    taqiqlangan so'zlar faqat o'quvchi kodida tekshiriladi."""
    reason = check_code(code)
    if reason:
        return RunResult(ok=False, stdout="", rejected=reason)
    program = code.replace("\r\n", "\n")
    if checker and checker.strip():
        program = program.rstrip() + "\n\n" + checker.replace("\r\n", "\n") + "\n"
    return run_code(program, timeout=timeout)


def fill_blank(code: str, answer: str) -> str:
    return code.replace(BLANK, answer, 1)


def _read_limited(path: str) -> str:
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_OUTPUT_BYTES)
    except OSError:
        return ""
    return data.decode("utf-8", errors="replace")


def run_code(code: str, timeout: float = TIMEOUT_SECONDS) -> RunResult:
    """Ishonchli (admin yozgan) kodni sandboxda ishga tushiradi."""
    with _run_slots, tempfile.TemporaryDirectory(prefix="omon_run_") as tmp:
        src = os.path.join(tmp, "main.py")
        out_path = os.path.join(tmp, "stdout.txt")
        err_path = os.path.join(tmp, "stderr.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write(code)
        env = {"PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
        if os.name == "nt":  # Windowsda Python SYSTEMROOT'siz ishga tushmaydi
            env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
        timed_out = False
        with open(out_path, "wb") as out, open(err_path, "wb") as err:
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", "-c", _BOOTSTRAP, src],
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    cwd=tmp,
                    env=env,
                    timeout=timeout,
                )
                returncode = proc.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                returncode = -1
        stdout = _read_limited(out_path)
        stderr = _read_limited(err_path)
    # CPU limiti (SIGXCPU/SIGKILL) ham vaqt tugashi deb hisoblanadi
    if returncode in (-9, -24) and not timed_out:
        timed_out = True
    return RunResult(ok=(returncode == 0 and not timed_out), stdout=stdout,
                     stderr=stderr, timed_out=timed_out)


def run_fill(code: str, answer: str, timeout: float = TIMEOUT_SECONDS) -> RunResult:
    """O'quvchi javobini bo'sh joyga qo'yib ishga tushiradi (avval tekshiradi)."""
    reason = check_answer(answer)
    if reason:
        return RunResult(ok=False, stdout="", rejected=reason)
    return run_code(fill_blank(code, answer), timeout=timeout)
