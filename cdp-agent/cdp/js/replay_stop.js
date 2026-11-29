// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Beendet die Balkenwiedergabe und kehrt in die Gegenwart zurück
 * (`tv_replay_stop`).
 *
 * Kein Parameter.
 *
 * Gemessen (03.08.2026, Testlayout BTCUSDT 1T):
 *   - `stopReplay()` beendet in 38 ms, ohne Rückfrage-Dialog. Danach: letzter
 *     Balken wieder in der Gegenwart (05.01.2025 -> 03.08.2026),
 *     `isReplayToolbarVisible()` und `isReplayStarted()` auf `false`,
 *     `replayStatus()` auf 0.
 *   - Abzugrenzen von zwei Nachbarn, die etwas anderes tun: `goToRealtime()`
 *     springt ans Ende der Aufzeichnung, BLEIBT aber im Wiedergabe-Modus, und
 *     `leaveReplay()` blendet nur die Leiste aus. Nur `stopReplay()` hebt den
 *     Nebeneffekt auf `bars()` auf — deshalb steht hier nur dieser Aufruf.
 *
 * Wirft nie durch.
 */
(async () => {
  const WAIT_TIMEOUT_MS = 6000;
  const WAIT_INTERVAL_MS = 100;

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const readWatched = (getter) => {
    try {
      const value = getter();
      return value && typeof value.value === "function" ? value.value() : value;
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

    const lastBarEpoch = () => {
      try {
        const bars = api.activeChart()._chartWidget.model().mainSeries().bars();
        const lastIndex = bars.lastIndex();
        return lastIndex === null || lastIndex === undefined ? null : bars.valueAt(lastIndex)[0];
      } catch {
        return null;
      }
    };

    const before = {
      mode_active: readWatched(() => replay.isReplayToolbarVisible()),
      at_past_point: readWatched(() => replay.isReplayStarted()),
      current_date_epoch: readWatched(() => replay.currentDate()),
      last_bar_epoch: lastBarEpoch(),
    };

    // Zu beenden gibt es etwas, sobald der MODUS an ist -- auch wenn die
    // Wiedergabe gerade am Ende steht und deshalb nicht mehr "in der
    // Vergangenheit" ist (gemessen 03.08.2026: nach einem Sprung ans Ende
    // `isReplayToolbarVisible()` true, `isReplayStarted()` false). Die erste
    // Fassung prüfte den falschen Wert und meldete dann "nichts zu tun",
    // während die Wiedergabeleiste sichtbar offen stand.
    if (before.mode_active !== true) {
      return {
        ok: true,
        was_active: false,
        mode_active: false,
        at_past_point: false,
        before: before,
        last_bar_epoch: before.last_bar_epoch,
      };
    }

    try {
      await replay.stopReplay();
    } catch (error) {
      return { ok: false, reason: "stop_failed", error: String(error), before: before };
    }

    // Den gemerkten Startpunkt der Sitzung wegräumen (gesetzt von
    // `tv_replay_start`, gelesen von `tv_replay_reset_to_start`). Mit dem Ende
    // der Wiedergabe ist er hinfällig -- bliebe er stehen, spränge ein späterer
    // Rücksprung auf den Startpunkt einer längst beendeten Sitzung.
    try {
      delete window.__tvMcpReplay;
    } catch {}

    // Auf den gemessenen Endzustand warten, statt ihn zu behaupten.
    //
    // Zwei Bedingungen, nicht eine (live gemessen 03.08.2026): der Modus geht
    // sofort aus, die Bar-Reihe folgt später. Der erste Entwurf meldete
    // deshalb `active: false` zusammen mit dem letzten Balken der WIEDERGABE
    // (05.01.2025) -- Sekunden danach stand die Reihe wieder in der Gegenwart
    // (03.08.2026). Genau dieser Zwischenstand ist der gefährliche: er sieht
    // aus wie ein sauberes Ergebnis. Gewartet wird deshalb, bis der letzte
    // Balken den Wiedergabe-Zeitpunkt überholt hat -- das ist der Rückweg, um
    // den es beim Beenden überhaupt geht.
    const deadline = Date.now() + WAIT_TIMEOUT_MS;
    let atPastPoint = true;
    let modeActive = true;
    let barsRestored = false;
    while (Date.now() < deadline) {
      atPastPoint = readWatched(() => replay.isReplayStarted()) === true;
      modeActive = readWatched(() => replay.isReplayToolbarVisible()) === true;
      const last = lastBarEpoch();
      barsRestored =
        last !== null &&
        (before.current_date_epoch === null ||
          before.current_date_epoch === undefined ||
          last > before.current_date_epoch);
      if (!atPastPoint && !modeActive && barsRestored) {
        break;
      }
      await sleep(WAIT_INTERVAL_MS);
    }

    return {
      ok: true,
      was_active: true,
      mode_active: modeActive,
      at_past_point: atPastPoint,
      bars_restored: barsRestored,
      status_code: (() => {
        try {
          return api.activeChart().replayStatus().value();
        } catch {
          return null;
        }
      })(),
      before: before,
      last_bar_epoch: lastBarEpoch(),
      bar_count: (() => {
        try {
          return api.activeChart()._chartWidget.model().mainSeries().bars().size();
        } catch {
          return null;
        }
      })(),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
