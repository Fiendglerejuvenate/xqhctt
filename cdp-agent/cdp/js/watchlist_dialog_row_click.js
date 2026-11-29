/*
 * Klickt eine Zeile im (bereits geöffneten) "Watchlisten"-Dialog per
 * `data-id`, um sie zur aktiven Beobachtungsliste zu machen (gemessen: der
 * Header-Titel wechselt sofort). __ROW_ID__ ist bereits durch
 * `safe_string()` gelaufen.
 */
(() => {
  try {
    const target = __ROW_ID__;
    const rows = document.querySelectorAll('[data-role="list-item"]');
    for (let i = 0; i < rows.length; i++) {
      if (rows[i].getAttribute("data-id") === target) {
        rows[i].click();
        return { ok: true };
      }
    }
    return { ok: false, reason: "row_not_found" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
