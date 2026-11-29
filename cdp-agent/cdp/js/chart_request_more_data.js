// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Loest genau einen `requestMoreData()`-Nachlade-Schritt aus (Altcode-Mechanik:
 * 1000 Bars je Anfrage, wie `chart.js:203` des Altprojekts).
 * Die Schleife samt Obergrenze und Pause lebt in Python
 * (`tools/chart_range.py`) -- dieser Baustein ist bewusst ein einzelner
 * Schritt, kein eigenes Timing.
 *
 * Kein Parameter, keine Sanitisierung noetig.
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false };
    }
    api.activeChart()._chartWidget.model().mainSeries().requestMoreData(1000);
    return { ok: true };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
