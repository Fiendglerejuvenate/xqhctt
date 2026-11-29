// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Bestaetigt den Speichern-Namensdialog (`pine_save`) --
 * ausschliesslich ueber `data-qa-id="save-btn"` innerhalb
 * `[data-name="rename-dialog"]`. Ist der Button deaktiviert (leeres
 * Namensfeld) oder nicht auffindbar, wird NICHTS geklickt.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="rename-dialog"]');
    if (!dialog || dialog.offsetParent === null) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const btn = dialog.querySelector('[data-qa-id="save-btn"]');
    if (!btn) {
      return { ok: false, reason: "save_button_not_found" };
    }
    if (btn.getAttribute("aria-disabled") === "true") {
      return { ok: false, reason: "save_button_disabled" };
    }
    btn.click();
    return { ok: true, clicked: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
