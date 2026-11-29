// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Misst eine Bildschirmposition für `tv_ui_click_at_position`, BEVOR dorthin
 * geklickt wird: liegt der Punkt überhaupt im Sichtbereich, und was liegt dort.
 *
 * Der Klick selbst geht über die CDP-`Input`-Domain (`cdp.keyboard.click_at`),
 * nicht über JavaScript -- für die Chartfläche (Canvas, keine Elemente) ist das
 * der einzige Weg. Diese Sonde liefert nur das, was das Tool sonst behaupten
 * müsste: den getroffenen Knoten und die Fenstergröße, gegen die der Punkt
 * geprüft wird.
 *
 * `elementFromPoint` liefert bei einem Klick auf die Chartfläche das
 * Canvas-Element -- das ist ein gültiger Treffer, keine Fehlanzeige.
 *
 * __X__ und __Y__ sind bereits durch `require_finite()` gelaufen.
 */
(() => {
  try {
    const x = __X__;
    const y = __Y__;
    const inViewport = x >= 0 && y >= 0 && x <= window.innerWidth && y <= window.innerHeight;
    const hit = inViewport ? document.elementFromPoint(x, y) : null;
    return {
      ok: true,
      in_viewport: inViewport,
      viewport: { width: window.innerWidth, height: window.innerHeight },
      target: hit
        ? {
            tag: hit.tagName ? hit.tagName.toLowerCase() : null,
            data_name: hit.getAttribute ? hit.getAttribute("data-name") : null,
            id: hit.id || null,
            class: hit.getAttribute ? (hit.getAttribute("class") || "").slice(0, 120) || null : null,
          }
        : null,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
