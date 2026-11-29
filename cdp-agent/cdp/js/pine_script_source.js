// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Quelltext eines GESPEICHERTEN Skripts per exaktem Namen
 * (`pine_get_script_source`) -- ueber dieselbe interne API wie
 * `pine_scripts_list.js` (`pine-facade.../list` + `.../get/{id}/{version}`),
 * In-Page-`fetch()`.
 *
 * Fasst den Pine-Editor NICHT an: kein `setValue()`, kein Oeffnen, keine
 * Bindungsaenderung. Der Quelltext kommt direkt aus der Antwort der
 * facade-API (`data.source`).
 *
 * NUR exakter Treffer (Name oder Titel, case-insensitive) -- bewusst KEIN
 * Teilstring-Fallback (anders als der JS-Vorgaenger): ein unscharfer Treffer
 * wuerde den Quelltext des FALSCHEN Skripts zurueckgeben, und der Aufrufer
 * haette keine Handhabe, das zu bemerken. "Im Zweifel scheitern statt raten."
 *
 * Der Namens-Parameter ist bereits durch `cdp.sanitize.safe_string()` gelaufen
 * (Kleinschreibung passiert client-seitig unten).
 *
 * Der Treffer wird mit BEIDEN Namen zurueckgegeben --
 * `editor_name` (TradingViews `scriptName`, der Bibliothekseintrag) und
 * `code_name` (`scriptTitle`, der Titel aus dem indicator()-Aufruf) --, dazu
 * `matched_by` mit dem Feld, ueber das der Treffer zustande kam. Vorher stand
 * dort ein einziges `name: scriptName || scriptTitle`: gesucht wurde schon
 * immer ueber beide, welcher gegriffen hatte, sagte die Rueckgabe aber nicht,
 * und bei leerem `scriptName` trug das Feld unangekuendigt den Code-Namen.
 *
 * `matched_by` ist `"editor_name"`, wenn der Editor-Name passt -- auch wenn
 * derselbe Text zugleich der Code-Name ist. Die Reihenfolge entspricht der
 * Auswertung unten und ist damit die Antwort auf "welcher Vergleich hat den
 * Treffer erzeugt", nicht auf "welche Felder haetten gepasst".
 */
(() => {
  const target = __NAME__.toLowerCase();
  return fetch("https://pine-facade.tradingview.com/pine-facade/list/?filter=saved", {
    credentials: "include",
  })
    .then((r) => r.json())
    .then((scripts) => {
      if (!Array.isArray(scripts)) {
        return { ok: false, reason: "unexpected_response" };
      }
      let match = null;
      let matchedBy = null;
      for (let i = 0; i < scripts.length; i++) {
        const sn = (scripts[i].scriptName || "").toLowerCase();
        const st = (scripts[i].scriptTitle || "").toLowerCase();
        if (sn === target) {
          match = scripts[i];
          matchedBy = "editor_name";
          break;
        }
        if (st === target) {
          match = scripts[i];
          matchedBy = "code_name";
          break;
        }
      }
      if (!match) {
        return { ok: false, reason: "script_not_found" };
      }
      const editorName = match.scriptName || null;
      const codeName = match.scriptTitle || null;
      const id = match.scriptIdPart;
      const ver = match.version || 1;
      return fetch(`https://pine-facade.tradingview.com/pine-facade/get/${id}/${ver}`, {
        credentials: "include",
      })
        .then((r2) => r2.json())
        .then((data) => {
          const source = data.source || "";
          if (!source) {
            return { ok: false, reason: "empty_source", editor_name: editorName, code_name: codeName };
          }
          return {
            ok: true,
            editor_name: editorName,
            code_name: codeName,
            matched_by: matchedBy,
            script_id: id,
            source: source,
          };
        });
    })
    .catch((e) => ({ ok: false, reason: "fetch_failed", error: String(e) }));
})();
