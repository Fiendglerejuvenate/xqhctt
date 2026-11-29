// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schreibt den Suchbegriff ins Suchfeld des GEOEFFNETEN Indikator-Dialogs.
 *
 * Das Suchfeld traegt kein `data-name` -- seine `id`
 * ("indicators-dialog-search-input") ist der stabile, lokalisierungs-
 * unabhaengige Anker (gemessen 22.07.2026; spiegelt sich im `data-qa-id` der
 * Komponente, kein Text, kein hash-generierter Klassenname). Reines Setzen
 * von `.value` wuerde von Reacts kontrolliertem Input ignoriert -- der
 * native Property-Setter plus ein dispatchtes `input`-Event ist der
 * dokumentierte Umweg dafuer und greift hier nachweislich (gemessen), ganz
 * ohne die CDP-Input-Domain (die braucht erst das Schliessen per Escape,
 * s. `tools/indicator_dialog.py`).
 *
 * __QUERY__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="indicators-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const input = document.getElementById("indicators-dialog-search-input");
    if (!input) {
      return { ok: false, reason: "search_input_not_found" };
    }
    input.focus();
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(input, __QUERY__);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
