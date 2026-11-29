// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest das Alarmprotokoll -- die tatsächlich ausgelösten Alarme mit
 * Zeitpunkt (`tv_alert_list_triggered_events`), über die React-Fiber-Route des Alarm-Panels,
 * NICHT über den gerenderten DOM.
 *
 * GEMESSEN 30.07.2026: dieselbe Route wie bei der Alarmliste
 * (`alert_read_collection.js`) trägt auch das Protokoll -- ein Kopfleisten-
 * Knopf des Protokoll-Reiters führt über die `.return`-Kette des
 * `__reactFiber$`-Schlüssels zu `memoizedProps.value.viewModel`, und dort
 * liegt `log.state.events` als echtes Array. Der Weg über den DOM wird
 * deshalb nicht gebaut: die Roh-Einträge sind locale-frei und unabhängig
 * davon, wie viele Zeilen die Liste gerade rendert.
 *
 * ANKER: `[data-name="clear-log-button"]`, ersatzweise
 * `[data-name="alerts-log-actions-button"]`. Beide existieren NUR, wenn der
 * Reiter "Protokoll" aktiv ist -- die Anker der Alarmliste
 * (`alerts-settings-button` und Geschwister) tragen hier nicht. Beide
 * gemessen auch am LEEREN Protokoll vorhanden (`alerts-empty-state` im
 * DOM) -- bewusst kein Zeilen-Anker, der den Leer-Fall verlöre.
 *
 * ZEITPUNKT: `entry.date` ist eine echte `Date`-Instanz (gemessen über
 * `instanceof`, `constructor.name === "Date"`), kein String -- daraus kommt
 * ein locale-freier Unix-Zeitstempel. `entry.fireTime` ist daneben der
 * gerenderte Anzeigestring ("07:03:08"); er wird mitgegeben, aber NICHTS
 * wird aus ihm zurückgerechnet.
 *
 * SYMBOL: `entry.ticker` trägt nur den kurzen Namen ("BTCUSDT"),
 * `entry.logo.fullName` das voll qualifizierte Symbol ("BINANCE:BTCUSDT") --
 * dasselbe Format, das `tv_alert_list_definitions` liefert. Beide werden geliefert.
 *
 * FILTER: `log.state.filtersState` (symbol/resolution/types) kann Einträge
 * ausblenden. Ein gefiltertes Protokoll als vollständig zu melden wäre eine
 * falsche Erfolgsmeldung -- der Zustand wird deshalb mitgegeben, damit die
 * Python-Seite warnen kann. `isFullyLoaded` sagt, ob die Liste
 * nachlädt (Scroll-Nachladen) oder komplett ist.
 *
 * Der Eintrag trägt KEINE Rückverweis-Kennung auf den Alarm: `entry.id`
 * (gemessen "11111111111") ist die Kennung des Auslöse-Ereignisses und eine
 * andere Zahl als die `alert_id` desselben Alarms (5257918202). Eine
 * Zuordnung Protokoll-Eintrag zu Alarm ist über diese Felder NICHT möglich
 * und wird nicht behauptet.
 */
(() => {
  try {
    const anchorSelectors = [
      '[data-name="clear-log-button"]',
      '[data-name="alerts-log-actions-button"]',
    ];
    let anchor = null;
    for (const selector of anchorSelectors) {
      anchor = document.querySelector(selector);
      if (anchor) break;
    }
    if (!anchor) {
      return { ok: false, reason: "anchor_not_found" };
    }

    const fiberKey = Object.keys(anchor).find((k) => k.indexOf("__reactFiber$") === 0);
    if (!fiberKey) {
      return { ok: false, reason: "fiber_not_found" };
    }

    let current = anchor[fiberKey];
    let viewModel = null;
    for (let d = 0; d < 30 && current; d++) {
      const props = current.memoizedProps;
      if (props?.value?.viewModel) {
        viewModel = props.value.viewModel;
        break;
      }
      current = current.return;
    }
    if (!viewModel) {
      return { ok: false, reason: "viewmodel_not_found" };
    }

    const log = viewModel.log;
    if (!log?.state) {
      return { ok: false, reason: "log_not_found" };
    }
    const events = log.state.events;
    if (!Array.isArray(events)) {
      return { ok: false, reason: "events_form_unknown" };
    }

    const entries = events.map((entry) => {
      const date = entry.date;
      const isDate = date instanceof Date && !Number.isNaN(date.getTime());
      return {
        eventId: entry.id != null ? String(entry.id) : null,
        firedAt: isDate ? Math.floor(date.getTime() / 1000) : null,
        firedAtIso: isDate ? date.toISOString() : null,
        fireTimeDisplay: entry.fireTime != null ? entry.fireTime : null,
        symbol: entry.logo?.fullName ? entry.logo.fullName : null,
        ticker: entry.ticker != null ? entry.ticker : null,
        name: entry.name != null ? entry.name : null,
        message: entry.message != null ? entry.message : null,
        webhookStatus: entry.webhookStatus != null ? entry.webhookStatus : null,
      };
    });

    const filters = log.state.filtersState || {};
    return {
      ok: true,
      entries: entries,
      filters: {
        symbol: filters.symbol != null ? filters.symbol : null,
        resolution: filters.resolution != null ? filters.resolution : null,
        types: filters.types != null ? filters.types : null,
      },
      fully_loaded: log.state.isFullyLoaded === true,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
