/*
 * Legt ein Overlay ueber das Testziel aus `ui_click_testziel_anlegen.js` --
 * damit ist der Verdeckungsfall live herstellbar, ohne auf einen zufaellig
 * offenen TradingView-Dialog zu warten. Hoeherer z-index, kein Kindknoten des
 * Ziels: `document.elementFromPoint()` auf der Zielmitte muss diesen Knoten
 * liefern, nicht das Ziel.
 */
(() => {
  try {
    const ziel = document.getElementById("tv-mcp-live-klickziel");
    if (!ziel) {
      return { ok: false, reason: "testziel_fehlt" };
    }
    const alt = document.getElementById("tv-mcp-live-verdecker");
    if (alt) {
      alt.remove();
    }
    const rect = ziel.getBoundingClientRect();
    const el = document.createElement("div");
    el.id = "tv-mcp-live-verdecker";
    el.setAttribute("data-name", "tv-mcp-live-verdecker");
    el.style.cssText =
      "position:fixed;left:" +
      rect.left +
      "px;top:" +
      rect.top +
      "px;width:" +
      rect.width +
      "px;height:" +
      rect.height +
      "px;z-index:2147483100;background:rgba(0,0,255,0.35);";
    document.body.appendChild(el);
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
