// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Eigenschaften und Punkte EINER Zeichnung per Entity-ID
 * (`tv_draw_get_properties`).
 *
 * Gemessen 26.07.2026 am laufenden Chart (Testlayout, BINANCE:BTCUSDT, 1D):
 * `chart.getShapeById(id)` liefert das Einzelobjekt mit `getPoints()` und
 * `getProperties()`.
 *
 * FALLE: `getShapeById()` WIRFT bei einer unbekannten ID ("Error: There is
 * no such shape") -- kein `null`, kein `undefined`, kein leeres Objekt.
 * Genau das wird hier abgefangen und als `ok:false` uebersetzt, nicht
 * durchgereicht.
 *
 * Die Werte kommen locale-frei aus den Roh-Objekten (gemessen: gesetzt
 * 61234.56, zurueckgelesen 61234.56, `typeof "number"` bei
 * de_DE-Oberflaeche). `getProperties()` liefert je Zeichnungstyp
 * unterschiedliche Schluessel (u. a. horizontal_line:
 * linecolor/textcolor/linewidth/linestyle/showPrice/fontsize/bold/italic/
 * text/frozen/visible; rectangle: color/fillBackground/backgroundColor/
 * transparency/middleLine/text/visible; text: color/backgroundColor/text/
 * wordWrap/anchored/visible) -- hier unveraendert durchgereicht, keine
 * Typ-spezifische Filterung.
 *
 * __SHAPE_ID__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    let shape;
    try {
      shape = chart.getShapeById(__SHAPE_ID__);
    } catch (lookupError) {
      return { ok: false, reason: "shape_not_found", error: String(lookupError) };
    }
    let properties = null;
    try {
      properties = shape.getProperties();
    } catch (propsError) {
      return { ok: false, reason: "properties_unavailable", error: String(propsError) };
    }
    let points = null;
    try {
      points = shape.getPoints();
    } catch {
      points = null;
    }
    return { ok: true, id: __SHAPE_ID__, properties: properties, points: points };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
