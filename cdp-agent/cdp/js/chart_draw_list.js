/*
 * Listet alle Zeichnungen des aktiven Charts (`tv_draw_list_drawings`) -- ueber die
 * Charting-Library-API, kein DOM.
 *
 * Gemessen 26.07.2026 am laufenden Chart (Testlayout, BINANCE:BTCUSDT, 1D):
 * `chart.getAllShapes()` traegt und liefert je Zeichnung `{id, name}`, wobei
 * `name` der Zeichnungstyp ist ("horizontal_line", "trend_line", "rectangle",
 * "text"). Ein Chart ohne Zeichnungen liefert `[]` -- kein Fehler.
 *
 * FALLE: `getAllShapes()` liefert KEINE Punkte -- die muessen je Eintrag
 * ueber `chart.getShapeById(id).getPoints()` nachgezogen werden, hier in
 * EINER Injektion statt in N CDP-Roundtrips. `getPoints()` liefert
 * `[{price, time}, ...]` als echte JS-Zahlen (locale-frei, gemessen: gesetzt
 * 61234.56, zurueckgelesen 61234.56, `typeof "number"` bei de_DE-Oberflaeche);
 * `time` sind Unix-Sekunden.
 *
 * Je Eintrag defensiv: `getShapeById()` kann fuer eine einzelne ID werfen
 * (gemessen bei einer unbekannten ID -- "There is no such shape"); ein
 * einzelner Fehlschlag darf die restliche Liste nicht sprengen (wie
 * `chart_indicator_get.js`), deshalb try/catch je Eintrag statt um die
 * gesamte Schleife.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const shapes = chart.getAllShapes();
    const result = [];
    for (let i = 0; i < shapes.length; i++) {
      const entry = shapes[i];
      let points = null;
      try {
        points = chart.getShapeById(entry.id).getPoints();
      } catch {
        points = null;
      }
      result.push({ id: entry.id, type: entry.name, points: points });
    }
    return { ok: true, shapes: result };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
