// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Springt ans Ende der Aufzeichnung und bleibt im Wiedergabe-Modus
 * (`tv_replay_jump_to_end`).
 *
 * Kein Parameter.
 *
 * ZWEI ZUSTÄNDE, DIE NICHT DASSELBE SIND -- gemessen am 03.08.2026, nachdem
 * eine erste Fassung sie verwechselt hatte:
 *
 *   `isReplayToolbarVisible()` (intern `isReplayModeEnabled()`)
 *       Der Wiedergabe-MODUS ist eingeschaltet. Er bleibt es auch nach dem
 *       Sprung ans Ende; aus geht er erst über den Wiedergabe-Knopf oben oder
 *       `stopReplay()`.
 *   `isReplayStarted()`
 *       Die Wiedergabe steht auf einem Zeitpunkt VOR der Gegenwart. Das wird
 *       beim Sprung ans Ende false -- der Zeitpunkt ist dann die Gegenwart.
 *
 * Gegenprobe über die Oberfläche (der Endsprung-Knopf der Leiste, geklickt wie
 * ein Nutzer): danach `isReplayToolbarVisible()` true, `isReplayStarted()`
 * false, `replayStatus()` 0, Leiste weiter sichtbar. Der Knopf tut also
 * dasselbe wie `goToRealtime()` -- die erste Fassung las nur den falschen der
 * beiden Werte und meldete daraufhin ein Ende, das nicht stattgefunden hatte.
 *
 * Der Unterschied zu `tv_replay_stop` ist damit klar: dieses Tool bleibt im
 * Modus, jenes verlässt ihn.
 *
 * `goToRealtime()` liefert kein Promise (gemessen: `goToRealtime(){this._
 * replayUIController.goToRealtime()}`) -- gewartet wird deshalb auf den
 * gemessenen Stand, nicht auf einen Rückgabewert.
 *
 * Wirft nie durch.
 */
(async () => {
  const WAIT_TIMEOUT_MS = 10000;
  const WAIT_INTERVAL_MS = 100;
  const STABLE_ROUNDS = 3;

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
      current_date_epoch: readWatched(() => replay.currentDate()),
      last_bar_epoch: lastBarEpoch(),
      autoplay: readWatched(() => replay.isAutoplayStarted()),
    };

    try {
      replay.goToRealtime();
    } catch (error) {
      return { ok: false, reason: "jump_failed", error: String(error), before: before };
    }

    // Das Vorspulen laeuft ueber viele Balken -- gewartet wird, bis der Stand
    // stehen bleibt (dreimal derselbe Wert), nicht auf eine feste Zeit.
    const deadline = Date.now() + WAIT_TIMEOUT_MS;
    let stable = 0;
    let lastSeen = null;
    let currentEpoch = null;
    while (Date.now() < deadline) {
      currentEpoch = readWatched(() => replay.currentDate());
      const seen = `${currentEpoch}|${lastBarEpoch()}`;
      if (seen === lastSeen) {
        stable += 1;
        if (stable >= STABLE_ROUNDS) {
          break;
        }
      } else {
        stable = 0;
        lastSeen = seen;
      }
      await sleep(WAIT_INTERVAL_MS);
    }

    return {
      ok: true,
      before: before,
      current_date_epoch: currentEpoch,
      last_bar_epoch: lastBarEpoch(),
      settled: stable >= STABLE_ROUNDS,
      // Beide Zustaende getrennt (siehe Kopf): der Modus bleibt an, der
      // Wiedergabe-Punkt ist keiner mehr.
      mode_active: readWatched(() => replay.isReplayToolbarVisible()),
      at_past_point: readWatched(() => replay.isReplayStarted()),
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
