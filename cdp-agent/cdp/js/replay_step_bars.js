// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Geht eine Anzahl Balken in der Wiedergabe weiter (`tv_replay_step_bars`).
 *
 * __COUNT__ ist eine positive ganze Zahl (bereits durch
 * `cdp.sanitize.require_finite()` gelaufen, Python-Seite:
 * `tools/replay_control.py`).
 *
 * Gemessen (03.08.2026, Testlayout BTCUSDT 1T):
 *   - Ein Schritt ist `doStep()`, gemessen 71/101/72 ms. Die API kennt KEINEN
 *     Anzahl-Parameter — die Anzahl entsteht hier durch die Schleife.
 *   - `doStep()` lehnt mit "Replay is finished" ab, wenn das Ende der
 *     Aufzeichnung erreicht ist. Das ist ein Abbruchgrund, kein Fehler.
 *   - WARTEPUNKT: nach dem `await` ist der neue Balken noch NICHT in `bars()`.
 *     `currentDate()` rückt sofort, die Bar-Reihe hinkt rund 400 ms nach
 *     (gemessen: direkt danach letzter Balken noch 18.01., 400 ms später
 *     19.01.). Wer nach dem Schritt sofort liest, bekommt den Vorgängerbalken
 *     — deshalb wartet jeder Schritt auf den Balken, nicht auf das Promise.
 *
 * Wirft nie durch.
 */
(async () => {
  const BAR_WAIT_MS = 3000;
  const BAR_INTERVAL_MS = 50;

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
    // Vorbedingung ist der MODUS, nicht der Wiedergabe-Punkt (gemessen
    // 03.08.2026): nach einem Sprung ans Ende steht `isReplayStarted()` auf
    // false, waehrend der Wiedergabe-Modus weiterlaeuft und die Leiste offen
    // bleibt. Wer hier auf `isReplayStarted()` prueft, verweigert die Arbeit
    // in einem Zustand, in dem die Wiedergabe sichtbar eingeschaltet ist.
    if (readWatched(() => replay.isReplayToolbarVisible()) !== true) {
      return { ok: false, reason: "replay_not_started" };
    }

    const barsHandle = () => api.activeChart()._chartWidget.model().mainSeries().bars();
    const lastBarEpoch = () => {
      try {
        const bars = barsHandle();
        const lastIndex = bars.lastIndex();
        return lastIndex === null || lastIndex === undefined ? null : bars.valueAt(lastIndex)[0];
      } catch {
        return null;
      }
    };
    const barCount = () => {
      try {
        return barsHandle().size();
      } catch {
        return null;
      }
    };

    const startEpoch = readWatched(() => replay.currentDate());
    const startBarEpoch = lastBarEpoch();

    let done = 0;
    let finished = false;
    let barLagged = 0;
    let failure = null;

    for (let i = 0; i < __COUNT__; i++) {
      const barBefore = lastBarEpoch();
      try {
        await replay.doStep();
      } catch (error) {
        // Am Ende der Aufzeichnung lehnt `doStep()` ab — die bereits
        // gegangenen Schritte bleiben gültig und werden gemeldet.
        finished = true;
        failure = String(error);
        break;
      }
      done += 1;

      // Auf den Balken warten, nicht auf das Promise.
      const deadline = Date.now() + BAR_WAIT_MS;
      let arrived = false;
      while (Date.now() < deadline) {
        const now = lastBarEpoch();
        if (now !== null && now !== barBefore) {
          arrived = true;
          break;
        }
        await sleep(BAR_INTERVAL_MS);
      }
      if (!arrived) {
        barLagged += 1;
      }
    }

    return {
      ok: true,
      requested: __COUNT__,
      steps_done: done,
      finished: finished,
      finish_detail: failure,
      bars_not_arrived: barLagged,
      start_date_epoch: startEpoch,
      start_bar_epoch: startBarEpoch,
      current_date_epoch: readWatched(() => replay.currentDate()),
      last_bar_epoch: lastBarEpoch(),
      bar_count: barCount(),
      // Laeuft das Abspielen nebenher, ruecken Balken dazu, die dieser Aufruf
      // nicht gegangen ist -- die Schrittzahl stimmt dann nicht mehr mit dem
      // Zeitsprung ueberein. Gemeldet, nicht stillschweigend angehalten.
      autoplay: readWatched(() => replay.isAutoplayStarted()),
      status_code: (() => {
        try {
          return api.activeChart().replayStatus().value();
        } catch {
          return null;
        }
      })(),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
