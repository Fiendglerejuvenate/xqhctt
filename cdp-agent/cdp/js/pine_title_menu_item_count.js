// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Zaehlt die aktuell sichtbaren Eintraege des Skript-Titelmenues
 * (`[role="menuitem"]`) -- reiner Lesezugriff, kein Klick. Der Titel-Knopf
 * TOGGELT das Menue bei wiederholtem Klick (anders als der
 * Editor-Oeffnen-Button); vor jedem Oeffnen-Versuch wird deshalb erst
 * geprueft, ob schon etwas offen steht.
 */
(() => {
  try {
    return { ok: true, count: document.querySelectorAll('[role="menuitem"]').length };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
