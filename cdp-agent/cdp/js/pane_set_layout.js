// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Aendert das Pane-Raster (`pane_set_layout`).
 *
 * `_chartWidgetCollection.setLayout(code)` ist die interne API (kein UI-Klick
 * noetig) -- gemessen (22.07.2026): "s"/"2h"/"2v"/"3h"/"3v" wirken zuverlaessig
 * (Ground Truth `.chart-container`-Anzahl, s. `pane_snapshot.js`). Manche Codes
 * (z. B. "2x2") werfen auf diesem Account eine interne TradingView-Ausnahme
 * (`_checkProFeature`, vermutlich Plan-/Feature-Gate) -- das wird hier als
 * `ok:false` gemeldet, nicht als Absturz dieses Tools. Die tatsaechliche
 * Pane-Anzahl nach dem Aufruf liest die Python-Seite ueber
 * `wait.wait_for_pane_count_stable()` zurueck (kein `setInterval` hier, s.
 * `cdp/wait.py`).
 *
 * __CODE__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => (async () => {
    try {
      const api = window.TradingViewApi;
      if (!api?._chartWidgetCollection) {
        return { ok: false, error: "TradingViewApi._chartWidgetCollection nicht verfuegbar" };
      }
      await api._chartWidgetCollection.setLayout(__CODE__);
      return { ok: true };
    } catch (error) {
      return { ok: false, error: String(error) };
    }
  })())();
