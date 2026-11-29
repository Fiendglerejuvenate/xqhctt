// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Legt eine mehrpunktige Zeichnung an (`tv_draw_create_drawing`, jeder Typ mit mehr
 * als einem Punkt -- von der zweipunktigen Trendlinie bis zum freihaendigen
 * Linienzug mit beliebig vielen Punkten) ueber `chart.createMultipointShape()`.
 *
 * FALLE (gemessen 26.07.2026, Testlayout): `createMultipointShape()` liefert
 * ein Promise, keine synchrone ID -- dieselbe Falle wie bei `createShape()`
 * (s. `chart_draw_create_point.js`). Deshalb hier ebenfalls eine async IIFE
 * mit `await`; der Python-Aufrufer setzt zusaetzlich `await_promise=True`.
 *
 * __SHAPE_TYPE__ ist bereits durch `safe_string()` gelaufen (JS-String-Literal).
 * __POINTS_JSON__ ist eine bereits fertige JSON-Array-Literal-Zeichenkette
 * aus ausschliesslich durch `require_finite()` gelaufenen `time`/`price`-Zahlen
 * -- kein String-Feld darin, also kein Escaping noetig.
 * __TEXT__ ist entweder ein `safe_string()`-Literal oder das JS-Literal `null`.
 */
(async () => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const points = __POINTS_JSON__;
    const opts = { shape: __SHAPE_TYPE__ };
    if (__TEXT__ !== null) {
      opts.text = __TEXT__;
    }
    const id = await chart.createMultipointShape(points, opts);
    return { ok: true, id: id };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
