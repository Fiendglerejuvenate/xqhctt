/*
 * Entfernt alle Zeichnungen des aktiven Charts (`tv_draw_remove_all_drawings`) ueber
 * `chart.removeAllShapes()`.
 *
 * Wie `removeEntity()` ist der Rueckgabewert kein Erfolgsnachweis (s.
 * `chart_draw_remove_one.js`) -- das Python-Tool liest die Zeichnungsliste vor
 * und nach dem Aufruf zurueck.
 *
 * Keine Platzhalter -- dieser Baustein braucht keinen Parameter.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    chart.removeAllShapes();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
