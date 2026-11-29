// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Fuellt das Suchfeld des Oeffnen-Dialogs mit dem gesuchten Skriptnamen.
 * `__NAME__` kommt bereits durch `sanitize.safe_string()`
 * (s. `cdp/js_loader.py`).
 *
 * Der Wert wird ueber den nativen `value`-Setter gesetzt und ein
 * `input`-Ereignis nachgeschoben -- React bemerkt eine direkte
 * `input.value = ...`-Zuweisung sonst nicht und filtert die Liste nicht
 * (gemessen 23.07.2026, gleiche Technik wie im Loeschhelfer der Live-Tests).
 *
 * Die Suche filtert nur die Anzeige -- die AUSWAHL trifft danach
 * `pine_open_dialog_locate_row.js` ueber exakten Textvergleich, nie ueber
 * "die erste Zeile nach dem Filtern".
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="open-user-script-dialog"]');
    const input = dialog ? dialog.querySelector("input") : null;
    if (!input) {
      return { ok: false, reason: "search_input_not_found" };
    }
    input.focus();
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(input, __NAME__);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return { ok: true, typed: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
