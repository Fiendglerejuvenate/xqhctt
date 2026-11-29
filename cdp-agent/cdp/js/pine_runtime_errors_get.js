// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Laufzeitfehler je Study-Quelle (`pine_get_runtime_errors`).
 *
 * `dataSources()[i].status()` liefert strukturiert und locale-frei:
 *   {type: 2}                                  -- normal, kein Laufzeitfehler
 *   {type: 3, errorDescription: {error, ctx, stack_trace, title}}
 *                                               -- Laufzeitfehler (ctx traegt
 *                                                  u. a. den Fehlercode, s. u.)
 * Gemessen (24.07.2026): eine ausgeblendete Study (`visible:
 * false`) liefert WEDER type 2 NOCH type 3, sondern {type: 0} -- kein
 * belegbarer fehlerfreier Zustand. Dieser Baustein liefert das rohe
 * `status()`-Objekt unveraendert zurueck; die Interpretation
 * (has_runtime_error/code/message/line) uebernimmt
 * `tools/pine_runtime_errors.py`, nicht dieser Baustein.
 *
 * __STUDY_ID__ ist entweder ein sanitisiertes JS-String-Literal (Filter auf
 * eine Study) oder das Literal `null` (alle Study-Quellen).
 *
 * Als "Study" zaehlt hier dieselbe Menge wie in `chart_study_values_get.js`
 * (`chart.getAllStudies()`) -- NICHT jede `dataSources()`-Quelle mit
 * `metaInfo`: eingebaute Overlays (Dividends/Splits/Earnings/Rolldates)
 * tragen ebenfalls `metaInfo`, sind aber keine Indikatoren.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const studyIds = {};
    try {
      const allStudies = chart.getAllStudies();
      for (let k = 0; k < allStudies.length; k++) {
        studyIds[allStudies[k].id] = true;
      }
    } catch {}
    const sources = chart._chartWidget.model().model().dataSources();
    const filterId = __STUDY_ID__;
    const studies = [];
    for (let i = 0; i < sources.length; i++) {
      const s = sources[i];
      let sid = null;
      try {
        sid = s.id ? s.id() : null;
      } catch {
        continue;
      }
      if (!sid || !studyIds[sid]) {
        continue; // keine echte Study (Crosshair, Series, eingebaute Overlays usw.)
      }
      if (filterId && sid !== filterId) {
        continue;
      }
      const entry = { study_id: sid, visible: null, description: null, status: null };
      try {
        entry.visible = s.isVisible();
      } catch {}
      try {
        entry.description = s.metaInfo().description;
      } catch {}
      try {
        entry.status = s.status();
      } catch (statusError) {
        entry.status_error = String(statusError);
      }
      studies.push(entry);
    }
    return { ok: true, studies: studies };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
