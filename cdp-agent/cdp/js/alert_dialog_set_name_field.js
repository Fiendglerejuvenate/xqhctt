// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schreibt den Alarmnamen ins Namensfeld (`#alert-name`) des geöffneten
 * Nachricht-Unterdialogs (`[data-qa-id="alerts-message-edit-dialog"]`) --
 * reines Setzen von `.value` würde von Reacts kontrolliertem Input
 * ignoriert, deshalb der native-Setter-Umweg (Vorbild
 * `layout_new_type_name.js`). Anders als das Schwellenwert-Feld ist dieses
 * Feld NICHT an einen Live-Feed gekoppelt -- der native Setter reicht,
 * kein Tastatur-Umweg nötig (gemessen 28.07.2026).
 *
 * __NAME__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  try {
    const input = document.querySelector("#alert-name");
    if (!input) {
      return { ok: false, reason: "name_field_not_found" };
    }
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(input, __NAME__);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return { ok: true, value: input.value };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
