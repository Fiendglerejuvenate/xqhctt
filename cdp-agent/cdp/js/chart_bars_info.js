// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liefert die Kennzahlen, die die requestMoreData()-Schleife von
 * `chart_set_visible_range` braucht (Altcode-Mechanik):
 * Bar-Anzahl, Zeitpunkt des aeltesten geladenen Bars, und ob der Feed
 * ueberhaupt noch mehr Historie liefern kann.
 *
 * Kein Parameter, keine Sanitisierung noetig. `first_bar_time` kommt aus dem
 * Roh-Bar-Array `[time, open, high, low, close, volume]` (locale-frei).
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false };
    }
    const mainSeries = api.activeChart()._chartWidget.model().mainSeries();
    const bars = mainSeries.bars();
    const barCount = bars.size();
    const firstValue = barCount > 0 ? bars.valueAt(bars.firstIndex()) : null;
    let moreAvailable = true;
    try {
      moreAvailable = mainSeries.requestMoreDataAvailable();
    } catch {}
    return {
      ok: true,
      bar_count: barCount,
      first_bar_time: firstValue ? firstValue[0] : null,
      more_available: !!moreAvailable,
    };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
