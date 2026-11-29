// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt EIN Element per CSS-Selektor -- generischer Baustein für alle
 * Klicks INNERHALB des Alarm-Dialogs bzw. seiner Unterdialoge (Dropdown
 * öffnen, "Mehr anzeigen", Nachricht-/Benachrichtigungs-Button öffnen,
 * Unterdialog-"Anwenden"). Ein synthetisches `.click()` genügt hierfür
 * (gemessen 28.07.2026) -- NUR der initiale Öffnen-Klick auf
 * `[data-name="set-alert-button"]` und die Bestätigung im
 * Löschen-Dialog brauchen einen echten CDP-Mausklick (s.
 * `alert_create_open_button_rect.js` / `alert_confirm_dialog_button_rect.js`).
 *
 * __SELECTOR__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  try {
    const el = document.querySelector(__SELECTOR__);
    if (!el) {
      return { ok: false, reason: "element_not_found" };
    }
    el.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
