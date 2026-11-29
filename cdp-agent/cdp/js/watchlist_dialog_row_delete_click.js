// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt den echten Löschknopf (`action-4`, `[data-name="remove-button"]`)
 * einer Zeile im (bereits geöffneten) "Watchlisten"-Dialog per `data-id` --
 * NICHT das Kopfzeilen-Menü "Liste löschen" (das leert nur, s.
 * `tools/watchlist_manage.py`-Moduldocstring). Öffnet den
 * Bestätigungsdialog "Diese Watchlist löschen?". __ROW_ID__ ist bereits
 * durch `safe_string()` gelaufen.
 */
(() => {
  try {
    const target = __ROW_ID__;
    const rows = document.querySelectorAll('[data-role="list-item"]');
    for (let i = 0; i < rows.length; i++) {
      if (rows[i].getAttribute("data-id") === target) {
        const btn = rows[i].querySelector('[data-name="remove-button"]');
        if (!btn) {
          return { ok: false, reason: "remove_button_not_found" };
        }
        btn.click();
        return { ok: true };
      }
    }
    return { ok: false, reason: "row_not_found" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
