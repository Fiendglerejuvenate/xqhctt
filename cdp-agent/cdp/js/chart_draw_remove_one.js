// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Entfernt eine Zeichnung per Entity-ID (`tv_draw_remove_drawings`) ueber
 * `chart.removeEntity(id)`.
 *
 * FALLE (gemessen 26.07.2026, Testlayout): `removeEntity()` mit einer
 * ungueltigen ID ist ein stiller No-op -- kein Fehler, keine Ausnahme, keine
 * Wirkung. Der Rueckgabewert taugt deshalb NICHT als Erfolgsnachweis; das
 * Python-Tool liest die Zeichnungsliste vor und nach dem Aufruf zurueck.
 *
 * __SHAPE_ID__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    chart.removeEntity(__SHAPE_ID__);
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
