// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die Bildschirmkoordinaten (`getBoundingClientRect()`) eines Buttons
 * im offenen Bestätigungsdialog (`[data-name="confirm-dialog"]`) --
 * gebraucht, weil ein synthetisches JS-`.click()` auf diesem Dialogtyp
 * gemessen wirkungslos blieb (kein Fehler, aber auch keine Wirkung). Der
 * Aufrufer klickt die Mitte des gelieferten Rechtecks per echtem
 * CDP-Mausereignis (`cdp.keyboard.click_at`).
 *
 * Beide Bestätigungsdialoge dieser Tool-Gruppe ("Alle Symbole löschen?"
 * bei tv_watchlist_remove_all_symbols, "Diese Watchlist löschen?" bei
 * tv_watchlist_delete_entire_list) teilen sich Struktur und Button-Kennung
 * (`data-qa-id="yes-btn"`/`"no-btn"`) -- welcher der beiden gerade offen
 * ist, entscheidet der Aufrufer über den Ablauf, nicht dieser Baustein.
 *
 * __BUTTON__ ist bereits durch `safe_string()` gelaufen ("yes-btn"/"no-btn").
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="confirm-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "confirm_dialog_not_found" };
    }
    const btn = dialog.querySelector(`button[data-qa-id=${JSON.stringify(__BUTTON__)}]`);
    if (!btn) {
      return { ok: false, reason: "confirm_button_not_found" };
    }
    const rect = btn.getBoundingClientRect();
    return { ok: true, rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height } };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
