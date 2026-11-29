/*
 * Zeigt/versteckt das Strategie-Tester-Footer-Panel ueber
 * `window.TradingView.bottomWidgetBar.show()/hide()` (gemessen
 * 23.07.2026 -- Details in `ui_panel_strategy_tester_state.js`). __ACTION__
 * ist bereits durch `safe_string()` gelaufen, fester interner Wert "show"
 * oder "hide" (kein Nutzertext).
 */
(() => {
  try {
    const bar = window.TradingView?.bottomWidgetBar;
    if (!bar) {
      return { ok: false, reason: "widget_bar_unavailable" };
    }
    const action = __ACTION__;
    if (action === "show") {
      bar.show();
    } else if (action === "hide") {
      bar.hide();
    } else {
      return { ok: false, reason: "invalid_action" };
    }
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
