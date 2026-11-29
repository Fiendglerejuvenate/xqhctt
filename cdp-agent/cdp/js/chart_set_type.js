/*
 * Wechselt die Chart-Darstellung (`chart_set_type`).
 *
 * __TYPE_NUM__ ist bereits durch `cdp.sanitize.require_finite()` gelaufen und
 * in Python auf den gueltigen Bereich 0..9 geprueft (Python-Seite:
 * `tools/chart_control.py`) -- hier steht eine reine Zahl, keine
 * String-Sanitisierung noetig.
 *
 * Gemessen (22.07.2026): `chart.setChartType(99)` wirft NICHT und wird
 * klaglos uebernommen (`chartType()` liefert danach 99) -- TradingView
 * validiert den Zahlenbereich selbst nicht. Die Gueltigkeitspruefung
 * (0..9, Bars..HollowCandles) liegt deshalb bewusst in Python, VOR diesem
 * Aufruf -- dieser Baustein bekommt nie einen Wert ausserhalb 0..9 zu sehen.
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
    const before = chart.chartType();
    chart.setChartType(__TYPE_NUM__);
    return { ok: true, before: before };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
