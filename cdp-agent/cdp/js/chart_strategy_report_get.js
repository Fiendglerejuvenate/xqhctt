// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Holt reportData() EINER Strategie-Quelle -- einmaliger Schnappschuss, kein
 * JS-eigenes Warten. Das Poll-Timing gehoert
 * nach Python (`tools/strategy_common.py`), identisches Muster zu
 * `indicator_add.py::_wait_for_new_study`.
 *
 * __STUDY_ID__ ist bereits durch `safe_string()` gelaufen.
 *
 * Gemessen (23.07.2026): `reportData()` liefert `null`/`undefined`, wenn die
 * Strategie gerade ausgeblendet ist ODER der Report noch nicht fertig
 * berechnet wurde -- beides erscheint hier als `reason:"report_not_ready"`,
 * die Unterscheidung trifft Python ueber `chart_strategy_sources_get.js`
 * (Sichtbarkeit separat gelesen).
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const sources = chart._chartWidget.model().model().dataSources();
    let target = null;
    for (let i = 0; i < sources.length; i++) {
      const src = sources[i];
      const id = typeof src.id === "function" ? src.id() : null;
      if (id === __STUDY_ID__) {
        target = src;
        break;
      }
    }
    if (!target) {
      return { ok: false, reason: "study_not_found" };
    }
    const meta = typeof target.metaInfo === "function" ? target.metaInfo() : null;
    // meta ist durch die Zeile darueber nachweislich nur Objekt oder null,
    // kein anderer falsy-Wert -- Optional-Chaining ist hier verhaltensgleich.
    if (meta?.isTVScriptStrategy !== true) {
      return { ok: false, reason: "not_a_strategy" };
    }
    if (typeof target.reportData !== "function") {
      return { ok: false, reason: "no_report_method" };
    }
    const report = target.reportData();
    if (!report) {
      return { ok: false, reason: "report_not_ready" };
    }
    return { ok: true, report: report };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
