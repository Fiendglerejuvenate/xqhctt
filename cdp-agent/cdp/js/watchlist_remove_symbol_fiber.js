// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Entfernt EIN Symbol aus der aktiven Beobachtungsliste über den
 * React-Fiber -- unabhängig davon, ob die Zeile gerade im (virtualisierten)
 * DOM steht. Dieselbe Fiber-Kette, die `watchlist_tree_symbols.js` zum
 * Lesen benutzt, trägt auf einem Vorfahren-Knoten `updateWidget`+
 * `widgetId` als Funktions-/String-Props, auf einem weiteren
 * `removeSelectedSymbols`. Ein Zyklus setzt die Auswahl direkt im Store
 * (`updateWidget(widgetId, {selectedSymbols:[SYMBOL]})`) und ruft danach
 * `removeSelectedSymbols(widgetId)` -- synchron, kein Wartefenster nötig.
 *
 * FALLE: eine Array-Batch-Auswahl mehrerer Symbole vor einem gemeinsamen
 * `removeSelectedSymbols`-Aufruf blieb gemessen wirkungslos (die Auswahl
 * stand korrekt im Prop, die Entfernung passierte nicht). Diese Injektion
 * trägt deshalb bewusst GENAU EIN Symbol -- die Schleife über mehrere
 * Symbole gehört auf die Python-Seite (`tools/watchlist_remove.py`).
 *
 * __SYMBOL__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const tree = document.querySelector('[data-name="tree"]');
    if (!tree) {
      return { ok: false, reason: "tree_not_found" };
    }
    const fiberKey = Object.keys(tree).find((k) => k.indexOf("__reactFiber$") === 0);
    if (!fiberKey) {
      return { ok: false, reason: "fiber_not_found" };
    }
    const target = __SYMBOL__;
    let current = tree[fiberKey];
    let updateWidget = null;
    let widgetId = null;
    let removeSelectedSymbols = null;
    for (let d = 0; d < 60 && current && (!updateWidget || !removeSelectedSymbols); d++) {
      const props = current.memoizedProps;
      if (props) {
        if (!updateWidget && typeof props.updateWidget === "function" && typeof props.widgetId === "string") {
          updateWidget = props.updateWidget;
          widgetId = props.widgetId;
        }
        if (!removeSelectedSymbols && typeof props.removeSelectedSymbols === "function") {
          removeSelectedSymbols = props.removeSelectedSymbols;
        }
      }
      current = current.return;
    }
    if (!updateWidget || !widgetId) {
      return { ok: false, reason: "update_widget_not_found" };
    }
    if (!removeSelectedSymbols) {
      return { ok: false, reason: "remove_selected_symbols_not_found" };
    }
    updateWidget(widgetId, { selectedSymbols: [target] });
    removeSelectedSymbols(widgetId);
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
