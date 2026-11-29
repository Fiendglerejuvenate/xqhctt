// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest Metadaten zum aktuellen Symbol (`symbol_info`):
 * Boerse, Typ, Session-Herkunft, Beschreibung -- aus `chart.symbolExt()`,
 * dem Roh-Objekt, nicht aus dem gerenderten Symbol-Label.
 *
 * Kein Parameter, keine Sanitisierung noetig.
 *
 * `symbolExt()` liefert `null`, wenn das aktuelle Symbol nicht aufgeloest ist
 * (gemessen 22.07.2026, derselbe Befund wie bei `chart_get_state.js`) --
 * das ist hier ein eigener, benannter Fehlschlag (`reason: symbol_not_resolved`),
 * keine Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const info = chart.symbolExt();
    if (!info) {
      return { ok: false, reason: "symbol_not_resolved" };
    }
    return {
      ok: true,
      symbol: info.symbol,
      full_name: info.full_name,
      exchange: info.exchange,
      description: info.description,
      type: info.type,
      pro_name: info.pro_name,
      typespecs: info.typespecs || [],
      resolution: chart.resolution(),
      chart_type: chart.chartType(),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
