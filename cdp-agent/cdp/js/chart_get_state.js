// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den vollstaendigen Chart-Zustand (Lese-Fundament der Tool-
 * Gruppe Chart): Symbol, Aufloesung, Chart-Typ, alle Studies mit Entity-ID
 * und `visible`-Flag -- plus drei Diagnosefelder (bar_count, symbol_resolved,
 * error_card_present), die die schreibenden Tools dieser Gruppe fuer ihre
 * eigene Vorher/Nachher-Verifikation wiederverwenden (kein zweiter Lese-
 * Baustein noetig, "Verifikations-Pattern": vorher/nachher vergleichen statt
 * Erfolg zu behaupten).
 *
 * Kein Parameter, keine Sanitisierung noetig -- reiner Lesezugriff. Liest
 * Roh-Objekte (chart.symbol(), chart.resolution(), chart.chartType(),
 * dataSources()), nie das gerenderte, lokalisierte Data-Window.
 *
 * `layout` nennt, an welches gespeicherte Layout der Chart gebunden ist
 * (id/name/url) -- die Antwort auf "arbeite ich auf dem Layout, das der
 * Nutzer meint". Ohne dieses Feld war sie nur ueber eine Kreuzreferenz
 * zwischen der Seiten-URL und `layout_list` zu bekommen; ein Aufrufer, der
 * diesen Umweg nicht geht, arbeitet unbemerkt auf dem falschen Layout.
 *
 * `symbol_resolved` = `chart.symbolExt() !== null` -- gemessen (22.07.2026):
 * ein nicht existierendes Symbol liefert `symbolExt(): null` und `bar_count: 0`,
 * waehrend `chart.symbol()` den angefragten (nutzlosen) String klaglos
 * zurueckgibt. `error_card_present` ist die DOM-Gegenprobe ueber den
 * sprachunabhaengigen `data-name="error-card"`-Knoten (data-name statt
 * Text), den TradingView bei nicht aufloesbarem Symbol einblendet.
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false };
    }
    const chart = api.activeChart();

    const visById = {};
    try {
      const sources = chart._chartWidget.model().model().dataSources();
      for (let i = 0; i < sources.length; i++) {
        try {
          const src = sources[i];
          const sid = src.id ? src.id() : null;
          if (sid && typeof src.isVisible === "function") {
            visById[sid] = src.isVisible();
          }
        } catch {}
      }
    } catch {}

    let studies = [];
    try {
      const allStudies = chart.getAllStudies();
      studies = allStudies.map((s) => ({
          id: s.id,
          name: s.name || s.title || "unknown",
          visible: Object.hasOwn(visById, s.id) ? visById[s.id] : null,
        }));
    } catch {}

    let barCount = null;
    try {
      barCount = chart._chartWidget.model().mainSeries().bars().size();
    } catch {}

    let symbolResolved = null;
    try {
      symbolResolved = chart.symbolExt() !== null && chart.symbolExt() !== undefined;
    } catch {}

    let errorCardPresent = false;
    try {
      errorCardPresent = document.querySelectorAll('[data-name="error-card"]').length > 0;
    } catch {}

    // Layout-Identitaet des gerade geladenen Charts. Quelle ist
    // dieselbe, die `layout_save_binding_state.js` schon nutzt und die dort
    // gemessen ist (24.07.2026): `_saveChartService._chartWidgetCollection
    // .metaInfo` traegt reine Getter -- `id.value()` (Cloud-ID), `uid.value()`
    // (URL-Slug) und `name.value()` (Layoutname).
    //
    // Die Feldnamen sind bewusst `id`/`name`/`url` und nicht `slug`: sie
    // decken sich damit Zeichen fuer Zeichen mit den Feldern aus
    // `layout_list_get.js` und der Rueckgabe von `layout_switch.js`. Der
    // Aufrufer kann den gelesenen Zustand ohne Uebersetzung gegen die
    // Layout-Liste halten -- genau die Verknuepfung, fuer die es das Feld gibt.
    //
    // Bleibt `null`, wenn der Chart an kein gespeichertes Layout gebunden ist
    // (ungespeicherter Chart) -- das ist eine Aussage, kein Fehler.
    let layout = null;
    try {
      const meta = api._saveChartService?._chartWidgetCollection?.metaInfo;
      if (meta) {
        layout = {
          id: meta.id ? meta.id.value() : null,
          name: meta.name ? meta.name.value() : null,
          url: meta.uid ? meta.uid.value() : null,
        };
      }
    } catch {}

    // Ob der Chart seit dem letzten Speichern
    // ungesicherte Aenderungen traegt (der "Speichern"-Hinweis neben dem
    // Layoutnamen). Gleiche Quelle wie oben bei `layout`
    // (`_saveChartService`) und dieselbe wie in
    // `cdp/js/layout_save_binding_state.js` -- dort fuer den Bindungscheck
    // vor `tv_layout_save` gemessen (24.07.2026). Eigener, hier duplizierter
    // Lesezugriff statt eines zweiten CDP-Aufrufs, damit dieser Zustandsleser
    // ein einziger Schnappschuss bleibt. Bleibt `null`, wenn `hasChanges`
    // nicht aufrufbar ist -- das darf diesen Zustandsleser nicht kippen.
    //
    // Gilt fuer den CHART, nicht fuer den Pine-Editor -- dafuer gibt es einen
    // eigenen, davon unabhaengigen Zustand (`pine_editor_binding_state.js`,
    // sichtbar ueber `tv_system_get_object_inventory`).
    let hasChanges = null;
    try {
      const scs = api._saveChartService;
      hasChanges = typeof scs?.hasChanges === "function" ? scs.hasChanges() : null;
    } catch {}

    // Zustand der Balkenwiedergabe. Ohne dieses Feld ist von aussen
    // NICHT erkennbar, dass alle Datentools gerade Vergangenheitswerte liefern
    // -- gemessen am 03.08.2026 blieb `bar_count` beim Start der Wiedergabe
    // unveraendert (1072 vorher wie nachher), nur der letzte Balken sprang von
    // 03.08.2026 auf 05.01.2025 zurueck. Wer den Zustand aus der Balkenzahl
    // ableiten will, misst nichts.
    //
    // `replay_status`: 0 = aus, 2 = laeuft, 3 = pausiert.
    // `replay_date`: Wiedergabe-Zeitpunkt in SEKUNDEN (die Wiedergabe-API
    // liefert Sekunden, waehrend sie beim Setzen Millisekunden nimmt -- die
    // Umrechnung liegt in `tools/replay_common.py`, nicht hier).
    let replayStatus = null;
    let replayDate = null;
    let replayModeActive = null;
    let replayAtPastPoint = null;
    try {
      replayStatus = chart.replayStatus().value();
      const replay = api._replayApi;
      if (replay) {
        const current = replay.currentDate();
        replayDate = current && typeof current.value === "function" ? current.value() : current;
        // Zwei Zustaende, die nicht dasselbe sind (gemessen 03.08.2026): der
        // Wiedergabe-MODUS bleibt nach einem Sprung ans Ende eingeschaltet,
        // waehrend die Wiedergabe nicht mehr in der Vergangenheit steht. Nur
        // das zweite bedeutet, dass die Datentools Vergangenheitswerte liefern.
        replayModeActive = replay.isReplayToolbarVisible().value();
        replayAtPastPoint = replay.isReplayStarted().value();
      }
    } catch {}

    return {
      ok: true,
      symbol: chart.symbol(),
      resolution: chart.resolution(),
      chart_type: chart.chartType(),
      studies: studies,
      bar_count: barCount,
      symbol_resolved: symbolResolved,
      error_card_present: errorCardPresent,
      layout: layout,
      has_changes: hasChanges,
      replay_active: replayAtPastPoint === true,
      replay_mode_active: replayModeActive === true,
      replay_status: replayStatus,
      replay_date: replayDate,
    };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
