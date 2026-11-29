// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schreibt den Skriptnamen ins Namensfeld des GEOEFFNETEN Speichern-Dialogs
 * (`pine_save`) -- identische Technik wie
 * `indicator_dialog_type_query.js`: reines Setzen von `.value`
 * wuerde von Reacts kontrolliertem Input ignoriert, der native
 * Property-Setter plus ein dispatchtes `input`-Event greift nachweislich.
 *
 * Der Namens-Parameter ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="rename-dialog"]');
    if (!dialog || dialog.offsetParent === null) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const input = dialog.querySelector("input");
    if (!input) {
      return { ok: false, reason: "input_not_found" };
    }
    input.focus();
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(input, __NAME__);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
