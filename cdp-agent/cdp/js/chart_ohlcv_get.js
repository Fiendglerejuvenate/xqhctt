// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die letzten Preis-Bars der Hauptserie (`data_get_ohlcv`).
 *
 * Roh-Array `[time, open, high, low, close, volume]` aus `bars()` -- locale-
 * frei, keine Rundung hier: die 8-Dezimalstellen-Rundung passiert
 * auf der Python-Seite (`tools/data_ohlcv.py`), damit sie an einer Stelle
 * getestet werden kann statt zweimal (JS + Python).
 *
 * __COUNT__ ist eine bereits auf die Obergrenze (500) gekappte, sanitisierte
 * Ganzzahl (Python-Seite) -- dieser Baustein bekommt nur einen gueltigen Wert.
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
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
    const totalAvailable = bars.size();
    if (totalAvailable === 0) {
      return {
        ok: true,
        bars: [],
        total_available: 0,
        symbol: chart.symbol(),
        resolution: chart.resolution(),
      };
    }
    const lastIndex = bars.lastIndex();
    const firstIndex = bars.firstIndex();
    const requested = __COUNT__;
    const startIndex = Math.max(firstIndex, lastIndex - requested + 1);
    const out = [];
    for (let i = startIndex; i <= lastIndex; i++) {
      const value = bars.valueAt(i);
      if (value) {
        out.push(value);
      }
    }
    return {
      ok: true,
      bars: out,
      total_available: totalAvailable,
      symbol: chart.symbol(),
      resolution: chart.resolution(),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
