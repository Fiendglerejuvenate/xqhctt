// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Listet gespeicherte Layouts (`layout_list`).
 *
 * `TradingViewApi.getSavedCharts(callback)` ist die interne API (`source:
 * internal_api`, gemessen 21.07.2026: 32 Layouts) -- kein DOM-Scraping. Der
 * Callback-Stil wird hier in eine Promise gewandelt, damit `client.evaluate(
 * ..., await_promise=True)` das Ergebnis synchron zurueckliefert.
 *
 * **`symbol` wird bewusst NICHT mitgeliefert** (entfernt am 18.08.2026).
 * TradingViews Summary-Feld `c.symbol` ist keine Auskunft ueber das Layout:
 * gemessen ueber fuenf Layouts stimmte es in KEINEM Fall -- viermal leer,
 * einmal ein anderes Symbol als das tatsaechlich geladene
 * (`BINANCE:BTCUSDT` gemeldet, `BINANCE:CVCUSDT` geladen). Ein Speichern
 * schreibt es nicht fort: `layout_save` auf ein Layout mit geladenem
 * BTCUSDT liess das Feld unveraendert leer. Es traegt den Zustand vom
 * Anlegen. Wer das Symbol braucht, laedt das Layout und liest
 * `chart_get_state` -- deshalb steht das Feld hier gar nicht erst zur
 * Verfuegung, statt mit einer Warnung daneben weiter gelesen zu werden.
 * `resolution` bleibt: in denselben fuenf Messungen durchgehend richtig.
 *
 * Wirft nie: eine fehlende API liefert ok:false statt einer Ausnahme.
 */
(() => new Promise((resolve) => {
    const api = window.TradingViewApi;
    if (!api || typeof api.getSavedCharts !== "function") {
      resolve({ ok: false, error: "TradingViewApi.getSavedCharts nicht verfuegbar" });
      return;
    }
    try {
      api.getSavedCharts((charts) => {
        const layouts = (charts || []).map((c) => ({
            id: c.id,
            name: c.name,
            url: c.url,
            resolution: c.resolution,
            favorite: Boolean(c.favorite),
            modified: c.modified,
          }));
        resolve({ ok: true, layouts: layouts });
      });
    } catch (error) {
      resolve({ ok: false, error: String(error) });
    }
  }))();
