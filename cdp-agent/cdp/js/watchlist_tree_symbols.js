/*
 * Liest die VOLLSTÄNDIGE Symbolliste der aktiven Beobachtungsliste
 * (`tv_watchlist_get_active_list_symbols`) -- über React-Fiber, nicht über den DOM.
 *
 * FALLE (gemessen, Testlayout): `[data-name="tree"]` ist virtualisiert -- nur
 * rund 32 von 210 Zeilen stehen gleichzeitig im DOM, `querySelectorAll(
 * '[data-symbol-full]')` liefert deshalb nur einen Ausschnitt. Der Fiber, der
 * am `tree`-Knoten selbst hängt (`__reactFiber$<hash>`-Property), trägt
 * dagegen in seiner `.return`-Kette einen Knoten mit `memoizedProps.
 * allSymbols` -- ein Array voll qualifizierter Symbol-Strings
 * ("BINANCE:BTCUSDT"), unabhängig vom Renderzustand des DOM. Zweimal
 * gemessen: 210 von 210, bitidentisch. Technik analog
 * `pine_editor_binding_state.js` (dort `facade`-Prop statt `allSymbols`).
 *
 * Verschwindet `[data-name="tree"]` komplett aus dem DOM, bedeutet das "die
 * aktive Liste hat 0 Symbole" (gemessen: TradingView ersetzt den Baum durch
 * einen Leer-Zustand) -- der Aufrufer behandelt `reason:"tree_not_found"`
 * deshalb NICHT als Fehler, sondern als leere Liste.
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
    let current = tree[fiberKey];
    let symbols = null;
    for (let d = 0; d < 40 && current; d++) {
      const props = current.memoizedProps;
      if (props && Array.isArray(props.allSymbols)) {
        symbols = props.allSymbols;
        break;
      }
      if (props && Array.isArray(props.symbols)) {
        symbols = props.symbols;
        break;
      }
      current = current.return;
    }
    if (!symbols) {
      return { ok: false, reason: "symbols_not_found" };
    }
    return { ok: true, symbols: symbols };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
