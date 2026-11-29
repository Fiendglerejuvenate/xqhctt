/*
 * Schreibt den Layoutnamen ins Namensfeld des GEOEFFNETEN "Layout erstellen"-
 * Dialogs (`layout_new_and_activate`).
 *
 * Das Feld traegt kein `data-name`, aber `data-qa-id="ui-lib-Input-input"`
 * innerhalb von `[data-name="create-dialog"]` -- lokalisierungsunabhaengig
 * (gemessen 22.07.2026), wie das Suchfeld des Indikator-Dialogs
 * (`indicator_dialog_type_query.js`). Reines Setzen von `.value` wuerde von
 * Reacts kontrolliertem Input ignoriert -- derselbe native-Setter-Umweg wie
 * dort.
 *
 * __NAME__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="create-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const input = dialog.querySelector('input[data-qa-id="ui-lib-Input-input"]');
    if (!input) {
      return { ok: false, reason: "name_input_not_found" };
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
