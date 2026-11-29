/*
 * Liest die Bildschirmkoordinaten (`getBoundingClientRect()`) eines Buttons
 * im offenen Lösch-Bestätigungsdialog ("Diesen Alarm löschen?",
 * `[data-name="confirm-dialog"]`) -- ein synthetisches JS-`.click()` blieb
 * bei diesem Dialogtyp gemessen wirkungslos (Vorbild: derselbe Befund bei
 * der Beobachtungsliste, `watchlist_confirm_dialog_button_rect.js`).
 * Bewusst ein EIGENER Baustein für die Alarm-Gruppe statt Wieder-
 * verwendung von deren Datei -- beide Dialogtypen sehen strukturell
 * ähnlich aus, aber eine Tool-Gruppe soll nicht an der Selektor-Wahl
 * einer anderen hängen.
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
