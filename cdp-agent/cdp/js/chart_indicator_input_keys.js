/*
 * Liefert die SCHLUESSEL des Roh-Input-Objekts einer Studie
 * (`indicator_chart_set_inputs`, Wirkungsnachweis) -- nicht die Werte.
 *
 * Warum getrennt von `chart_indicator_set_inputs.js`: Das Setzen laeuft ueber
 * `getStudyById().getInputValues()/setInputValues()`, also die
 * `{id, value}`-Liste der DEKLARIERTEN Inputs. Das Roh-Objekt einer
 * Pine-Studie traegt darueber hinaus technische Felder -- `text` (der
 * kompilierte Pine-Quelltext), `pineId`, `pineVersion` --, die in dieser
 * Liste NICHT vorkommen. Gemessen am 20.08.2026 an
 * `trend_viewer_001_inc_1`: nach einem `setInputValues()` stand das
 * Roh-Objekt leer da, die Studie meldete "Can't parse pine" und war nur
 * durch Entfernen und Neuauflegen zu retten.
 *
 * Nur die Schluessel, bewusst: `text` ist der komplette kompilierte
 * Quelltext (gemessen 11.598 Zeichen) -- ihn zweimal je Aufruf durch die
 * Leitung zu schicken, um festzustellen, DASS es ihn noch gibt, waere
 * Verschwendung. Die Schluesselmenge beantwortet die Frage vollstaendig.
 *
 * Derselbe Zugriffsweg wie `chart_indicator_get.js` (`dataSources()` plus
 * Abgleich gegen `getAllStudies()`), damit beide dasselbe Objekt sehen --
 * eingebaute Overlays tragen `metaInfo` ebenfalls, sind aber keine
 * Indikatoren.
 *
 * __STUDY_ID__ ist ein bereits sanitisiertes JS-String-Literal.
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
      let raw = null;
      try {
        raw = s.inputs();
      } catch (inputsError) {
        return { ok: false, reason: "inputs_unavailable", error: String(inputsError) };
      }
      if (!raw || typeof raw !== "object") {
        return { ok: true, keys: [], is_pine: false };
      }
      const keys = [];
      for (const key in raw) {
        if (Object.hasOwn(raw, key)) {
          keys.push(key);
        }
      }
      // `text` traegt den kompilierten Quelltext -- daran haengt, ob die
      // Studie ueberhaupt noch rechnen kann. `pineId`/`pineVersion` sind die
      // beiden anderen technischen Felder, die die Inputs-Liste nicht kennt.
      return {
        ok: true,
        keys: keys,
        is_pine: Object.hasOwn(raw, "text") || Object.hasOwn(raw, "pineId"),
      };
    }
    return { ok: false, reason: "study_not_found" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
