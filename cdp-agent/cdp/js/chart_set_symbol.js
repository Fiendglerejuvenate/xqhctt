// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Wechselt das Ticker-Symbol (`chart_set_symbol`).
 *
 * __SYMBOL__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen (Python-
 * Seite: `tools/chart_control.py`) -- ein fertiges JS-String-Literal, kein
 * weiteres Escaping noetig.
 *
 * Gemessen (22.07.2026): `chart.setSymbol()` wirft bei einem nicht
 * existierenden Symbol NICHT -- der String wird klaglos uebernommen, erst
 * `chart.symbolExt()` (null) und `bar_count` (0) zeigen den Fehlschlag. Die
 * Erkennung liegt deshalb in Python (`chart_get_state.js` vorher/nachher),
 * nicht hier -- dieser Baustein loest nur aus und meldet den Vorherwert fuer
 * einen moeglichen Rollback.
 *
 * Wirft nie durch: eine fehlende API oder eine echte JS-Ausnahme liefert
 * ok:false statt einer durchgereichten Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const before = chart.symbol();
    chart.setSymbol(__SYMBOL__, {});
    return { ok: true, before: before };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
