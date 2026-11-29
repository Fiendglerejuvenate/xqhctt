// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Startet die Balkenwiedergabe an einem Zeitpunkt (`tv_replay_start`).
 *
 * __START_MS__ ist entweder ein Zeitpunkt in MILLISEKUNDEN (bereits durch
 * `cdp.sanitize.require_finite()` gelaufen, Python-Seite:
 * `tools/replay_control.py`) oder das Literal `null` — dann wird der früheste
 * verfügbare Zeitpunkt genommen.
 *
 * Gemessen (03.08.2026, Testlayout BTCUSDT 1T):
 *   - `selectDate(ms)` schaltet den Wiedergabe-Modus SELBST ein, wenn er aus
 *     ist (`isReplayModeEnabled() || enableReplayMode(false)`). Der Klick auf
 *     den Wiedergabe-Knopf und das Setzen der blauen Startlinie entfallen
 *     dadurch vollständig — gemessen 207 ms für den ganzen Vorgang.
 *   - `selectDate` nimmt Millisekunden, alle Rückgaben stehen in Sekunden.
 *   - TradingView rastet auf den Balken ein, der VOR dem Zeitpunkt endet:
 *     übergeben 06.01.2025 00:00 UTC, gelandet auf 05.01. 23:59:59.
 *   - Existiert eine gespeicherte Sitzung, kann der Dialog
 *     `continue_replay_warning` dazwischenkommen. Sein "Fortfahren"
 *     (`button[name="ok"]`) setzt auf den GESPEICHERTEN Startpunkt zurück und
 *     würde den angeforderten Zeitpunkt überschreiben — deshalb drückt dieser
 *     Baustein "Neu starten" (`button[name="start_new"]`) und meldet es.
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

  const findSavedSessionDialog = () =>
    document.querySelector('[data-qa-id~="continue_replay_warning"]');

  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const replay = api._replayApi;
    if (!replay) {
      return { ok: false, reason: "no_replay_api" };
    }
    if (readWatched(() => replay.isReplayAvailable()) === false) {
      return { ok: false, reason: "replay_not_available" };
    }

    const before = {
      mode_active: readWatched(() => replay.isReplayToolbarVisible()),
      at_past_point: readWatched(() => replay.isReplayStarted()),
      current_date_epoch: readWatched(() => replay.currentDate()),
    };

    const requested = __START_MS__;
    try {
      if (requested === null) {
        await replay.selectFirstAvailableDate();
      } else {
        await replay.selectDate(requested);
      }
    } catch (error) {
      return { ok: false, reason: "select_date_failed", error: String(error), before: before };
    }

    // Der Dialog kann erst nach dem Umschalten erscheinen — deshalb wird er
    // innerhalb der Warteschleife geprüft, nicht einmal davor.
    let savedSessionDiscarded = false;
    const deadline = Date.now() + WAIT_TIMEOUT_MS;
    let active = false;
    let currentEpoch = null;

    while (Date.now() < deadline) {
      const dialog = findSavedSessionDialog();
      if (dialog) {
        const startNew = dialog.querySelector('button[name="start_new"]');
        if (startNew) {
          startNew.click();
          savedSessionDiscarded = true;
          await sleep(500);
          continue;
        }
      }
      active = readWatched(() => replay.isReplayStarted()) === true;
      currentEpoch = readWatched(() => replay.currentDate());
      if (active && typeof currentEpoch === "number") {
        break;
      }
      await sleep(WAIT_INTERVAL_MS);
    }

    // Zweiter Wartepunkt, live gemessen (03.08.2026): der Zustand ist
    // eingetreten, die Bar-Reihe aber noch nicht. Nach einem Start, der den
    // Dialog der gespeicherten Sitzung wegdrücken musste, meldete der Baustein
    // `bar_count: 0` und keinen letzten Balken -- die Reihe wurde da gerade neu
    // geladen. Wer sofort danach `tv_data_get_ohlcv` ruft, liest ins Leere.
    // Fertig ist die Reihe, wenn sie Balken hat UND ihr letzter Balken nicht
    // mehr hinter dem Wiedergabe-Zeitpunkt liegt.
    const readBars = () => {
      try {
        const bars = api.activeChart()._chartWidget.model().mainSeries().bars();
        const lastIndex = bars.lastIndex();
        return {
          count: bars.size(),
          last: lastIndex === null || lastIndex === undefined ? null : bars.valueAt(lastIndex)[0],
        };
      } catch {
        return { count: null, last: null };
      }
    };

    let bars = readBars();
    let barsReady = false;
    const barDeadline = Date.now() + WAIT_TIMEOUT_MS;
    while (Date.now() < barDeadline) {
      bars = readBars();
      if (bars.count && bars.last !== null && (currentEpoch === null || bars.last <= currentEpoch)) {
        barsReady = true;
        break;
      }
      await sleep(WAIT_INTERVAL_MS);
    }
    const barCount = bars.count;
    const lastBarEpoch = bars.last;

    // Den Startpunkt merken -- IN DER SEITE, nicht im Python-Prozess.
    //
    // Grund (gemessen 03.08.2026): nach einem Sprung ans Ende verwirft
    // TradingView seinen eigenen Startpunkt, `getReplaySelectedDate()` liefert
    // dann `null`. `tv_replay_reset_to_start` haette von dort nichts mehr, wohin
    // es zurueckspringen koennte.
    //
    // Warum die Seite und nicht ein Modul-globaler Merker wie in
    // `tools/tab_state.py`: bei der CLI ist JEDER Aufruf ein eigener Prozess --
    // ein Python-Merker waere zwischen `tv_replay_start` und
    // `tv_replay_reset_to_start` bereits wieder weg, waehrend er im
    // MCP-Server-Prozess ueberlebt haette. Derselbe Merker muss ueber beide
    // Zugaenge gleich funktionieren. Er gehoert ohnehin zum Chart-Zustand, nicht
    // zum Werkzeug.
    //
    // Grenze, ausdruecklich: ein Neuladen der Seite loescht ihn. Dann faellt
    // `tv_replay_reset_to_start` auf TradingViews eigenen Startpunkt zurueck --
    // und wenn auch der fehlt, meldet es `no_start_point` statt zu raten.
    try {
      const selected = readWatched(() => replay.getReplaySelectedDate());
      const remembered = typeof selected === "number" ? selected : currentEpoch;
      if (typeof remembered === "number") {
        window.__tvMcpReplay = { startEpoch: remembered };
      }
    } catch {}

    // Den Startpunkt in die Bildmitte ruecken.
    //
    // `tv_chart_scroll_to_date` kann das nicht und soll es auch nicht koennen:
    // es zoomt ueber Bar-Indizes (`zoomToBarsRange`), und rechts vom
    // Wiedergabe-Punkt gibt es noch keinen Balken -- der Punkt landet dort
    // zwangslaeufig am rechten Rand (gemessen 03.08.2026: angefragt 01.01.2025,
    // sichtbarer Bereich endete auf genau diesem Balken).
    //
    // Der Weg ist der Rechts-Versatz: leerer Raum HINTER dem letzten Balken,
    // gemessen in Balkenbreiten. Die Haelfte der sichtbaren Balken stellt den
    // Punkt in die Mitte und laesst rechts Platz fuer die kommenden Kerzen.
    // Der Zoom bleibt unangetastet -- verschoben wird nur die Ansicht.
    //
    // TradingView klemmt den Wert an `maxRightOffset` (haengt an Chartbreite
    // und Balkenabstand). Gemeldet wird deshalb der Wert NACH dem Setzen, nicht
    // der angeforderte.
    let rightOffset = null;
    let visibleBars = null;
    let viewCentered = false;
    try {
      const timeScale = api.activeChart()._chartWidget.model().timeScale();
      const strictRange = timeScale.visibleBarsStrictRange();
      if (strictRange) {
        visibleBars = strictRange.lastBar() - strictRange.firstBar();
        if (visibleBars > 0) {
          timeScale.setRightOffset(Math.round(visibleBars / 2));
          rightOffset = timeScale.rightOffset();
          viewCentered = rightOffset > 0;
        }
      }
    } catch {}

    return {
      ok: true,
      before: before,
      requested_ms: requested,
      // Nach dem Start gilt beides: der Modus ist an UND die Wiedergabe steht
      // auf einem Zeitpunkt in der Vergangenheit. Getrennt gemeldet, weil das
      // nach einem Sprung ans Ende auseinanderfaellt.
      mode_active: readWatched(() => replay.isReplayToolbarVisible()),
      at_past_point: active,
      status_code: (() => {
        try {
          return api.activeChart().replayStatus().value();
        } catch {
          return null;
        }
      })(),
      current_date_epoch: currentEpoch,
      selected_date_epoch: readWatched(() => replay.getReplaySelectedDate()),
      earliest_date_epoch: readWatched(() => replay.getReplayDepth()),
      bar_count: barCount,
      last_bar_epoch: lastBarEpoch,
      bars_ready: barsReady,
      right_offset: rightOffset,
      visible_bars: visibleBars,
      view_centered: viewCentered,
      autoplay: readWatched(() => replay.isAutoplayStarted()),
      saved_session_discarded: savedSessionDiscarded,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
