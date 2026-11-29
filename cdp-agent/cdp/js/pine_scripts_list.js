/*
 * Listet gespeicherte Pine-Skripte (`pine_list_scripts`) -- ueber
 * die interne API `pine-facade.../list`, per In-Page-`fetch()` IM Browser-Tab
 * ausgefuehrt (echte Session-Cookies, `credentials:"include"`). Das ist NICHT
 * der bei `pine_check` ausgeschlossene Weg ("eigener HTTP-Client aus
 * dem Python-Prozess") -- der Aufruf laeuft ueber die laufende App (CDP,
 * `Runtime.evaluate`+`awaitPromise`), genau wie `layout_list_get.js`
 * `TradingViewApi.getSavedCharts()` ueber die interne API liest. Dieselbe
 * Route nutzt TradingViews eigener Editor fuer "Skript oeffnen".
 *
 * Die Felder heissen `editor_name` (TradingViews `scriptName` --
 * der Eintrag in der Bibliothek und im Oeffnen-Dialog) und `code_name`
 * (`scriptTitle` -- der Titel aus dem indicator()/strategy()-Aufruf, den der
 * Chart in der Legende zeigt). Vorher hiessen sie `name` und `title`; dass
 * `title` der Code-Name ist, musste man wissen.
 *
 * Der fruehere Rueckfall `scriptName || scriptTitle || "Unbenannt"` ist
 * ersatzlos entfallen: er liess `name` je nach Datenlage den Editor- ODER
 * den Code-Namen tragen, also genau die Verwechslung, die das Begriffspaar
 * aufloest. `editor_name` ist jetzt `null`, wenn TradingView keinen liefert.
 */
(() => fetch("https://pine-facade.tradingview.com/pine-facade/list/?filter=saved", {
    credentials: "include",
  })
    .then((r) => r.json())
    .then((data) => {
      if (!Array.isArray(data)) {
        return { ok: false, reason: "unexpected_response" };
      }
      return {
        ok: true,
        scripts: data.map((s) => ({
            id: s.scriptIdPart || null,
            editor_name: s.scriptName || null,
            code_name: s.scriptTitle || null,
            version: s.version || null,
            modified: s.modified || null,
          })),
      };
    })
    .catch((e) => ({ ok: false, reason: "fetch_failed", error: String(e) })))();
