// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schreibt den Namen ins Inline-Eingabefeld, das nach dem Klick auf den
 * Menüpunkt "Neue Liste erstellen" erscheint (`tv_watchlist_new`).
 *
 * Anders als beim Layout-Dialog (`layout_new_type_name.js`) ist das hier
 * KEIN modales Dialogfeld, sondern ein Inline-Input direkt im
 * Kopfzeilen-Menü (gemessen 27.07.2026, nicht zuverlässig automatisch
 * fokussiert, deshalb expliziter `.focus()` statt `document.activeElement`).
 * Gefunden wird das Feld über TradingViews eigenes Kennsystem --
 * `[data-name="rename-dialog"] input[data-qa-id="ui-lib-Input-input"]`
 * (live bestätigt 28.07.2026, genau ein Treffer) -- statt über die
 * gehashte CSS-Modul-Klasse, die frueher hier stand (`input.input-H0xdCnFS`,
 * live weiterhin gueltig, aber ein Hash rotiert beim naechsten Deploy ohne
 * Vorwarnung, ein `data-qa-id` nicht).
 *
 * Reines Setzen von `.value` würde von Reacts kontrolliertem Input
 * ignoriert -- derselbe native-Setter-Umweg wie `layout_new_type_name.js`.
 *
 * __NAME__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const input = document.querySelector(
      '[data-name="rename-dialog"] input[data-qa-id="ui-lib-Input-input"]'
    );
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
