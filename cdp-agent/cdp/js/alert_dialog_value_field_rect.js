// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest Bildschirmkoordinaten und aktuellen Wert des Schwellenwert-Felds
 * ("Wert") im geöffneten Alarm-Dialog -- für `crossing`/`greater_than`/
 * `less_than` bleibt es beim einzelnen Feld
 * `input[data-qa-id="ui-lib-Input-input end-band-range-input"]`
 * (Kanal-Bedingungen wechseln auf zwei Felder, außerhalb des
 * Tool-Scopes). Der Aufrufer fokussiert die Feldmitte per echtem
 * CDP-Mausklick, dann `select()` und `Input.insertText` -- ein reines
 * DOM-Setzen wird vom nächsten Kurs-Tick zurücküberschrieben (s.
 * Moduldocstring `tools/alert_write.py`).
 */
(() => {
  try {
    const dialog = document.querySelector('[data-qa-id="alerts-create-edit-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const input = dialog.querySelector('input[data-qa-id="ui-lib-Input-input end-band-range-input"]');
    if (!input) {
      return { ok: false, reason: "value_field_not_found" };
    }
    const rect = input.getBoundingClientRect();
    return {
      ok: true,
      rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
      current_value: input.value,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
