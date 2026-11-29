/*
 * Entfernt eine Studie per Entity-ID (`chart_manage_indicator`,
 * remove-Zweig) -- reine JS-Injektion ueber die offizielle
 * `removeEntity()`-Methode, kein Dialog.
 *
 * __STUDY_ID__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    api.activeChart().removeEntity(__STUDY_ID__);
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
