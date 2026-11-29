// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Blendet eine Studie ein/aus und liest den Zustand zurueck
 * (`indicator_chart_set_visibility`) -- reine JS-Injektion, kein Dialog
 * (identisches Muster zu `tests/js/chart_state_restore.js`).
 *
 * __STUDY_ID__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 * __VISIBLE__ ist das JS-Literal `true`/`false` (Python-Seite baut das aus
 * einem echten bool, kein String-Vergleich noetig).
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
    const before = study.isVisible();
    study.setVisible(__VISIBLE__);
    const after = study.isVisible();
    return { ok: true, before: before, after: after };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
