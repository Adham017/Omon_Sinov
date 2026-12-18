# Omon Sinov

Omon School xususiy maktabining treningga qabul testini onlayn (maktab lokal tarmog'ida) o'tkazadigan dastur.

- 3 bo'lim, 30 savol: Matematika (10), Dasturlash — Python (10), Mantiqiy dasturlash (10)
- Vaqt 60 daqiqa, har to'g'ri javob 1 ball, o'tish bali 18 (60%) — admin panelda o'zgartiriladi
- Internet kerak emas: barcha CSS/JS (jumladan highlight.js) `static/` papkasida

## O'rnatish

Python 3.10 yoki undan yangi versiya kerak.

```bash
cd "Omon Sinov"
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

> Internetsiz kompyuterga o'rnatish: internet bor kompyuterda `pip download -r requirements.txt -d paketlar`
> qiling, `paketlar` papkasini ko'chiring va `pip install --no-index --find-links paketlar -r requirements.txt` bilan o'rnating.

## Ishga tushirish

```bash
python app.py
```

Server `0.0.0.0:5000` da ishga tushadi (30+ o'quvchi uchun `waitress` serveri ishlatiladi).

- O'quvchilar: brauzerda `http://<server-IP>:5000` ni ochadi (IP manzilni `ip a` yoki Windowsda `ipconfig` bilan bilib oling).
- Admin: `http://<server-IP>:5000/admin`

Linux serverda firewall yoqilgan bo'lsa, 5000-portni oching (masalan, `sudo ufw allow 5000/tcp`).

## Admin paroli

Birinchi ishga tushishda loyiha papkasida `.env` fayli avtomatik yaratiladi:

```
ADMIN_PASSWORD=omon2026
SECRET_KEY=...tasodifiy...
HOST=0.0.0.0
PORT=5000
```

**Standart parol `omon2026` — testdan oldin albatta o'zgartiring**, so'ng serverni qayta ishga tushiring.
`.env.example` — namuna fayl.

## Admin panel imkoniyatlari

- **Natijalar**: F.I.Sh., telefon, email, universitet, hudud, sana, bo'limlar bo'yicha ball, jami, holat, oyna almashtirishlar soni.
  Ustun sarlavhasini bosib saralash, ism/telefon bo'yicha qidirish, holat bo'yicha filtr, Excelga (.xlsx) eksport.
- **Batafsil natija** (o'quvchi ismini bosing): har savolda o'quvchi javobi, to'g'ri javob, izoh;
  tushib qolgan kod savollarida kod ishga tushirilgan bo'lsa, chiqqan natija.
  Shu yerda natijani o'chirish (o'quvchi qayta topshira oladi) yoki jarayondagi testni majburan yakunlash mumkin.
- **Savollar**: qo'shish, tahrirlash, o'chirish; JSON import/eksport.
- **Sozlamalar**: test vaqti, o'tish bali, har bo'limdan nechta savol olinishi.

## Savol qo'shish

### Admin panel orqali

`/admin` → **Savollar** → kerakli bo'limda `+ ...` tugmasi.

| Tur | Qayerda | To'ldiriladigan maydonlar |
|---|---|---|
| Test (A/B/C/D) | barcha bo'limlar | matn, (ixtiyoriy kod), 4 variant, to'g'ri javob, izoh |
| Tushib qolgan kod | faqat Dasturlash | matn, kod (aynan bitta `____` bilan), kutilgan natija, qabul qilinadigan javoblar (har qatorda bittasi), izoh |
| Natijani top | faqat Dasturlash | matn, kod, kutilgan natija, izoh |
| Kod yozish | faqat Dasturlash | matn (vazifa), ixtiyoriy boshlang'ich kod, namuna yechim, ixtiyoriy yashirin tekshiruvchi kod, kutilgan natija, izoh |

Kodli savollarda **Tekshirish** tugmasi kodni to'g'ri javob bilan ishga tushirib, natija kutilgan natijaga mosligini ko'rsatadi.
Kodda `____` bo'lmasa, tushib qolgan kod savoli saqlanmaydi.

### JSON orqali

**Savollar** → *JSON import*. "Qo'shish" — mavjud savollarga qo'shadi, "Hammasini almashtirish" — barcha savollarni o'chirib, fayldagilarni yuklaydi.
Fayl formati (`seed.json` bilan bir xil):

```json
[
  {"section": "math", "type": "multiple_choice", "text": "Hisoblang: 2 + 2",
   "options": ["3", "4", "5", "6"], "correct": "B", "explanation": "2 + 2 = 4."},
  {"section": "prog", "type": "fill_code", "text": "Bo'sh joyni to'ldiring",
   "code": "def kvadrat(x):\n    ____ x * x\nprint(kvadrat(5))",
   "expected_output": "25", "accepted_answers": ["return"], "explanation": "..."},
  {"section": "prog", "type": "output", "text": "Kod nimani chiqaradi?",
   "code": "print(len([1, 2, 3]))", "expected_output": "3", "explanation": "..."}
]
```

`section`: `math` | `prog` | `logic`. `type`: `multiple_choice` | `fill_code` | `output` | `write_code`.
`write_code` uchun `solution` (namuna yechim) majburiy, `code` — ixtiyoriy boshlang'ich kod,
`checker` — ixtiyoriy yashirin tekshiruvchi kod (o'quvchi kodidan keyin qo'shiladi; to'ldirilsa, kutilgan natija o'quvchiga ko'rsatilmaydi).

Boshlang'ich savollar `seed.json` da: Matematika va Mantiqiy dasturlash savollari
`Qabul_testi_30_savol_oson_matematika.docx` faylidan (javoblar kaliti va izohlari bilan) olingan.
Baza bo'sh bo'lsa, `seed.json` birinchi ishga tushishda avtomatik yuklanadi.
Bazani noldan boshlash uchun serverni to'xtatib, `omon_sinov.db*` fayllarini o'chiring.

## Baholash qoidalari

- **Test**: tanlangan variant to'g'ri javobga teng bo'lsa — 1 ball.
- **Natijani top**: qatorlar oxiridagi bo'sh joylar va oxirgi bo'sh qatorlar e'tiborga olinmaydi; harflar katta-kichikligi muhim.
- **Tushib qolgan kod**:
  1. javob (bo'sh joylarsiz) `accepted_answers` dan biriga teng bo'lsa — to'g'ri;
  2. aks holda javob kodga qo'yilib, serverda xavfsiz ishga tushiriladi; natija `expected_output` ga teng bo'lsa — to'g'ri.
- **Kod yozish**: o'quvchi dasturni o'zi yozadi (600 belgi / 30 qatorgacha). Dastur xavfsiz ishga tushiriladi va
  natijasi `expected_output` bilan solishtiriladi; taqiqlangan so'zlar bo'lsa, ishga tushirilmaydi.
  O'zgartirilmagan boshlang'ich kod noto'g'ri hisoblanadi.
  Seed'dagi 2 ta savolda o'quvchi funksiya yozadi (`juft_yigindi`, `unlilar_soni`); yashirin tekshiruvchi kod
  funksiyani bir nechta qiymat bilan chaqiradi, shuning uchun javobni yodlab `print(30)` deb yozish ishlamaydi.

Kodni ishga tushirish (`runner.py`): alohida `python -I` jarayoni, vaqtinchalik papka, 3 soniya timeout, bo'sh stdin,
Linuxda `resource` orqali CPU/xotira/fayl hajmi cheklovi. Javob 40 belgidan oshsa yoki unda `import`, `open`, `exec`,
`eval`, `__`, `os`, `sys`, `subprocess` (shuningdek `getattr`, `globals` kabi) so'zlar bo'lsa, u ishga tushirilmaydi va noto'g'ri hisoblanadi.

## O'quvchi uchun

- Kirishda to'liq ma'lumot so'raladi (hammasi majburiy): familiya, ism, otasining ismi, tug'ilgan sana,
  universitet, viloyat va tuman/shahar, telefon raqami, email. Bu ma'lumotlar admin natijalarida,
  batafsil sahifada va Excel eksportida ko'rinadi.
- Javoblar har o'zgarishda serverga saqlanadi. Sahifa yangilansa yoki kompyuter o'chib qolsa,
  o'sha ism va **telefon raqami** bilan qayta kirib, shu joydan davom etadi. Taymer server vaqti bo'yicha hisoblanadi.
- Bir telefon raqami bilan test faqat bir marta topshiriladi (admin natijani o'chirsa, qayta topshirish mumkin).
- Boshqa oyna/tabga o'tish sanab boriladi va admin natijalarida ko'rinadi.

## Testlar

```bash
python -m pytest -q
```

`tests/test_runner.py` va `tests/test_grading.py` uchala savol turini, cheksiz sikl (timeout), taqiqlangan so'zlar
va noto'g'ri javoblarni tekshiradi; `tests/test_app.py` — boshidan oxirigacha to'liq test oqimi.

## Logotip

`static/img/logo.png` faylini qo'ying — u sarlavhalarda ko'rinadi. Fayl bo'lmasa, yashil qalqon shaklidagi SVG ko'rsatiladi.
Fondagi suv belgisi — `static/img/gerb.png` (docx fayldagi maktab gerbi).

## Fayllar

```
app.py          o'quvchi sahifalari va API, ishga tushirish
admin.py        admin paneli
models.py       SQLite bazasi
grading.py      baholash
runner.py       kodni xavfsiz ishga tushirish
seed.json       boshlang'ich 30 savol
templates/      Jinja shablonlari
static/         CSS, JS, rasmlar, highlight.js (vendor)
tests/          pytest testlari
```
