// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Wechselt die Chart-Aufloesung (`chart_set_timeframe`).
 *
 * __TIMEFRAME__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen
 * (Python-Seite: `tools/chart_control.py`).
 *
 * Gemessen (22.07.2026): `chart.setResolution()` wirft bei einer unbekannten
 * Aufloesung NICHT und aendert die Aufloesung auch nicht -- `chart.resolution()`
 * bleibt unveraendert beim alten Wert. Die Erkennung liegt deshalb in Python
 * (`chart_get_state.js` vorher/nachher: aendert sich `resolution` nicht auf
 * den angeforderten Wert, ist die Aufloesung abgelehnt worden) -- kein
 * Rollback noetig, weil nie etwas geaendert wurde.
 *
 * Wirft nie durch.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const before = chart.resolution();
    chart.setResolution(__TIMEFRAME__, {});
    return { ok: true, before: before };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
