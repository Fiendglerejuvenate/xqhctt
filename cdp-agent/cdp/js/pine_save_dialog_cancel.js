// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Bricht den Speichern-Namensdialog ab, ohne etwas zu speichern (`pine_save`,
 * Fehlerpfad) -- ausschliesslich ueber `data-qa-id="cancel-btn"`.
 * Best-effort: wirft nie, ein bereits geschlossener Dialog ist kein Fehler
 * (identisches Muster zu `layout_new_cancel.js`).
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="rename-dialog"]');
    if (!dialog || dialog.offsetParent === null) {
      return { ok: true, closed: "already" };
    }
    const btn = dialog.querySelector('[data-qa-id="cancel-btn"]');
    if (!btn) {
      return { ok: false, reason: "cancel_button_not_found" };
    }
    btn.click();
    return { ok: true, closed: "clicked" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
