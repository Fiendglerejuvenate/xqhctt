/*
 * Liest Pine-Zeichnungen (Lines/Boxes/Labels/Tabellen) ueber die Objekt-API
 * (`tools/data_pine_graphics.py`) -- kein
 * DOM-Scraping. Gemeinsamer Baustein fuer alle vier `data_get_pine_*`-Tools;
 * Python formt daraus die vier unterschiedlichen Ausgabe-Formen (Dedup,
 * Sortierung, `max_labels`, Tabellen-Zeilen).
 *
 * Gemessen 23.07.2026 (`Smart Money Concepts [LuxAlgo]`, eigens kompiliertes
 * Testskript mit `line.new()`/`box.new()`/`label.new()`/`table.new()`):
 *
 *   study._graphics MUSS aus `model().model().dataSources()` kommen, NICHT
 *   aus `getStudyById()` -- das hat kein `_graphics` (bereits frueher
 *   belegt).
 *
 *   `_primitivesCollection.dwglines.get('lines').get(false)._primitivesDataById`
 *   -- Map<id, {id,x1,y1,x2,y2,ex,st,ci,w}> (Lines).
 *   `_primitivesCollection.dwgboxes.get('boxes').get(false)._primitivesDataById`
 *   -- Map<id, {id,x1,x2,y1,y2,c,bc,ex,st,w,t,ts,tc,tva,tha,tw}> (Boxes).
 *   `_primitivesCollection.dwglabels.get('labels').get(false)._primitivesDataById`
 *   -- Map<id, {id,x,y,yl,t,st,ci,tci,sz,ta,tt}> (Labels).
 *   `_primitivesCollection.dwgtables.get('tables').get(false)._primitivesDataById`
 *   -- Map<id, {id,pos,rows,cols,...}> (Tabellen-CONTAINER, keine Zellen).
 *   `_primitivesCollection.dwgtablecells.get('tableCells')._primitivesDataById`
 *   -- Map<id, {id,tid,col,row,t,...}> (Tabellen-ZELLEN, `tid` verweist auf
 *   die `id` des Tabellen-Containers oben) -- ANDERE Struktur-Tiefe als die
 *   drei anderen Typen: KEIN `.get(false)`-Zwischenschritt, `_primitivesDataById`
 *   haengt direkt am `tableCells`-Objekt (gemessen, nicht symmetrisch zu
 *   dwglines/dwgboxes/dwglabels -- `dwgtablecells` ist eine eigene Sammlung,
 *   nicht zu verwechseln mit `dwgtables`).
 *
 *   Ausgeblendete Studies (`visible:false`) zeichnen nichts -- die
 *   Graphics-Sammlungen werden fuer sie erst gar nicht gelesen, `visible`
 *   steht trotzdem im Ergebnis, alle vier Arrays bleiben leer.
 *
 * Der Study-Filter-Parameter ist entweder ein sanitisiertes JS-String-Literal
 * (Filter auf eine Study, Entity-ID aus `chart_get_state`) oder das Literal
 * `null`.
 *
 * Wie `chart_study_values_get.js`: als "Study" zaehlt nur, was
 * `chart.getAllStudies()` fuehrt -- eingebaute Overlays (Dividends/Splits/...)
 * tragen `metaInfo` ebenfalls, sind aber keine Pine-Skripte.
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

    function entriesFromById(byId) {
      const out = [];
      if (!byId) return out;
      if (byId instanceof Map) {
        byId.forEach((v) => {
          out.push(v);
        });
      } else {
        Object.keys(byId).forEach((key) => {
          out.push(byId[key]);
        });
      }
      return out;
    }

    function collect(pc, collectionName, mapKey, direct) {
      try {
        const outer = pc[collectionName];
        if (!outer) return [];
        const target = outer.get(mapKey);
        if (!target) return [];
        let byId;
        if (direct) {
          byId = target._primitivesDataById;
        } else {
          const leaf = target.get ? target.get(false) : null;
          byId = leaf ? leaf._primitivesDataById : null;
        }
        return entriesFromById(byId);
      } catch {
        return [];
      }
    }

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
      if (!sid || !studyIds[sid]) continue;
      if (filterId && sid !== filterId) continue;

      let description = null;
      try {
        description = s.metaInfo().description;
      } catch {}
      let visible = null;
      try {
        visible = s.isVisible();
      } catch {}

      const entry = {
        study_id: sid,
        description: description,
        visible: visible,
        lines: [],
        boxes: [],
        labels: [],
        tables: [],
        table_cells: [],
      };

      if (visible !== false && s._graphics && s._graphics._primitivesCollection) {
        const pc = s._graphics._primitivesCollection;
        entry.lines = collect(pc, "dwglines", "lines", false);
        entry.boxes = collect(pc, "dwgboxes", "boxes", false);
        entry.labels = collect(pc, "dwglabels", "labels", false);
        entry.tables = collect(pc, "dwgtables", "tables", false);
        entry.table_cells = collect(pc, "dwgtablecells", "tableCells", true);
      }

      studies.push(entry);
    }

    return { ok: true, studies: studies };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
