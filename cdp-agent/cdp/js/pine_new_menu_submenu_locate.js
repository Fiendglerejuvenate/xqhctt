// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Findet im "Neu erstellen"-Untermenue (Container per aria-controls-ID
 * uebergeben, s. `pine_new_menu_trigger_rect.js`) den Eintrag fuer
 * Indicator/Strategy/Library und liefert dessen Bildschirmkoordinaten fuer
 * einen echten Mausklick -- eine Zeilenauswahl in dieser Oberflaeche
 * braucht nachweislich echten Mauskontakt, kein synthetisches `.click()`.
 *
 * Indicator und Strategy tragen ein eigenes, lokalisierungsunabhaengiges
 * Tastenkuerzel (`aria-keyshortcuts`) -- darueber werden sie verankert.
 * Library traegt gemessen KEINEN nicht-textlichen Anker (kein `data-name`,
 * kein `data-qa-id`, kein `aria-keyshortcuts`) -- verankert wird deshalb rein
 * strukturell ueber die DOM-Nachbarschaft: der Eintrag ist der direkte
 * Nachfolger-Wrapper des Strategy-Eintrags, unabhaengig von seinem
 * Anzeigetext.
 */
(() => {
  try {
    const container = document.getElementById(__CONTAINER_ID__);
    if (!container) {
      return { ok: false, reason: "container_not_found" };
    }
    const items = container.querySelectorAll('[role="menuitem"]');
    if (items.length < 3) {
      return { ok: false, reason: "submenu_incomplete", count: items.length };
    }

    const scriptType = __SCRIPT_TYPE__;
    let target = null;
    if (scriptType === "indicator") {
      target = container.querySelector('[role="menuitem"][aria-keyshortcuts="Ctrl+K Ctrl+I"]');
    } else if (scriptType === "strategy") {
      target = container.querySelector('[role="menuitem"][aria-keyshortcuts="Ctrl+K Ctrl+S"]');
    } else if (scriptType === "library") {
      const strategyItem = container.querySelector('[role="menuitem"][aria-keyshortcuts="Ctrl+K Ctrl+S"]');
      const strategyWrapper = strategyItem ? strategyItem.parentElement : null;
      const libraryWrapper = strategyWrapper ? strategyWrapper.nextElementSibling : null;
      target = libraryWrapper ? libraryWrapper.querySelector('[role="menuitem"]') : null;
    }
    if (!target) {
      return { ok: false, reason: "item_not_found" };
    }
    if (target.getAttribute("aria-disabled") === "true") {
      return { ok: false, reason: "item_disabled" };
    }
    const rect = target.getBoundingClientRect();
    return { ok: true, x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
