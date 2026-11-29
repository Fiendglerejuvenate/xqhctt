// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Sucht Symbole per Stichwort (`symbol_search`) ueber
 * `window.TradingViewApi.searchSymbols({text, type})` -- die interne API, die
 * auch der Symbol-Dialog benutzt, ausgefuehrt im Seitenkontext (kein eigener
 * API-Client gegen TradingView-Server).
 *
 * Gemessen (22.07.2026): async, nimmt ein Objekt (nicht mehrere Positions-
 * argumente wie im Altcode-Vorbild), liefert `{symbols_remaining, symbols: []}`.
 * Ein leerer `type`-String wirkt wie "kein Filter" (gemessen). Ein Treffer
 * ohne Ergebnisse liefert eine leere Liste, keine Ausnahme -- das genuegt
 * bereits als "kein Treffer"-Fall, ohne weitere Fehlerbehandlung.
 *
 * __TEXT__/__TYPE__ sind bereits durch `cdp.sanitize.safe_string()` gelaufen
 * (Python-Seite: `tools/chart_symbols.py`).
 *
 * `await_promise=True` ist beim Aufruf zu setzen (async function).
 *
 * Wirft nie durch: ein Fehlschlag der Such-API liefert ok:false statt einer
 * durchgereichten Ausnahme.
 */
(async () => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.searchSymbols !== "function") {
      return { ok: false, reason: "no_search_api" };
    }
    const response = await api.searchSymbols({ text: __TEXT__, type: __TYPE__ });
    const symbols = response?.symbols || [];
    const results = symbols.slice(0, 15).map((entry) => ({
        symbol: entry.symbol || "",
        description: entry.description || "",
        exchange: entry.exchange || "",
        type: entry.type || "",
        full_name: entry.exchange ? `${entry.exchange}:${entry.symbol}` : entry.symbol || "",
      }));
    return {
      ok: true,
      results: results,
      count: results.length,
      symbols_remaining: response ? response.symbols_remaining : null,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
