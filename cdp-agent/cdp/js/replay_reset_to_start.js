// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Setzt die Wiedergabe auf ihren Startpunkt zurück (`tv_replay_reset_to_start`).
 *
 * Kein Parameter -- der Startpunkt kommt aus der Wiedergabe selbst.
 *
 * Gemessen (03.08.2026, Testlayout BTCUSDT 1T): TradingView führt den GEWÄHLTEN
 * Startpunkt getrennt vom aktuellen Stand. Nach drei Schritten stand
 * `getReplaySelectedDate()` unverändert auf dem 05.01., während `currentDate()`
 * schon den 08.01. zeigte. Der Rücksprung braucht deshalb kein gemerktes Datum
 * von außen: er setzt wieder auf den Punkt, den die Wiedergabe selbst als
 * Startpunkt führt.
 *
 * `selectDate()` nimmt Millisekunden, `getReplaySelectedDate()` liefert
 * Sekunden -- die Umrechnung steht hier, weil beide Werte hier
 * aufeinandertreffen.
 *
 * Ein laufendes Abspielen wird NICHT angehalten: wer anhalten will, sagt das
 * über `tv_replay_set_autoplay`. Gemeldet wird es.
 *
 * Wirft nie durch.
 */
(async () => {
  const WAIT_TIMEOUT_MS = 8000;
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
    // Vorbedingung ist der MODUS, nicht der Wiedergabe-Punkt (gemessen
    // 03.08.2026): nach einem Sprung ans Ende steht `isReplayStarted()` auf
    // false, waehrend der Wiedergabe-Modus weiterlaeuft und die Leiste offen
    // bleibt. Wer hier auf `isReplayStarted()` prueft, verweigert die Arbeit
    // in einem Zustand, in dem die Wiedergabe sichtbar eingeschaltet ist.
    if (readWatched(() => replay.isReplayToolbarVisible()) !== true) {
      return { ok: false, reason: "replay_not_started" };
    }

    // Zwei Quellen für den Startpunkt, in dieser Reihenfolge:
    //
    //   1. TradingViews eigener `getReplaySelectedDate()` -- solange die
    //      Wiedergabe auf einem Punkt in der Vergangenheit steht, ist er da.
    //   2. Der von `tv_replay_start` in der Seite hinterlegte Merker.
    //
    // Die zweite Quelle gibt es, weil TradingView den eigenen Startpunkt beim
    // Sprung ans Ende verwirft (gemessen 03.08.2026: danach
    // `getReplaySelectedDate()` null). Ohne den Merker waere "zurück zum
    // Anfang" aus genau dem Zustand heraus unmöglich, in dem man ihn am
    // ehesten braucht -- nach einem Durchlauf.
    const ownStart = readWatched(() => replay.getReplaySelectedDate());
    const remembered =
      window.__tvMcpReplay && typeof window.__tvMcpReplay.startEpoch === "number"
        ? window.__tvMcpReplay.startEpoch
        : null;
    const startEpoch = typeof ownStart === "number" ? ownStart : remembered;
    const startSource = typeof ownStart === "number" ? "tradingview" : (remembered !== null ? "gemerkt" : null);

    const before = {
      current_date_epoch: readWatched(() => replay.currentDate()),
      autoplay: readWatched(() => replay.isAutoplayStarted()),
    };

    if (typeof startEpoch !== "number") {
      // Weder TradingView noch der Merker kennen einen Startpunkt (z. B. nach
      // einem Neuladen der Seite). Das ist eine Aussage, kein Fehlschlag der
      // Mechanik -- geraten wird nicht.
      return { ok: false, reason: "no_start_point", before: before };
    }

    // Eine Sekunde aufschlagen -- und zwar nicht aus Vorsicht, sondern gegen
    // eine gemessene Drift (03.08.2026):
    //
    //   selectDate(startEpoch * 1000) dreimal hintereinander ergab
    //   1735689598 -> 1735689597 -> 1735689596.
    //
    // TradingView rundet auf volle Sekunden ab (`1e3*Math.floor(e/1e3)`) und
    // rastet dann auf den Balken, der VOR dem Zeitpunkt endet. Liegt der
    // Zeitpunkt exakt auf einem Bar-Ende -- und genau da liegt ein Startpunkt
    // immer -- rutscht er dabei jedes Mal eine Sekunde zurueck. Der gemerkte
    // Startpunkt wandert mit, sodass jeder weitere Ruecksprung erneut
    // verschiebt. Nach genuegend Ruecksprungen waere man einen ganzen Balken
    // daneben.
    //
    // Mit `+ 1` rastet die Wahl auf denselben Balken zurueck und der
    // Startpunkt bleibt stehen (dreimal hintereinander gemessen: unveraendert
    // 1735689596).
    // Den benutzten Startpunkt (nach)merken. Wichtig für den Fall, dass der
    // Nutzer den Startpunkt über die Oberfläche gesetzt hat: dann kennt ihn nur
    // TradingView, und nach dem nächsten Sprung ans Ende wäre er verloren.
    try {
      window.__tvMcpReplay = { startEpoch: startEpoch };
    } catch {}

    try {
      await replay.selectDate((startEpoch + 1) * 1000);
    } catch (error) {
      return { ok: false, reason: "select_date_failed", error: String(error), before: before };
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

    // Auf den zurückgesetzten Stand warten, nicht auf den Befehl.
    // "Angekommen" heisst: der Zeitpunkt steht wieder auf dem Startpunkt und
    // die Bar-Reihe endet nicht dahinter. Auf Sekundengleichheit wird bewusst
    // NICHT geprueft -- das Einrasten auf das Bar-Ende kann den Wert um eine
    // Sekunde verschieben (siehe oben), und daran darf die Bestaetigung eines
    // korrekt ausgefuehrten Ruecksprungs nicht scheitern.
    const TOLERANCE_SECONDS = 2;
    const deadline = Date.now() + WAIT_TIMEOUT_MS;
    let currentEpoch = null;
    let arrived = false;
    while (Date.now() < deadline) {
      currentEpoch = readWatched(() => replay.currentDate());
      const last = lastBarEpoch();
      if (
        typeof currentEpoch === "number" &&
        Math.abs(currentEpoch - startEpoch) <= TOLERANCE_SECONDS &&
        last !== null &&
        last <= startEpoch
      ) {
        arrived = true;
        break;
      }
      await sleep(WAIT_INTERVAL_MS);
    }

    return {
      ok: true,
      before: before,
      start_date_epoch: startEpoch,
      start_source: startSource,
      current_date_epoch: currentEpoch,
      arrived: arrived,
      last_bar_epoch: lastBarEpoch(),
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
