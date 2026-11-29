// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt ein Element per CSS-Selektor mit einem synthetischen `element.click()`
 * -- der Ausweichweg von `tv_ui_click_element` (Methode "dom") für Elemente,
 * die außerhalb des Sichtbereichs liegen oder von einem Overlay verdeckt sind
 * und deshalb per echtem Mausklick nicht erreichbar wären.
 *
 * Der Weg ist nicht gleichwertig zum echten Mausklick: TradingViews
 * `[data-name="set-alert-button"]` etwa reagiert nachweislich NUR auf echte
 * CDP-Maus-Events (gemessen 28.07.2026, s. `alert_create_open_button_rect.js`).
 * Für Dialog-Innereien genügt er dagegen gemessen
 * (`alert_dialog_click_selector.js`, `ui_panel_widgetbar_click.js` -- beide
 * bleiben bei ihrem eigenen, dort gemessenen Baustein; dieser hier ist der
 * allgemeine Weg der UI-Gruppe).
 *
 * __SELECTOR__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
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
    const target = {
      tag: el.tagName ? el.tagName.toLowerCase() : null,
      data_name: el.getAttribute ? el.getAttribute("data-name") : null,
      id: el.id || null,
      class: el.getAttribute ? (el.getAttribute("class") || "").slice(0, 120) || null : null,
    };
    if (typeof el.click !== "function") {
      return { ok: false, reason: "element_not_clickable", target: target };
    }
    el.click();
    return { ok: true, target: target };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
