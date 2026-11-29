// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Misst das Rechteck eines Elements fuer `tv_ui_capture_screenshot`: findet
 * es per CSS-Selektor und liefert `getBoundingClientRect()` in CSS-Pixeln --
 * dieselben Koordinaten, die `Page.captureScreenshot` fuer `clip` erwartet
 * (gemessen 22.08.2026: deckungsgleich bei Device-Pixel-Ratio 1).
 *
 * Anders als `ui_click_element_probe.js` wird hier NICHT auf Verdeckung
 * geprueft -- ein Screenshot trifft immer das, was optisch an der Stelle
 * liegt, ein verdecktes Element abzulehnen waere hier keine Sicherung,
 * sondern eine falsche Einschraenkung.
 *
 * __SELECTOR__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  let el;
  try {
    el = document.querySelector(__SELECTOR__);
  } catch (error) {
    return { ok: false, reason: "invalid_selector", error: String(error) };
  }
  if (!el) {
    return { ok: false, reason: "selector_not_found" };
  }
  const rect = el.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) {
    return {
      ok: false,
      reason: "element_not_visible",
      rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
    };
  }
  return {
    ok: true,
    rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
  };
})();
