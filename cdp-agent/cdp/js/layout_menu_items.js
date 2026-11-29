// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Listet die Eintraege des geoeffneten Layout-Menues -- mit ihrem
 * Icon-Vektorpfad als sprachunabhaengigem Erkennungsmerkmal (`layout_rename`).
 *
 * **Warum ueber das Icon:** Der Eintrag "Umbenennen..." traegt weder
 * `data-name` noch `data-qa-id` noch ein Tastenkuerzel. Bliebe nur der
 * Anzeigetext, und der bricht, sobald TradingView auf Englisch steht.
 *
 * **Warum `[data-qa-id="popup-menu-container"]`:** Das ist der Container des
 * Popups im Portal `#overlap-manager-root` (gemessen 18.08.2026). Er ist
 * NICHT layout-spezifisch, sondern der Container jedes TradingView-Menues --
 * deshalb wird die Zahl der gefundenen Container mitgeliefert und der
 * Aufrufer bricht bei mehr als einem ab, statt den ersten zu nehmen. Die
 * Klassennamen daneben (`menu-OjWQ1m5F`) sind rotierende Build-Hashes und
 * hier bewusst nicht angefasst.
 *
 * **Warum `data-role` und nicht `role`:** Die Eintraege tragen `role="row"`
 * (generische Rasterrolle) und zusaetzlich TradingViews eigenen Marker
 * `data-role="menuitem"` -- derselbe Aufbau wie im Watchlist-Kopfzeilenmenue.
 *
 * **Warum keine Bildschirmlage und kein Index:** Unter den festen Eintraegen
 * stehen die zuletzt verwendeten Layouts, ihre Zahl waechst mit dem Bestand
 * (gemessen: vier Zeilen, alle mit derselben Icon-Signatur). Ein gemerkter
 * Index zeigt danach auf eine andere Zeile. Geklickt wird ueber den
 * Icon-Pfad selbst (`layout_menu_click_by_icon.js`).
 *
 * Die Bewertung -- welcher Eintrag gemeint ist, ob er eindeutig ist -- faellt
 * bewusst NICHT hier, sondern im Python-Aufrufer: dort ist sie gegen
 * gespeicherte Antworten testbar.
 */
(() => {
  try {
    const container = document.querySelectorAll('[data-qa-id="popup-menu-container"]');
    if (container.length === 0) {
      return { ok: true, container_count: 0, entries: [] };
    }
    if (container.length > 1) {
      return { ok: true, container_count: container.length, entries: [] };
    }
    const items = container[0].querySelectorAll('[data-role="menuitem"]');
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
        disabled: item.getAttribute("aria-disabled") === "true",
      });
    }
    return { ok: true, container_count: 1, entries: entries };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
