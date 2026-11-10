/**
 * Приём заявок из «ИИ-администратора» в Google-таблицу.
 *
 * Установка (5 минут):
 * 1. Создайте Google-таблицу (лучше на аккаунте владельца бизнеса).
 * 2. Меню «Расширения» → «Apps Script». Удалите всё в редакторе и вставьте этот код. Сохраните.
 * 3. «Начать развертывание» → «Новое развертывание» → тип «Веб-приложение».
 *    Выполнять от имени: «Я». У кого есть доступ: «Все». Нажмите «Развернуть» и разрешите доступ.
 * 4. Скопируйте адрес веб-приложения (начинается с https://script.google.com/macros/s/...).
 * 5. В админ-боте отправьте:  /webhook НОМЕР_КЛИЕНТА адрес
 *
 * Новые заявки добавляются строками, а уточнения (имя, время и т.п.) обновляют ту же строку.
 */

var HEADERS = ["№", "Дата", "Статус", "Имя", "Телефон", "Запрос", "Когда удобно", "Источник", "Telegram", "Компания"];

function doPost(e) {
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var data = JSON.parse(e.postData.contents);
    var lead = data.lead || {};
    var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
    if (sheet.getLastRow() === 0) {
      sheet.appendRow(HEADERS);
      sheet.setFrozenRows(1);
    }
    var row = [
      lead.id,
      lead.created_at ? new Date(lead.created_at) : new Date(),
      lead.status || "new",
      lead.name || "",
      lead.phone ? "'" + lead.phone : "", // апостроф, чтобы таблица не считала номер формулой
      lead.request || "",
      lead.preferred_time || "",
      lead.source || "",
      lead.tg_username ? "@" + lead.tg_username : "",
      (data.client && data.client.name) || ""
    ];
    var existing = findRow(sheet, lead.id);
    if (existing > 0) {
      sheet.getRange(existing, 1, 1, row.length).setValues([row]);
    } else {
      sheet.appendRow(row);
    }
    return ContentService.createTextOutput(JSON.stringify({ ok: true }))
      .setMimeType(ContentService.MimeType.JSON);
  } finally {
    lock.releaseLock();
  }
}

function findRow(sheet, id) {
  if (!id || sheet.getLastRow() < 2) return -1;
  var ids = sheet.getRange(2, 1, sheet.getLastRow() - 1, 1).getValues();
  for (var i = 0; i < ids.length; i++) {
    if (String(ids[i][0]) === String(id)) return i + 2;
  }
  return -1;
}
