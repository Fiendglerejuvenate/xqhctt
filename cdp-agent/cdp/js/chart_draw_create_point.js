// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Legt eine einpunktige Zeichnung an (`tv_draw_create_drawing`, jeder Typ mit genau
 * einem Punkt -- horizontal_line, text und alle anderen einpunktigen
 * Werkzeuge der Werkzeugliste) ueber `chart.createShape()`.
 *
 * FALLE (gemessen 26.07.2026, Testlayout): `createShape()` liefert ein
 * Promise, keine synchrone ID -- abweichend von der oeffentlichen
 * Charting-Library-Doku. Ohne `await` kommt `{}` zurueck und die Zeichnung
 * entsteht erst spaeter. Deshalb hier eine async IIFE mit `await` -- der
 * Python-Aufrufer muss zusaetzlich `await_promise=True` an `client.evaluate()`
 * setzen.
 *
 * __SHAPE_TYPE__ ist bereits durch `safe_string()` gelaufen (JS-String-Literal).
 * __PRICE__/__TIME__ sind bereits durch `require_finite()` gelaufen (JS-Zahl-Literal).
 * __TEXT__ ist entweder ein `safe_string()`-Literal oder das JS-Literal `null`.
 */
(async () => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const opts = { shape: __SHAPE_TYPE__ };
    if (__TEXT__ !== null) {
      opts.text = __TEXT__;
    }
    const id = await chart.createShape({ time: __TIME__, price: __PRICE__ }, opts);
    return { ok: true, id: id };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
