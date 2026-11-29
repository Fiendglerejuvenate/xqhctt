// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Zustand des Strategie-Tester-Footer-Panels (`ui_open_panel` +
 * `data_get_strategy_results` & Co.) ueber die offizielle
 * `window.TradingView.bottomWidgetBar`-API (gemessen 23.07.2026) -- kein
 * DOM-Klick, kein lokalisierter Text. Dieselbe API-Familie wie
 * `chart_depth_get.js` (`bottomWidgetBar.showWidget("DOM")`), hier fuer das
 * `"backtesting"`-Widget.
 *
 * `isWidgetEnabled('backtesting')` ist NICHT dasselbe wie "Panel sichtbar":
 * es meldet, ob es ueberhaupt einen Report zum Zeigen gibt (kein
 * TVScript-Strategie-Report auf dem Chart -> false, unabhaengig vom
 * Panel-Auf/Zu). `isVisible()` ist die Auf/Zu-Anzeige der Fussleiste selbst
 * (Observable-Objekt, `.value()` liest den aktuellen Wert).
 */
(() => {
  try {
    const bar = window.TradingView?.bottomWidgetBar;
    if (!bar || typeof bar.isWidgetEnabled !== "function") {
      return { ok: false, reason: "widget_bar_unavailable" };
    }
    const available = bar.isWidgetEnabled("backtesting") === true;
    let visible = null;
    try {
      visible = bar.isVisible().value();
    } catch {}
    return { ok: true, available: available, visible: visible };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
