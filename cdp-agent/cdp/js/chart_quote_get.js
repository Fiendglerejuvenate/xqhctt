// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Echtzeit-Preis-Snapshot der Hauptserie (`quote_get`).
 *
 * Liest den juengsten Bar aus `bars()` -- Roh-Array, locale-frei, echte
 * Zahlen statt lokalisierter Anzeigestrings. Kein Parameter, keine
 * Sanitisierung noetig: das eigentliche Symbolwechseln (bei Fremdsymbolen)
 * passiert vorher/nachher ueber `chart_set_symbol.js`
 * (`tools/chart_control.py:set_symbol_locked_body`), dieser Baustein liest
 * nur den aktuellen Zustand.
 *
 * Wirft nie: eine fehlende API oder ein leerer Bar-Bestand liefert ok:false
 * statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const mainSeries = chart._chartWidget.model().mainSeries();
    const bars = mainSeries.bars();
    if (bars.size() === 0) {
      return { ok: false, reason: "no_bars" };
    }
    const lastIndex = bars.lastIndex();
    const lastBar = bars.valueAt(lastIndex);
    if (!lastBar) {
      return { ok: false, reason: "no_bars" };
    }
    return {
      ok: true,
      symbol: chart.symbol(),
      resolution: chart.resolution(),
      time: lastBar[0],
      open: lastBar[1],
      high: lastBar[2],
      low: lastBar[3],
      close: lastBar[4],
      volume: lastBar[5],
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
