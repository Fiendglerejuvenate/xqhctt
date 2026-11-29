// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Zustand der Balkenwiedergabe (`tv_replay_get_status`).
 *
 * Kein Parameter, reiner Lesezugriff. Alle Werte kommen aus
 * `TradingViewApi._replayApi` und `chart.replayStatus()` — nie aus der
 * gerenderten Wiedergabeleiste (die trägt lokalisierte Datumsstrings).
 *
 * Gemessen (03.08.2026, Testlayout BTCUSDT 1T):
 *   - Fast jede Methode des Replay-API liefert einen "watched value" mit
 *     `.value()`, nicht den Wert selbst — `readWatched()` deckt beide Formen ab.
 *   - Zeiten kommen in SEKUNDEN zurück (`currentDate()`, `getReplaySelectedDate()`,
 *     `getReplayDepth()`), während `selectDate()` Millisekunden nimmt. Beide
 *     Formen stehen deshalb im Ergebnis: `*_epoch` (Sekunden, roh) und `*_iso`.
 *   - `replayStatus()`: 0 = aus, 2 = läuft (Autoplay), 3 = pausiert.
 *   - Position und Gewinn stehen NICHT in `position()`/`realizedPL()` — die
 *     liefern dauerhaft `null`, weil `tradingUIController().activeModel()` in
 *     dieser TradingView-Version nie belegt wird (der Broker-Zweig läuft
 *     stattdessen). Quelle ist `replayStrategyFacade().reportData()`.
 *
 * Wirft nie durch.
 */
(() => {
  const readWatched = (getter) => {
    try {
      const value = getter();
      return value && typeof value.value === "function" ? value.value() : value;
    } catch {
      return null;
    }
  };

  const toIso = (epochSeconds) => {
    if (typeof epochSeconds !== "number" || !Number.isFinite(epochSeconds)) {
      return null;
    }
    try {
      return new Date(epochSeconds * 1000).toISOString();
    } catch {
      return null;
    }
  };

  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const replay = api._replayApi;
    if (!replay) {
      return { ok: false, reason: "no_replay_api" };
    }
    const chart = api.activeChart();

    let statusCode = null;
    try {
      statusCode = chart.replayStatus().value();
    } catch {}

    const currentEpoch = readWatched(() => replay.currentDate());
    const selectedEpoch = readWatched(() => replay.getReplaySelectedDate());
    const earliestEpoch = readWatched(() => replay.getReplayDepth());

    let barCount = null;
    let lastBarEpoch = null;
    try {
      const bars = chart._chartWidget.model().mainSeries().bars();
      barCount = bars.size();
      const lastIndex = bars.lastIndex();
      if (lastIndex !== null && lastIndex !== undefined) {
        lastBarEpoch = bars.valueAt(lastIndex)[0];
      }
    } catch {}

    // Auflösungen: die Liste enthält gemessen einen `null`-Eintrag (der
    // Automatik-Eintrag der Oberfläche) — der wird hier entfernt, die
    // Automatik steht separat in `auto_resolution`.
    let resolutions = readWatched(() => replay.replayResolutions());
    resolutions = Array.isArray(resolutions) ? resolutions.filter((r) => r !== null) : null;

    // Handelssitzung: nur vorhanden, solange der Replay läuft. Ein fehlender
    // Bericht ist eine Aussage ("nichts gehandelt"), kein Fehler.
    let trading = null;
    try {
      const report = replay.replayStrategyFacade().reportData();
      if (report) {
        const performance = report.performance?.all || {};
        trading = {
          currency: report.currency || null,
          position_qty: report.position ? report.position.qty : null,
          position_price: report.position ? report.position.price : null,
          open_pl: report.position ? report.position.openPL : null,
          net_profit: performance.netProfit !== undefined ? performance.netProfit : null,
          closed_trades: performance.totalTrades !== undefined ? performance.totalTrades : null,
          open_trades: performance.totalOpenTrades !== undefined ? performance.totalOpenTrades : null,
          filled_orders: Array.isArray(report.filledOrders) ? report.filledOrders.length : null,
          active_orders: Array.isArray(report.activeOrders) ? report.activeOrders.length : null,
        };
      }
    } catch {}

    return {
      ok: true,
      available: readWatched(() => replay.isReplayAvailable()),
      // Zwei Zustaende, die nicht dasselbe sind (gemessen 03.08.2026):
      // `mode_active` = der Wiedergabe-Modus ist eingeschaltet (Leiste offen);
      // `at_past_point` = die Wiedergabe steht auf einem Zeitpunkt VOR der
      // Gegenwart. Nach einem Sprung ans Ende gilt das erste, nicht das
      // zweite -- und nur das zweite bedeutet, dass die Datentools
      // Vergangenheitswerte liefern.
      mode_active: readWatched(() => replay.isReplayToolbarVisible()),
      at_past_point: readWatched(() => replay.isReplayStarted()),
      status_code: statusCode,
      autoplay: readWatched(() => replay.isAutoplayStarted()),
      autoplay_delay_ms: readWatched(() => replay.autoplayDelay()),
      current_date_epoch: currentEpoch,
      current_date_iso: toIso(currentEpoch),
      selected_date_epoch: selectedEpoch,
      selected_date_iso: toIso(selectedEpoch),
      earliest_date_epoch: earliestEpoch,
      earliest_date_iso: toIso(earliestEpoch),
      resolutions: resolutions,
      current_resolution: readWatched(() => replay.currentReplayResolution()),
      auto_resolution: readWatched(() => replay.autoReplayResolution()),
      chart_resolution: (() => {
        try {
          return chart.resolution();
        } catch {
          return null;
        }
      })(),
      symbol: (() => {
        try {
          return chart.symbol();
        } catch {
          return null;
        }
      })(),
      bar_count: barCount,
      last_bar_epoch: lastBarEpoch,
      last_bar_iso: toIso(lastBarEpoch),
      trading: trading,
      saved_session_dialog: document.querySelectorAll('[data-qa-id~="continue_replay_warning"]').length > 0,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
