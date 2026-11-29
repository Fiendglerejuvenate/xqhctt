// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt einen Eintrag im geoeffneten Layout-Menue, gefunden ueber den
 * exakten Vektorpfad seines Icons (`layout_rename`). `__ICON_PATH__` ist ein
 * bereits durch `safe_string()` gelaufener Pfad-String, den
 * `layout_menu_items.js` unmittelbar zuvor aus demselben Menue gelesen hat.
 *
 * **Warum der Pfad und nicht Index oder Koordinate:** Beide zeigen ins Leere,
 * wenn sich das Menue zwischen Lesen und Klicken neu aufbaut -- und zwar auf
 * eine benachbarte Zeile, nicht ins Nichts. Der Nachbar von "Umbenennen..."
 * ist "Chartdaten herunterladen...", darueber "Kopie erstellen...". Der
 * Pfadvergleich sucht dagegen neu und findet entweder die richtige Zeile oder
 * gar keine.
 *
 * **Eindeutigkeit wird hier erneut geprueft**, nicht nur beim Lesen: erst zum
 * Klickzeitpunkt ist sie aussagekraeftig. Kein oder mehr als ein Treffer
 * heisst Fehlschlag ohne Klick. Ein leerer Pfad wird abgewiesen -- er passt
 * auf alle Eintraege ohne Icon zugleich ("Layout speichern" traegt keins).
 */
(() => {
  try {
    const wanted = __ICON_PATH__;
    if (!wanted) {
      return { ok: false, reason: "empty_icon_path" };
    }
    const container = document.querySelectorAll('[data-qa-id="popup-menu-container"]');
    if (container.length !== 1) {
      return { ok: false, reason: "menu_container_not_unique", count: container.length };
    }
    const items = container[0].querySelectorAll('[data-role="menuitem"]');
    const treffer = [];
    for (let i = 0; i < items.length; i++) {
      const paths = [];
      items[i].querySelectorAll("svg path").forEach((p) => {
        paths.push(p.getAttribute("d") || "");
      });
      if (paths.join("|") === wanted) {
        treffer.push(items[i]);
      }
    }
    if (treffer.length === 0) {
      return { ok: false, reason: "menu_item_not_found" };
    }
    if (treffer.length > 1) {
      return { ok: false, reason: "menu_item_ambiguous", count: treffer.length };
    }
    if (treffer[0].getAttribute("aria-disabled") === "true") {
      return { ok: false, reason: "menu_item_disabled" };
    }
    treffer[0].click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
