// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schnappschuss des Chart-Zustands fuer den Live-Zustandsschutz.
 *
 * Test-eigener Baustein, kein Bestandteil von `cdp/js/`: die hier gelesenen
 * Felder (Symbol, Aufloesung, Chart-Typ, sichtbarer Bereich, Study-Liste mit
 * `visible`) sind auf den Zustandsschutz zugeschnitten, nicht auf ein
 * kuenftiges Chart-Tool -- Stufe B wird eigene, tool-spezifische Bausteine
 * mitbringen (z. B. mit eingebautem Warten auf `wait_for_chart_ready`), die
 * hier nicht vorweggenommen werden sollen.
 *
 * Reiner Lesezugriff, keine Sanitisierung noetig. Liest Roh-Objekte (
 * `chart.symbol()`, `chart.resolution()`, `chart.chartType()`,
 * `chart.getVisibleRange()`, `dataSources()`), nie das gerenderte,
 * lokalisierte Data-Window. Die Kreuzreferenz Studie<->Sichtbarkeit folgt dem
 * Altcode-Muster (`core/chart.js:getState`): `getAllStudies()` liefert nur
 * {id, name}, die Sichtbarkeit steht auf den `dataSources()`-Objekten.
 *
 * `bar_spacing`/`right_offset` (gemessen 23.07.2026): zusaetzlich
 * zu `visible_range` (nur informativ/Diagnose) der Zoom-/Scroll-Zustand der
 * TimeScale selbst -- `chart._chartWidget.model().timeScale().barSpacing()`/
 * `.rightOffset()`. Ein roundtrip-Test (echter Zoom ueber den Produktweg
 * `chart_zoom_to_range.js`, danach Restore ueber genau diese beiden Werte)
 * traf `from` UND `to` exakt, inklusive des Leerraums rechts vom letzten
 * Balken -- der Bar-Index-Nachbau (`chart_state_restore.js`, frueher hier
 * verwendet) kann diesen Leerraum grundsaetzlich nicht treffen.
 *
 * `width`/`first_bar` (gemessen 26.07.2026): die Zeichenbreite der TimeScale
 * in Pixeln und der Bar-Index des linken Randes. Beide werden NICHT
 * wiederhergestellt -- sie sind hier, weil ohne sie der `from`-Wert nicht
 * beurteilbar ist. Gemessen: `visible_range.from` folgt aus (bar_spacing,
 * right_offset, width, baseIndex), nicht aus den beiden gesicherten Groessen
 * allein. Ein weiter herausgezoomter Ausschnitt zeigt andere Preis-Labels,
 * TradingView verbreitert daraufhin die Preisskala, und die Zeichenflaeche
 * schrumpft -- gemessen 1159 -> 1153 px bei `setBarSpacing(2)`/
 * `setRightOffset(-120)`, exakt ein Balken bei `bar_spacing=6`. Sie kehrt
 * danach nicht zurueck (auch nicht nach 3 s Ruhe, auch nicht beim Zurueck-
 * setzen des Ausschnitts). Wer `from` gegen eine Baseline prueft, rechnet die
 * Breitenaenderung heraus; die Breite selbst ist nicht setzbar.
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

    let visibleRange = null;
    try {
      visibleRange = chart.getVisibleRange();
    } catch {}

    let barSpacing = null;
    let rightOffset = null;
    let width = null;
    let firstBar = null;
    try {
      const timeScale = chart._chartWidget.model().timeScale();
      barSpacing = timeScale.barSpacing();
      rightOffset = timeScale.rightOffset();
      try {
        width = timeScale.width();
      } catch {}
      try {
        firstBar = timeScale.visibleBarsStrictRange().firstBar();
      } catch {}
    } catch {}

    return {
      ok: true,
      symbol: chart.symbol(),
      resolution: chart.resolution(),
      chart_type: chart.chartType(),
      visible_range: visibleRange,
      bar_spacing: barSpacing,
      right_offset: rightOffset,
      width: width,
      first_bar: firstBar,
      studies: studies,
    };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
