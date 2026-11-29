// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Listet die Eintraege des geoeffneten Pine-Titelmenues -- mit ihrem
 * Icon-Vektorpfad als sprachunabhaengigem Erkennungsmerkmal, ihren
 * nicht-textlichen Ankern und ihrer Bildschirmlage.
 *
 * **Warum der Icon-Pfad:** Nur vier der Eintraege tragen ueberhaupt einen
 * nicht-textlichen Anker (`aria-keyshortcuts` bei Speichern/Oeffnen,
 * `data-qa-id="move-to-bottom"`, `aria-haspopup="menu"` bei "Neu
 * erstellen"). Die drei wichtigen -- Kopie erstellen, Umbenennen,
 * Versionshistorie -- tragen weder `data-name` noch `data-qa-id` noch ein
 * Tastenkuerzel. Ihr `aria-label` existiert, ist aber lokalisiert und
 * taugt damit nicht als Anker (Projektregel: nie ueber lokalisierten Text).
 * Der SVG-Pfad ihres Icons dagegen ist in de_DE und en identisch -- am
 * 31.07.2026 durch Sprachumstellung an derselben Oberflaeche gegengemessen.
 *
 * **Warum keine Position:** Der Eintrag "Convert code to v5..." erscheint
 * NUR bei Pine-v4-Skripten und verschiebt alles hinter sich um eine
 * Stelle. Dieselbe Messung zeigte das Menue einmal mit 8 und einmal mit 7
 * Eintraegen -- die Icon-Signaturen blieben gleich, die Indizes nicht. Ein
 * Positionsanker waere genau daran gebrochen.
 *
 * Die Bewertung (welcher Eintrag ist gemeint, ist er eindeutig) faellt
 * bewusst NICHT hier, sondern im Python-Aufrufer: dort ist sie gegen
 * gespeicherte Antworten testbar.
 */
(() => {
  try {
    const items = document.querySelectorAll('[role="menuitem"]');
    const entries = [];
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      const paths = [];
      item.querySelectorAll("svg path").forEach((p) => {
        paths.push(p.getAttribute("d") || "");
      });
      const rect = item.getBoundingClientRect();
      entries.push({
        index: i,
        icon_path: paths.join("|"),
        qa_id: item.getAttribute("data-qa-id"),
        key_shortcuts: item.getAttribute("aria-keyshortcuts"),
        has_popup: item.getAttribute("aria-haspopup"),
        disabled: item.getAttribute("aria-disabled") === "true",
        x: rect.x + rect.width / 2,
        y: rect.y + rect.height / 2,
      });
    }
    return { ok: true, entries: entries };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
