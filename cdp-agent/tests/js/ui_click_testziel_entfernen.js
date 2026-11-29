// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Raeumt die Testkulisse aus `ui_click_testziel_anlegen.js` restlos ab:
 * Testziel, moeglicher Verdecker und der Zaehler auf `window`. Liefert den
 * Endstand des Zaehlers mit zurueck, damit der Test ihn noch auswerten kann,
 * ohne einen zweiten Aufruf zu brauchen.
 */
(() => {
  try {
    const zaehler = window.__tvMcpKlickZaehler;
    for (const id of ["tv-mcp-live-klickziel", "tv-mcp-live-verdecker"]) {
      const el = document.getElementById(id);
      if (el) {
        el.remove();
      }
    }
    delete window.__tvMcpKlickZaehler;
    return { ok: true, klicks: typeof zaehler === "number" ? zaehler : null };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
