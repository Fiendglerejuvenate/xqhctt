/*
 * Aktuelle Zahlenwerte aller sichtbaren Indikatoren
 * (`data_get_study_values`) -- aus den Roh-Objekten, NICHT aus dem
 * gerenderten Data-Window (Locale-Falle).
 *
 * `study.plots()._items` ist eine bar-index-keyed Map mit Werten
 * `[time, plot0, plot1, ...]` -- echte Floats, locale-frei (gemessen
 * 22.07.2026). Genommen wird der letzte Eintrag (juengster geladener Bar),
 * nicht das Fadenkreuz -- vermeidet die Locale-Falle strukturell, statt sie
 * nachtraeglich zu kennzeichnen.
 *
 * Ausgeblendete Studies (`visible:false`) liefern eine leere `plots()`-Map
 * (gemessen) -- das ist KEIN Fehler, wird aber nicht als leere Werteliste
 * behauptet: `visible` wird vorher geprueft, `values` bleibt bei
 * ausgeblendeten Studies `null`.
 *
 * Die Klartextnamen der Plots stehen in `metaInfo().styles`, nach `plot_id`
 * verschluesselt, je Eintrag ein `title` (gemessen 03.08.2026 auf dem
 * Testlayout, an einem eingebauten Indikator UND einem Community-Skript --
 * beide Herkuenfte tragen es). Nicht jeder Plot hat einen Eintrag: die
 * `colorer`-Plots faerben einen anderen Plot ein (`target`/`palette`) und
 * fuehren keinen eigenen Namen -- gemessen beim Relative Strength Index
 * (`plot_5`, `plot_7`, `plot_10`) und beim Community-Skript RSI Divergence
 * (`plot_1`). Fuer sie steht `null` in `plot_titles`; die Liste bleibt
 * gleich lang wie `plot_ids`, damit die Zuordnung ueber den Index nie
 * verrutscht. Die Titel sind NICHT lokalisiert (`styles[..].title` existiert
 * genau einmal und ist englisch, auch auf `de.tradingview.com` gemessen) --
 * nur die Study-Beschreibung traegt daneben ein `description_localized`.
 *
 * __STUDY_ID__ ist entweder ein sanitisiertes JS-String-Literal (Filter auf
 * eine Study) oder das Literal `null` (alle Studies).
 *
 * Als "Study" zaehlt hier dieselbe Menge wie in `chart_get_state.js`
 * (`chart.getAllStudies()`) -- NICHT jede `dataSources()`-
 * Quelle mit `metaInfo`: eingebaute Overlays (Dividends/Splits/Earnings/
 * Rolldates) tragen ebenfalls `metaInfo`, sind aber keine Indikatoren
 * (gemessen 22.07.2026: `metaInfo().isTVScript` fehlt bei ihnen, ist bei
 * echten Studies `true`).
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const studyIds = {};
    try {
      const allStudies = chart.getAllStudies();
      for (let k = 0; k < allStudies.length; k++) {
        studyIds[allStudies[k].id] = true;
      }
    } catch {}
    const sources = chart._chartWidget.model().model().dataSources();
    const filterId = __STUDY_ID__;
    const studies = [];
    for (let i = 0; i < sources.length; i++) {
      const s = sources[i];
      let sid = null;
      try {
        sid = s.id ? s.id() : null;
      } catch {
        continue;
      }
      if (!sid || !studyIds[sid]) {
        continue; // keine echte Study (Crosshair, Series, eingebaute Overlays usw.)
      }
      if (filterId && sid !== filterId) {
        continue;
      }
      const entry = {
        study_id: sid,
        visible: null,
        description: null,
        bar_time: null,
        plot_ids: null,
        plot_titles: null,
        values: null,
      };
      try {
        entry.visible = s.isVisible();
      } catch {}
      try {
        entry.description = s.metaInfo().description;
      } catch {}
      if (entry.visible === false) {
        studies.push(entry);
        continue;
      }
      try {
        const plotsMap = s.plots();
        const items = plotsMap?._items ? plotsMap._items : [];
        if (items.length > 0) {
          const last = items[items.length - 1];
          entry.bar_time = last.value[0];
          entry.values = last.value.slice(1);
          const plotDefs = s.metaInfo().plots || [];
          const styles = s.metaInfo().styles || {};
          entry.plot_ids = plotDefs.map((p) => p.id);
          // Plot ohne styles-Eintrag (colorer) bleibt null -- gleiche Laenge
          // wie plot_ids, damit der Index weiter traegt.
          entry.plot_titles = plotDefs.map((p) => {
            const style = styles[p.id];
            return style && typeof style.title === "string" ? style.title : null;
          });
        }
      } catch {}
      studies.push(entry);
    }
    return { ok: true, studies: studies };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
