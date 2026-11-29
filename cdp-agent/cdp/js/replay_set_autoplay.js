// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schaltet das selbständige Abspielen der Wiedergabe ein oder aus und setzt
 * die Geschwindigkeit (`tv_replay_set_autoplay`).
 *
 * __RUNNING__ ist `true`, `false` oder `null` (Zustand nicht ändern),
 * __DELAY_MS__ eine Zahl aus der zulässigen Stufenliste oder `null`.
 * Beide sind auf der Python-Seite geprüft (`tools/replay_control.py`).
 *
 * Gemessen (03.08.2026, Testlayout BTCUSDT 1T):
 *   - `toggleAutoplay()` kennt nur Umschalten, kein An/Aus. Der Zielzustand
 *     wird deshalb hier gegen `isAutoplayStarted()` geprüft und nur bei
 *     Abweichung geschaltet -- sonst würde ein zweiter Aufruf mit demselben
 *     Wunsch das Gegenteil bewirken.
 *   - `changeAutoplayDelay(ms)` nimmt nur die neun Stufen aus
 *     `autoplayDelaySpeeds()`: 100/143/200/300/1000/2000/3000/5000/10000.
 *     Kleiner Wert = schnell (100 ms = 10x), 1000 ms = 1x.
 *   - Die Geschwindigkeit lässt sich auch bei stehender Wiedergabe setzen.
 *   - `replayStatus()` steht während des Laufs auf 2, pausiert auf 3.
 *
 * Wirft nie durch.
 */
(async () => {
  const SETTLE_TIMEOUT_MS = 4000;
  const SETTLE_INTERVAL_MS = 50;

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
    // Hier gelten BEIDE Vorbedingungen, und sie sagen Verschiedenes:
    //
    //   Modus aus            -> es gibt keine Wiedergabe zu steuern.
    //   Modus an, aber am    -> `toggleAutoplay()` wirft "Assertion failed:
    //   Ende der Aufzeichnung   Replay is not started" (live gemessen
    //                            03.08.2026). Abzuspielen gibt es in der
    //                            Gegenwart nichts.
    //
    // Anders als bei den Navigations-Tools reicht der Modus allein deshalb
    // nicht. Der zweite Fall bekommt einen eigenen Grund, damit der Aufrufer
    // weiss, dass ein Ruecksprung hilft -- und keine Ausnahme aus der Seite
    // durchgereicht wird.
    if (readWatched(() => replay.isReplayToolbarVisible()) !== true) {
      return { ok: false, reason: "replay_not_started" };
    }
    if (readWatched(() => replay.isReplayStarted()) !== true) {
      return { ok: false, reason: "replay_at_end" };
    }

    const before = {
      running: readWatched(() => replay.isAutoplayStarted()),
      delay_ms: readWatched(() => replay.autoplayDelay()),
    };

    // Geschwindigkeit zuerst: wer gleichzeitig startet und beschleunigt, soll
    // nicht erst eine Runde in der alten Geschwindigkeit laufen.
    const delay = __DELAY_MS__;
    let delayChanged = false;
    if (delay !== null && delay !== before.delay_ms) {
      replay.changeAutoplayDelay(delay);
      delayChanged = true;
    }

    const wanted = __RUNNING__;
    let toggled = false;
    if (wanted !== null && wanted !== before.running) {
      replay.toggleAutoplay();
      toggled = true;
      // Auf den Zielzustand warten, nicht eine feste Zeit absitzen. Eine erste
      // Fassung wartete pauschal 400 ms und meldete daraufhin sporadisch
      // `autoplay_state_not_reached`, obwohl das Umschalten griff -- es war nur
      // noch nicht durch, als gemessen wurde (live erlebt 03.08.2026 beim
      // Anhalten aus einem laufenden 5x-Lauf).
      const deadline = Date.now() + SETTLE_TIMEOUT_MS;
      while (Date.now() < deadline) {
        if (readWatched(() => replay.isAutoplayStarted()) === wanted) {
          break;
        }
        await sleep(SETTLE_INTERVAL_MS);
      }
    }

    return {
      ok: true,
      before: before,
      running: readWatched(() => replay.isAutoplayStarted()),
      delay_ms: readWatched(() => replay.autoplayDelay()),
      toggled: toggled,
      delay_changed: delayChanged,
      status_code: (() => {
        try {
          return api.activeChart().replayStatus().value();
        } catch {
          return null;
        }
      })(),
      current_date_epoch: readWatched(() => replay.currentDate()),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
