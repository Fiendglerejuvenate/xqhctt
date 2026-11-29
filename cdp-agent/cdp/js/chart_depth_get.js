// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Order Book / Markttiefe (`depth_get`) -- reines DOM-Scraping,
 * das einzige Datentool ohne interne Objekt-API (`data.js:452-494`).
 *
 * Versucht das DOM-Widget ueber die Panel-Leiste zu oeffnen
 * (`window.TradingView.bottomWidgetBar`) und liest anschliessend Zeilen
 * ueber `data-name` (nie ueber lokalisierten Text). Preis/Groesse kommen
 * zwangslaeufig als gerenderter `textContent` -- anders als bei jedem anderen
 * Datentool dieser Gruppe gibt es hier kein Roh-Objekt zum Ausweichen. Die
 * Felder heissen deshalb ausdruecklich `*_display`, keine `price`/`size` --
 * Locale-Falle macht das Feld selbst sichtbar, statt eine Zahl vorzu-
 * taeuschen, die keine ist.
 *
 * Existiert das Widget fuer das aktuelle Symbol/Konto nicht (kein
 * verbundener Broker mit Level-2-Daten -- gemessen 22.07.2026 bei
 * BINANCE:BTCUSDT: `showWidget("DOM")` bleibt wirkungslos, keine Zeilen
 * erscheinen), liefert dieser Baustein ok:false mit einem verwertbaren Grund
 * statt einer Ausnahme oder einem leeren Erfolg.
 */
(() => {
  try {
    let openAttempted = false;
    const bar = window.TradingView?.bottomWidgetBar;
    if (bar && typeof bar.showWidget === "function") {
      try {
        bar.showWidget("DOM");
        openAttempted = true;
      } catch {
        openAttempted = false;
      }
    }
    const rows = document.querySelectorAll(
      '[data-name="dom"] [data-name="dom-row"], ' +
        '[data-name="dom-widget"] [data-name="dom-row"], ' +
        '[data-name="depth-of-market"] [data-name="row"]'
    );
    if (!rows || rows.length === 0) {
      // showWidget() lief ohne Ausnahme, aber es erschienen keine Zeilen --
      // kein Beleg, dass tatsaechlich ein Panel geoeffnet wurde (gemessen
      // 22.07.2026: bei einem Symbol ohne Broker/Level-2-Daten bleibt der
      // Aufruf wirkungslos, `bottomWidgetBar._enabledWidgets` bleibt leer).
      return { ok: false, reason: "no_depth_data", open_attempted: openAttempted };
    }
    const bids = [];
    const asks = [];
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      const side = row.getAttribute("data-side") || "";
      const priceEl = row.querySelector('[data-name="price"]');
      const sizeEl = row.querySelector('[data-name="size"]');
      const entry = {
        price_display: priceEl ? priceEl.textContent : null,
        size_display: sizeEl ? sizeEl.textContent : null,
      };
      if (side === "bid") {
        bids.push(entry);
      } else if (side === "ask") {
        asks.push(entry);
      }
    }
    return { ok: true, bids: bids, asks: asks, open_attempted: openAttempted };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
