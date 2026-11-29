// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt einen Eintrag im geöffneten Kopfzeilen-Menü der Beobachtungsliste,
 * gefunden über den exakten Vektorpfad seines Icons. `__ICON_PATH__` ist ein
 * bereits durch `safe_string()` gelaufener Pfad-String, den
 * `watchlist_menu_items.js` unmittelbar zuvor aus demselben Menü gelesen
 * hat.
 *
 * **Warum der Pfad und nicht Index oder Koordinate:** Beide zeigen ins
 * Leere, wenn sich das Menü zwischen Lesen und Klicken neu aufbaut oder
 * scrollt -- und zwar auf eine benachbarte Zeile, nicht ins Nichts. Der
 * Pfadvergleich sucht dagegen neu und findet entweder die richtige Zeile
 * oder gar keine.
 *
 * **Eindeutigkeit wird hier erneut geprüft**, nicht nur beim Lesen: die
 * Prüfung ist erst zum Klickzeitpunkt aussagekräftig. Kein oder mehr als
 * ein Treffer heißt Fehlschlag ohne Klick -- der Nachbar von "Liste
 * löschen" ist "Abschnitt hinzufügen", und ein Fehlgriff wäre nicht
 * harmlos. Ein leerer Pfad wird abgewiesen, weil er auf alle Einträge ohne
 * Icon zugleich passen würde ("Liste teilen" trägt keins).
 */
(() => {
  try {
    const wanted = __ICON_PATH__;
    if (!wanted) {
      return { ok: false, reason: "empty_icon_path" };
    }
    const container = document.querySelector('[data-qa-id="active-watchlist-menu"]');
    if (!container) {
      return { ok: false, reason: "menu_container_not_found" };
    }
    const items = container.querySelectorAll('[data-role="menuitem"]');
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
