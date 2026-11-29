// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Prueft, ob einer von TradingViews "Ungespeicherte Aenderungen"-Dialogen
 * offen ist (`pine_compile` -- gemessen 23.07.2026 gegen die
 * deutschsprachige Oberflaeche, per Screenshot entdeckt; spaeter um den
 * zweiten Dialogtyp erweitert).
 *
 * **Typ 1, `[data-name="confirm-dialog"]`** ("Dieses Script speichern, bevor
 * Sie es hinzufuegen?"): erscheint, wenn die Editor-Session bereits an ein
 * gespeichertes Cloud-Skript gebunden ist (s. `pine_save.py`-Moduldocstring)
 * UND der Inhalt seit dem letzten Speichern geaendert wurde -- ein Klick auf
 * "Dem Chart hinzufuegen" legt dann NICHTS auf den Chart, sondern zeigt
 * zuerst diesen Dialog. Der hervorgehobene VORGABE-Knopf ist "Speichern"
 * (`data-qa-id="yes-btn"`) und wuerde das gebundene Cloud-Skript
 * ueberschreiben.
 *
 * **Typ 2, `[data-name="warning-dialog"]`** ("Das Script speichern, bevor Sie
 * ein neues oeffnen?", live reproduziert 25.07.2026): erscheint,
 * wenn bei ungespeicherten Aenderungen im Oeffnen-Dialog
 * (`[data-name="open-user-script-dialog"]`) ein Skript ausgewaehlt wird.
 * Zuvor kannte dieser Baustein ihn NICHT und meldete `present:false`,
 * waehrend der Dialog sichtbar offenstand -- damit lief `pine_save`s
 * Absicherung gegen einen ueberlagernden Speichern-Dialog fuer ihn ins Leere.
 *
 * **Achtung, die `data-qa-id`-Werte bedeuten je Dialog etwas anderes:**
 *
 *   confirm-dialog:  yes-btn = "Speichern"  | no-btn     = "Abbrechen"
 *   warning-dialog:  ok-btn  = "Speichern"  | cancel-btn = "Abbrechen"
 *                    (zusaetzlich dontSave-btn = "Nicht speichern")
 *
 * Deshalb traegt das Ergebnis den erkannten Typ mit -- der Abbrechen-Weg
 * (`pine_editor_unsaved_dialog_cancel.js`) braucht ihn, um nicht den falschen
 * Knopf zu treffen.
 */
(() => {
  try {
    const confirmDialog = document.querySelector('[data-name="confirm-dialog"]');
    if (confirmDialog) {
      return { ok: true, present: true, dialog_type: "confirm-dialog" };
    }
    const warningDialog = document.querySelector('[data-name="warning-dialog"]');
    if (warningDialog) {
      return { ok: true, present: true, dialog_type: "warning-dialog" };
    }
    return { ok: true, present: false, dialog_type: null };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
