/*
 * Stellt einen zuvor mit chart_state_snapshot.js gesicherten Zustand wieder her
 * (Zustandsschutz-Fixture). NICHT Teil eines Tools -- die
 * Wiederherstellung gehoert in den Test, nicht ins Produkt (Notizen:
 * "der Test raeumt auf, der Launcher nicht"). Test-eigener Baustein
 * aus demselben Grund wie `chart_state_snapshot.js` (s. dort).
 *
 * __STATE__ ist ueber `json.dumps(..., ensure_ascii=True)` bereits ein
 * fertiges JS-Objekt-Literal (Python-Seite: `chart_state_guard.py`) -- kein
 * weiterer Platzhalter, kein zusaetzliches Escaping noetig.
 *
 * Reihenfolge bewusst: Symbol zuerst (ein Symbolwechsel kann Studies/Range
 * beeinflussen), danach Aufloesung, Chart-Typ, dann neu hinzugekommene
 * Studies entfernen (die Fixture selbst raeumte bisher
 * nur Sichtbarkeit auf, keine waehrend des Tests NEU angelegten Studies --
 * chirurgisch hier ergaenzt statt in jedem Indikator-Live-Test einzeln
 * nachgebaut, damit jeder kuenftige Test, der eine Studie anlegt, automatisch
 * geschuetzt ist), zuletzt Study-Sichtbarkeit und sichtbarer Bereich -- damit
 * ein spaeterer Schritt einen frueheren nicht wieder verwirft.
 *
 * Sichtbarer Bereich ueber barSpacing/rightOffset (gemessen
 * 23.07.2026, loest den fruehreren Bar-Index-Nachbau ab): `chart.
 * setVisibleRange()` selbst wirft in dieser TradingView-Version "Not
 * implemented" (gemessen). Der Bar-Index-Nachbau (Zeitstempel je
 * geladenem Bar durchsuchen, `timeScale.zoomToBarsRange(fromIdx, toIdx)`) traf
 * `from`/`to` nur naeherungsweise -- er kann den Leerraum rechts vom letzten
 * geladenen Balken grundsaetzlich nicht treffen, gemessene Drift
 * eines vollen Live-Laufs: `from` um ~3 Tage, `to` unveraendert. Stattdessen
 * werden `timeScale.setBarSpacing()`/`.setRightOffset()` direkt auf die beim
 * Snapshot gelesenen Werte gesetzt -- diese beiden Groessen sind der
 * vollstaendige STELLBARE Ausschnittszustand (Zoomstufe + Scroll-Position
 * relativ zum letzten Balken), unabhaengig von Bar-Zeitstempeln. Live-
 * Rundreisen (echter Zoom ueber den Produktweg `chart_zoom_to_range.js`,
 * danach Restore ueber genau diese beiden Werte) trafen `from` UND `to` exakt,
 * inklusive des rechten Leerraums.
 *
 * KORREKTUR 26.07.2026 (gemessen): hier stand, die beiden Groessen bestimmten
 * den sichtbaren Ausschnitt "vollstaendig". Das stimmt nicht -- es gibt eine
 * dritte Groesse, die `visible_range.from` mitbestimmt und sich nicht setzen
 * laesst: die Zeichenbreite `timeScale.width()`. Ein weit herausgezoomter
 * Ausschnitt zeigt andere Preis-Labels, TradingView verbreitert daraufhin die
 * Preisskala, und die Zeichenflaeche schrumpft -- gemessen 1159 -> 1153 px,
 * exakt ein Balken bei `bar_spacing=6`. Nach dem Restore sind `bar_spacing`,
 * `right_offset` und `to` bitgleich, `from` aber um genau diesen einen Balken
 * verschoben, und die Breite kehrt nicht zurueck. Beides zugleich ist nicht
 * erreichbar: waehlte man `right_offset` so, dass `from` passt, laege der
 * Leerraum rechts daneben. Der Restore stellt deshalb weiterhin die stellbaren
 * Groessen her; wer `from` gegen eine Baseline prueft, rechnet die
 * Breitenaenderung heraus (s. `chart_state_snapshot.js`, Feld `width`).
 *
 * Wirft nie: jeder Teilschritt ist einzeln abgesichert, ein fehlgeschlagener
 * Teilschritt bricht die anderen nicht ab -- der Aufrufer bekommt zurueck,
 * was tatsaechlich gelang (`applied`).
 */
(() => {
  const state = __STATE__;
  const applied = {
    symbol: false,
    resolution: false,
    chart_type: false,
    studies: [],
    extra_studies_removed: [],
    visible_range: false,
  };
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, applied: applied };
    }
    const chart = api.activeChart();

    try {
      if (state.symbol && chart.symbol() !== state.symbol) {
        chart.setSymbol(state.symbol, {});
      }
      applied.symbol = true;
    } catch {}

    try {
      if (state.resolution && chart.resolution() !== state.resolution) {
        chart.setResolution(state.resolution, {});
      }
      applied.resolution = true;
    } catch {}

    try {
      if (
        state.chart_type !== null &&
        state.chart_type !== undefined &&
        chart.chartType() !== state.chart_type
      ) {
        chart.setChartType(state.chart_type);
      }
      applied.chart_type = true;
    } catch {}

    try {
      const wantedIds = {};
      for (let w = 0; w < (state.studies || []).length; w++) {
        wantedIds[state.studies[w].id] = true;
      }
      const currentStudies = chart.getAllStudies();
      for (let e = 0; e < currentStudies.length; e++) {
        const currentId = currentStudies[e].id;
        if (!wantedIds[currentId]) {
          try {
            chart.removeEntity(currentId);
            applied.extra_studies_removed.push(currentId);
          } catch {}
        }
      }
    } catch {}

    try {
      for (let i = 0; i < (state.studies || []).length; i++) {
        const wanted = state.studies[i];
        try {
          const study = chart.getStudyById(wanted.id);
          if (study && wanted.visible !== null && typeof study.setVisible === "function") {
            if (study.isVisible() !== wanted.visible) {
              study.setVisible(wanted.visible);
            }
          }
          applied.studies.push(wanted.id);
        } catch {}
      }
    } catch {}

    try {
      if (typeof state.bar_spacing === "number" && typeof state.right_offset === "number") {
        const timeScale = chart._chartWidget.model().timeScale();
        if (timeScale.barSpacing() !== state.bar_spacing) {
          timeScale.setBarSpacing(state.bar_spacing);
        }
        if (timeScale.rightOffset() !== state.right_offset) {
          timeScale.setRightOffset(state.right_offset);
        }
      }
      applied.visible_range = true;
    } catch {}

    return { ok: true, applied: applied };
  } catch (error) {
    return { ok: false, applied: applied, error: String(error) };
  }
})();
