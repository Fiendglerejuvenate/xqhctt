// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Schreibt die Alarmnachricht ins Nachrichtenfeld (`#alert-message`, eine
 * TEXTAREA) des geöffneten Nachricht-Unterdialogs -- nativer Setter auf
 * `HTMLTextAreaElement.prototype` (nicht `HTMLInputElement`, das Feld ist
 * kein `<input>`), sonst dieselbe Begründung wie
 * `alert_dialog_set_name_field.js`.
 *
 * __MESSAGE__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  try {
    const textarea = document.querySelector("#alert-message");
    if (!textarea) {
      return { ok: false, reason: "message_field_not_found" };
    }
    const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
    setter.call(textarea, __MESSAGE__);
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
    return { ok: true, value: textarea.value };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
