/**
 * Omon Sinov → Google Sheets.
 *
 * Bu skript Google jadvaliga biriktiriladi (Kengaytmalar → Apps Script) va
 * veb-ilova sifatida joylashtiriladi. Omon Sinov sayti test yakunlanganda shu
 * manzilga natijani yuboradi; skript uni "Natijalar" varag'iga yozadi.
 *
 * Veb-ilova manzili (.../exec) maxfiy saqlanadi: u faqat saytning
 * GSHEET_WEBHOOK_URL sozlamasida turadi. Qo'shimcha himoya kerak bo'lsa,
 * Project Settings → Script properties bo'limida SECRET qo'shing va saytda
 * GSHEET_SECRET ga xuddi shu qiymatni yozing; shunda SECRET majburiy bo'ladi.
 */
const SHEET_NAME = 'Natijalar';
// Skript jadvalning o'ziga biriktirilgan bo'lsa bo'sh qoldiring. Alohida skript
// bo'lsa, jadval manzilidagi /d/ va /edit orasidagi ID ni yozing.
const SPREADSHEET_ID = '';

function doPost(e) {
  let data;
  try {
    data = JSON.parse(e.postData.contents);
  } catch (err) {
    return reply_({ ok: false, error: 'JSON noto\'g\'ri' });
  }
  const secret = PropertiesService.getScriptProperties().getProperty('SECRET');
  if (secret && data.secret !== secret) {
    return reply_({ ok: false, error: 'Ruxsat yo\'q' });
  }

  const lock = LockService.getScriptLock();
  lock.waitLock(20000);  // bir vaqtda bir nechta o'quvchi yakunlasa
  try {
    const sheet = getSheet_(data.headers);
    if (data.action === 'upsert') {
      return reply_({ ok: true, written: upsert_(sheet, data.rows || []) });
    }
    if (data.action === 'delete') {
      return reply_({ ok: true, deleted: remove_(sheet, data.ids || []) });
    }
    return reply_({ ok: false, error: 'Noma\'lum amal' });
  } finally {
    lock.releaseLock();
  }
}

function doGet() {
  return reply_({ ok: true, service: 'Omon Sinov → Google Sheets' });
}

function getSheet_(headers) {
  const book = SPREADSHEET_ID
    ? SpreadsheetApp.openById(SPREADSHEET_ID)
    : SpreadsheetApp.getActiveSpreadsheet();
  let sheet = book.getSheetByName(SHEET_NAME);
  if (!sheet) {
    const first = book.getSheets()[0];
    // Yangi jadvalning bo'sh "Sheet1" varag'i qayta nomlanadi, aks holda yangi varaq
    if (book.getSheets().length === 1 && first.getLastRow() === 0) {
      sheet = first.setName(SHEET_NAME);
    } else {
      sheet = book.insertSheet(SHEET_NAME);
    }
  }
  if (headers && headers.length && sheet.getLastRow() === 0) {
    sheet.appendRow(headers);
    sheet.getRange(1, 1, 1, headers.length)
      .setFontWeight('bold').setFontColor('#ffffff').setBackground('#017C43');
    sheet.setFrozenRows(1);
  }
  return sheet;
}

function rowIndexById_(sheet) {
  const index = {};
  const last = sheet.getLastRow();
  if (last < 2) return index;
  const ids = sheet.getRange(2, 1, last - 1, 1).getValues();
  ids.forEach(function (r, i) { index[String(r[0])] = i + 2; });
  return index;
}

// Google "+998..." kabi matnni songa aylantirib "+" ni tashlab yuboradi;
// boshidagi apostrof qiymatni matn sifatida saqlaydi (jadvalda ko'rinmaydi).
function asText_(row) {
  return row.map(function (v) {
    return (typeof v === 'string' && /^[+=-]/.test(v)) ? "'" + v : v;
  });
}

function upsert_(sheet, rows) {
  const index = rowIndexById_(sheet);
  rows.map(asText_).forEach(function (row) {
    const at = index[String(row[0])];
    if (at) {
      sheet.getRange(at, 1, 1, row.length).setValues([row]);
    } else {
      sheet.appendRow(row);
      index[String(row[0])] = sheet.getLastRow();
    }
  });
  return rows.length;
}

function remove_(sheet, ids) {
  const index = rowIndexById_(sheet);
  const rows = ids.map(function (id) { return index[String(id)]; })
                  .filter(function (r) { return r; })
                  .sort(function (a, b) { return b - a; });
  rows.forEach(function (r) { sheet.deleteRow(r); });
  return rows.length;
}

function reply_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
