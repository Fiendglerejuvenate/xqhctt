// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Misst ein Element für `tv_ui_click_element` (Methode "mouse"): findet es per
 * CSS-Selektor, liefert sein Rechteck, den Mittelpunkt -- und gemessen statt
 * geraten, ob an diesem Punkt tatsächlich dieses Element liegt.
 *
 * Die Verdeckungsprüfung ist kein Zierrat: ein `position:fixed`-Dialog liegt
 * geometrisch über einem Knopf, `document.elementFromPoint()` liefert dann den
 * Dialog statt des Knopfs, und ein Mausklick auf die Knopfmitte träfe den
 * Dialog (genau dieser Fall ist am 26.07.2026 am offenen Pine-Editor über dem
 * Trade-Knopf gemessen, s. `tools/ui_panel.py`-Moduldocstring). Ohne diese
 * Messung würde das Tool einen Erfolg behaupten, den es nicht hat.
 *
 * `hit === el` ist nicht die einzige Treffer-Form: ein Knopf enthält oft ein
 * Icon oder ein Textelement, das den Punkt abfängt und den Klick trotzdem an
 * den Knopf weiterreicht. Deshalb zählt auch eine Eltern-/Kind-Beziehung in
 * beide Richtungen als Treffer.
 *
 * __SELECTOR__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  // `class` gehoert dazu, weil TradingViews Overlays haeufig weder id noch
  // data-name tragen: der Verdecker meldete sich im Live-Lauf am 03.08.2026 als
  // {div, null, null} und war damit nicht auffindbar. Gekuerzt, weil eine
  // vollstaendige TradingView-Klassenliste die Antwort sonst dominiert.
  const describe = (el) => ({
    tag: el.tagName ? el.tagName.toLowerCase() : null,
    data_name: el.getAttribute ? el.getAttribute("data-name") : null,
    id: el.id || null,
    class: el.getAttribute ? (el.getAttribute("class") || "").slice(0, 120) || null : null,
  });
  try {
    let el;
    try {
      el = document.querySelector(__SELECTOR__);
    } catch (error) {
      return { ok: false, reason: "invalid_selector", error: String(error) };
    }
    if (!el) {
      return { ok: false, reason: "element_not_found" };
    }
    const rect = el.getBoundingClientRect();
    const box = { left: rect.left, top: rect.top, width: rect.width, height: rect.height };
    if (rect.width <= 0 || rect.height <= 0) {
      return { ok: false, reason: "element_not_visible", rect: box, target: describe(el) };
    }
    const x = rect.left + rect.width / 2;
    const y = rect.top + rect.height / 2;
    const inViewport = x >= 0 && y >= 0 && x <= window.innerWidth && y <= window.innerHeight;
    const hit = inViewport ? document.elementFromPoint(x, y) : null;
    const covered = hit !== null && !(hit === el || el.contains(hit) || hit.contains(el));
    return {
      ok: true,
      rect: box,
      x: x,
      y: y,
      in_viewport: inViewport,
      covered: covered,
      target: describe(el),
      hit: hit ? describe(hit) : null,
      viewport: { width: window.innerWidth, height: window.innerHeight },
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
