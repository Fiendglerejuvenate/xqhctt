// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Listet die Einträge des geöffneten Kopfzeilen-Menüs der Beobachtungsliste
 * -- mit ihrem Icon-Vektorpfad als sprachunabhängigem Erkennungsmerkmal und
 * ihren nicht-textlichen Ankern.
 *
 * **Warum nicht über den Anzeigetext:** Der frühere Weg verglich das
 * `aria-label` gegen deutsche Oberflächentexte ("Liste löschen") und brach
 * damit, sobald TradingView auf Englisch steht.
 *
 * **Warum `data-role` und nicht `role`:** Die Einträge tragen `role="row"`
 * (generische Rasterrolle), aber zusätzlich TradingViews eigenen
 * semantischen Marker `data-role="menuitem"`. Der ist präziser und ebenso
 * sprachfrei. `[role="menuitem"]` gibt es hier gar nicht -- anders als im
 * Pine-Titelmenü, dessen Sammler deshalb nicht wörtlich übertragbar war.
 *
 * **Warum der Container-Anker:** `[data-qa-id="active-watchlist-menu"]`
 * begrenzt die Suche auf dieses eine Menü. Nötig, weil dasselbe Icon an
 * mehreren Stellen der Oberfläche vorkommt -- das Stift-Icon von
 * "Umbenennen" etwa ist mit dem des Pine-Titelmenüs bitgleich.
 *
 * **Warum keine Bildschirmlage:** Der Container ist ein Scroll-Bereich, und
 * die Zahl der Einträge wächst mit der Zahl der Beobachtungslisten (jede
 * Liste steht als eigene Zeile darin). Eine zwischengespeicherte Koordinate
 * kann deshalb auf die falsche Zeile zeigen; der Nachbar von "Liste
 * löschen" ist "Abschnitt hinzufügen". Geklickt wird stattdessen über den
 * Icon-Pfad selbst (`watchlist_menu_click_by_icon.js`).
 *
 * Die Bewertung (welcher Eintrag ist gemeint, ist er eindeutig) fällt
 * bewusst NICHT hier, sondern im Python-Aufrufer: dort ist sie gegen
 * gespeicherte Antworten testbar.
 */
(() => {
  try {
    const container = document.querySelector('[data-qa-id="active-watchlist-menu"]');
    if (!container) {
      return { ok: false, reason: "menu_container_not_found" };
    }
    const items = container.querySelectorAll('[data-role="menuitem"]');
    const entries = [];
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      const paths = [];
      item.querySelectorAll("svg path").forEach((p) => {
        paths.push(p.getAttribute("d") || "");
      });
      entries.push({
        index: i,
        icon_path: paths.join("|"),
        key_shortcuts: item.getAttribute("aria-keyshortcuts"),
        data_value: item.getAttribute("data-value"),
        disabled: item.getAttribute("aria-disabled") === "true",
      });
    }
    return { ok: true, entries: entries };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
