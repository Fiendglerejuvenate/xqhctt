// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schnappschuss der sichtbaren Pane-Anzahl (`multichart_set_grid`).
 *
 * `.chart-container` ist die einzige gemessene, verlaessliche Quelle (22.07.2026):
 * `_chartWidgetCollection.getAll().length` waechst nach `setLayout()` zuverlaessig,
 * schrumpft aber nicht zurueck -- entfernte Panes bleiben als tote Eintraege im
 * internen Array. Reiner Schnappschuss ohne Parameter, wie `chart_ready_probe.js`.
 */
(() => {
  if (typeof window.TradingViewApi === "undefined" || !window.TradingViewApi._chartWidgetCollection) {
    return { ready_api: false };
  }
  try {
    const count = document.querySelectorAll(".chart-container").length;
    return { ready_api: true, pane_count: count };
  } catch {
    return { ready_api: false };
  }
})();
