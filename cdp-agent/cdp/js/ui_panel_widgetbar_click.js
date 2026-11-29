// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt einen Button in der rechten Widgetbar-Leiste per `data-name`
 * (`ui_open_panel`). __BUTTON_NAME__ ist bereits durch
 * `safe_string()` gelaufen -- feste interne Werte ("base" fuer Watchlist,
 * "alerts" fuer Alarme), nie Nutzertext.
 *
 * Ein Klick auf den bereits aktiven Button schliesst die ganze Leiste, ein
 * Klick auf eine andere Seite schaltet um (gemessen 23.07.2026) -- WANN
 * geklickt wird, entscheidet Python anhand des vorher gelesenen Zustands
 * (`ui_panel_widgetbar_state.js`); dieser Baustein fuehrt nur den Klick aus.
 * Synthetisches `.click()` genuegt hier (anders als beim Pine-Editor-
 * Escape/Ctrl+S) -- identisches Muster zu
 * `pine_editor_open_click.js`, gemessen wirksam.
 */
(() => {
  try {
    const buttonName = __BUTTON_NAME__;
    const btn = document.querySelector(`[data-name="${buttonName}"]`);
    if (!btn) {
      return { ok: false, reason: "button_not_found" };
    }
    btn.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
