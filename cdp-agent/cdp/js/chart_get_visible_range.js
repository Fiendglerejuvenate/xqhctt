// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den aktuell sichtbaren Zeitraum (`chart_get_visible_range`).
 *
 * Kein Parameter, keine Sanitisierung noetig. `visible_range` (Unix-Timestamps
 * in Sekunden) kommt aus `chart.getVisibleRange()`, `bars_range` zusaetzlich
 * aus `chart.getVisibleBarsRange()` (gemessen 22.07.2026: beide Methoden
 * vorhanden) -- beides Roh-Objekte, locale-frei.
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false };
    }
    const chart = api.activeChart();
    let visibleRange = null;
    let barsRange = null;
    try {
      visibleRange = chart.getVisibleRange();
    } catch {}
    try {
      barsRange = chart.getVisibleBarsRange();
    } catch {}
    return { ok: true, visible_range: visibleRange, bars_range: barsRange };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
