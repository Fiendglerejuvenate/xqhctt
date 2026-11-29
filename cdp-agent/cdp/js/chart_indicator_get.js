// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Einstellungen/Inputs einer Studie (`indicator_chart_get_inputs`) --
 * ueber die Roh-Objekt-API, kein Blick ins gerenderte Einstellungsdialog-DOM.
 *
 * `study.inputs()` liefert je nach Skript-Typ entweder rohe Werte direkt
 * (z. B. `{"text": "..."}`) oder gewrappte `{v, f, t}`-Objekte (z. B. bei
 * Strategien, gemessen 22.07.2026) -- der Blob-Filter fuer lange
 * String-Inputs laeuft deshalb generisch auf der Python-Seite
 * (`tools/data_studies.py`), nicht hier, und behandelt beide Formen gleich.
 *
 * `name`/Anzeigename wird bewusst NICHT geliefert (Sweep-Befund) --
 * `description` aus `metaInfo()` ist der zuverlaessige Identifikator.
 *
 * __STUDY_ID__ ist ein bereits sanitisiertes JS-String-Literal.
 *
 * Wie `chart_study_values_get.js`: Study-Zugehoerigkeit wird ueber
 * `chart.getAllStudies()` geprueft, nicht ueber blosses Vorhandensein von
 * `metaInfo` -- eingebaute Overlays (Dividends/Splits/...) tragen `metaInfo`
 * ebenfalls, sind aber keine Indikatoren (gemessen 22.07.2026).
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
    for (let i = 0; i < sources.length; i++) {
      const s = sources[i];
      let sid = null;
      try {
        sid = s.id ? s.id() : null;
      } catch {
        continue;
      }
      if (sid !== __STUDY_ID__ || !studyIds[sid]) {
        continue;
      }
      let description = null;
      try {
        description = s.metaInfo().description;
      } catch {}
      let visible = null;
      try {
        visible = s.isVisible();
      } catch {}
      let inputsRaw = null;
      try {
        inputsRaw = s.inputs();
      } catch (inputsError) {
        return { ok: false, reason: "inputs_unavailable", error: String(inputsError) };
      }
      return { ok: true, study_id: sid, description: description, visible: visible, inputs: inputsRaw };
    }
    return { ok: false, reason: "study_not_found" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
