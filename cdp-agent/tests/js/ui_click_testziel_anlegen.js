/*
 * Testkulisse fuer `test_ui_click_live_smoke.py`: legt ein eigenes,
 * klickbares Element auf der Seite an und zaehlt darauf eingehende Klicks.
 *
 * Selbst hergestellt statt an einem TradingView-Bedienelement gemessen: ein
 * echter Knopf loest eine echte Wirkung aus (Panel, Dialog, Symbolwechsel),
 * und diese Datei will genau eines beweisen -- dass der Klick dort ankommt,
 * wo das Tool ihn gemessen hat. Ein eigener Knoten macht die Wirkung
 * beobachtbar (Zaehler), ohne die Oberflaeche des Nutzers anzufassen.
 *
 * `stopPropagation()` haelt den Klick beim Testziel: er soll nicht an
 * darunterliegende TradingView-Handler weiterlaufen. Aufgeraeumt wird ueber
 * `ui_click_testziel_entfernen.js`.
 */
(() => {
  try {
    const alt = document.getElementById("tv-mcp-live-klickziel");
    if (alt) {
      alt.remove();
    }
    const el = document.createElement("div");
    el.id = "tv-mcp-live-klickziel";
    el.setAttribute("data-name", "tv-mcp-live-klickziel");
    el.style.cssText =
      "position:fixed;left:40px;top:200px;width:120px;height:60px;z-index:2147483000;" +
      "background:rgba(255,0,0,0.35);";
    window.__tvMcpKlickZaehler = 0;
    el.addEventListener("click", (event) => {
      event.stopPropagation();
      window.__tvMcpKlickZaehler += 1;
    });
    document.body.appendChild(el);
    const rect = el.getBoundingClientRect();
    return {
      ok: true,
      rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
