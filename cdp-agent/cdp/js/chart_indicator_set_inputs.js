// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Setzt Input-Werte einer Studie NACH dem Anlegen und liest sie zurueck
 * (`indicator_chart_set_inputs`) -- das Inputs-Argument von
 * `createStudy()` gilt als unzuverlaessig (Issue #249 des Altprojekts),
 * deshalb der getrennte Weg ueber `getInputValues()`/`setInputValues()`
 * (gemessen 22.07.2026: liefert je Input `{id, value}`, z. B.
 * `{"id":"length","value":14}`, `{"id":"source","value":"close"}").
 *
 * __STUDY_ID__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 * __INPUTS__ ist ein bereits fertiges JS-Objekt-Literal (Python-Seite:
 * `tools/indicator_settings.py` sanitisiert jeden Wert einzeln --
 * `require_finite()` fuer Zahlen, unveraendert fuer Strings/Bools -- und
 * serialisiert das Ganze ueber `json.dumps(..., ensure_ascii=True)`).
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const study = api.activeChart().getStudyById(__STUDY_ID__);
    if (!study) {
      return { ok: false, reason: "study_not_found" };
    }
    const overrides = __INPUTS__;
    const current = study.getInputValues();
    const knownIds = {};
    for (let i = 0; i < current.length; i++) {
      knownIds[current[i].id] = true;
    }
    const applied = {};
    const unknown = [];
    for (const key in overrides) {
      if (!Object.hasOwn(overrides, key)) continue;
      if (knownIds[key]) {
        for (let j = 0; j < current.length; j++) {
          if (current[j].id === key) {
            current[j].value = overrides[key];
          }
        }
        applied[key] = overrides[key];
      } else {
        unknown.push(key);
      }
    }
    study.setInputValues(current);
    const after = study.getInputValues();
    const confirmed = {};
    for (let k = 0; k < after.length; k++) {
      if (Object.hasOwn(applied, after[k].id)) {
        confirmed[after[k].id] = after[k].value;
      }
    }
    return { ok: true, applied: applied, unknown: unknown, confirmed: confirmed };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
