/*
 * Zoomt auf einen Zeitraum ueber Bar-Indizes:
 * `chart.setVisibleRange({from, to})` existiert als Funktion, wirft aber
 * "Not implemented" (gemessen 22.07.2026). Der tragfaehige Weg ist der
 * Bar-Index-Nachbau des Altcodes
 * (`chart.js:207-223`) -- exakt das Muster, das `chart_state_restore.js`
 * fuer denselben Zweck schon einsetzt.
 *
 * Gemeinsamer Baustein fuer `chart_set_visible_range` UND
 * `chart_scroll_to_date` -- beide zoomen am Ende auf ein
 * Zeitfenster, nur die Herkunft von __FROM__/__TO__ unterscheidet sich.
 *
 * __FROM__/__TO__ sind bereits durch `cdp.sanitize.require_finite()` gelaufen
 * (Python-Seite) -- reine Zahlen, keine String-Sanitisierung noetig.
 *
 * Wirft nie durch: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false };
    }
    const chart = api.activeChart();
    const model = chart._chartWidget.model();
    const timeScale = model.timeScale();
    const bars = model.mainSeries().bars();
    const startIdx = bars.firstIndex();
    const endIdx = bars.lastIndex();
    let fromIdx = startIdx;
    let toIdx = endIdx;
    for (let i = startIdx; i <= endIdx; i++) {
      const value = bars.valueAt(i);
      if (value && value[0] >= __FROM__ && fromIdx === startIdx) fromIdx = i;
      if (value && value[0] <= __TO__) toIdx = i;
    }
    timeScale.zoomToBarsRange(fromIdx, toIdx);
    return { ok: true, from_index: fromIdx, to_index: toIdx };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
