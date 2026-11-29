// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Oeffnet den "Layout erstellen"-Dialog (`layout_new_and_activate`).
 *
 * `_saveChartService.createEmptyChart()` ist die interne API dafuer -- sie
 * zeigt nur den Dialog (`_createEmptyController.show()`), legt NICHTS an
 * (gemessen 22.07.2026: kein neuer Tab, kein Cloud-Layout, solange "Erstellen"
 * nicht geklickt wird). Kein DOM-Scraping fuer das Oeffnen noetig, anders als
 * beim Indikator-Dialog ohne JS-Aequivalent.
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api?._saveChartService || typeof api._saveChartService.createEmptyChart !== "function") {
      return { ok: false, error: "_saveChartService.createEmptyChart nicht verfuegbar" };
    }
    api._saveChartService.createEmptyChart();
    return { ok: true };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
