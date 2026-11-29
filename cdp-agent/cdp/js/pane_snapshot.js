// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest alle sichtbaren Panes mit Symbol, Aktiv-Status und Klick-Koordinaten
 * (`multichart_list_charts`, Grundlage fuer `multichart_set_active_chart`).
 *
 * Ground Truth ist `.chart-container` im DOM, nicht `_chartWidgetCollection
 * .getAll().length` (gemessen 22.07.2026: waechst zuverlaessig, schrumpft aber
 * nicht zurueck -- tote Eintraege bleiben im internen Array). Gemessen ist
 * dagegen: `getAll()[0..domCount-1]` entspricht Index-fuer-Index der
 * DOM-Reihenfolge der `.chart-container`-Elemente (Klick auf Container i
 * aktiviert nachweislich genau `getAll()[i]`) -- deshalb wird hier nur bis
 * `domCount` gelesen, nie darueber hinaus.
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api?._chartWidgetCollection) {
      return { ok: false, error: "TradingViewApi._chartWidgetCollection nicht verfuegbar" };
    }
    const containers = document.querySelectorAll(".chart-container");
    const domCount = containers.length;
    const all = api._chartWidgetCollection.getAll();
    const panes = [];
    for (let i = 0; i < domCount; i++) {
      const widget = all[i];
      const rect = containers[i].getBoundingClientRect();
      panes.push({
        index: i,
        symbol: widget && typeof widget.getSymbol === "function" ? widget.getSymbol() : null,
        active: widget && typeof widget.isActive === "function" ? Boolean(widget.isActive().value()) : null,
        rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
      });
    }
    return { ok: true, pane_count: domCount, panes: panes };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
