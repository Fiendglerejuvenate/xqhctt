// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Wählt eine Bedingungsart im (bereits geöffneten) Operator-Dropdown des
 * Alarm-Dialogs -- sucht sowohl unter den drei Schnellzugriffs-Optionen
 * (`[data-qa-id="primary-operator-dropdown-item"]`: Kreuzend, Aufwärts
 * kreuzend, Abwärts kreuzend) als auch unter den erst nach "Mehr
 * anzeigen" sichtbaren weiteren Optionen
 * (`[data-qa-id="secondary-operator-dropdown-item"]`: u. a. Größer als,
 * Kleiner als) -- EINE Suche über nur eine der beiden Kennungen findet
 * "Größer als"/"Kleiner als" NIE (gemessen 28.07.2026).
 *
 * Text-Vergleich statt Selektor, weil es keinen lokalisierungsunabhängigen
 * Marker je Option gibt (gemessene Grenze, kein neues Risiko). __LABEL__
 * ist bereits durch `safe_string()` gelaufen (deutscher Anzeigetext, z. B.
 * "Kleiner als").
 */
(() => {
  try {
    const target = __LABEL__.trim();
    const items = document.querySelectorAll(
      '[data-qa-id="primary-operator-dropdown-item"], [data-qa-id="secondary-operator-dropdown-item"]'
    );
    for (const item of items) {
      if (item.textContent.trim() === target) {
        item.click();
        return { ok: true };
      }
    }
    return { ok: false, reason: "option_not_found" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
