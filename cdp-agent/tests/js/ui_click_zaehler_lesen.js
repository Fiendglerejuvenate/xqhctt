/*
 * Liest den Klickzaehler der Testkulisse (`ui_click_testziel_anlegen.js`).
 * Fehlt er, ist die Kulisse nicht (mehr) da -- das meldet die Sonde, statt 0
 * zurueckzugeben und damit einen ausgebliebenen Klick vorzutaeuschen.
 */
(() => {
  const zaehler = window.__tvMcpKlickZaehler;
  if (typeof zaehler !== "number") {
    return { ok: false, reason: "kulisse_fehlt" };
  }
  return { ok: true, klicks: zaehler };
})();
