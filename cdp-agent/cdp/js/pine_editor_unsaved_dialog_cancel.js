// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schliesst einen von TradingViews "Ungespeicherte Aenderungen"-Dialogen
 * AUSSCHLIESSLICH ueber dessen Abbrechen-Knopf (`pine_compile`; spaeter um
 * den zweiten Dialogtyp erweitert) -- NIEMALS ueber den
 * jeweiligen Speichern-Knopf, der ein gebundenes Cloud-Skript ueberschreiben
 * wuerde.
 *
 * Der Abbrechen-Knopf heisst je Dialog ANDERS (gemessen, s.
 * `pine_editor_unsaved_dialog_state.js`):
 *
 *   [data-name="confirm-dialog"]  -> no-btn      ("Abbrechen"), yes-btn = Speichern
 *   [data-name="warning-dialog"]  -> cancel-btn  ("Abbrechen"), ok-btn  = Speichern
 *
 * Deshalb wird der Knopf je Dialogtyp fest zugeordnet und NIE quer gesucht --
 * ein `querySelector` ueber beide Namen koennte im falschen Dialog den
 * Speichern-Knopf treffen. Der dritte Knopf des `warning-dialog` ("Nicht
 * speichern", `dontSave-btn`) wird bewusst NICHT geklickt: er verwirft die
 * Aenderungen des Nutzers und setzt den Oeffnen-Vorgang fort -- beides
 * Wirkungen, die dieser Baustein nicht herbeifuehren darf.
 *
 * Wird der Abbrechen-Knopf nicht sicher gefunden, wird NICHTS geklickt --
 * im Zweifel scheitern statt raten.
 */
(() => {
  try {
    const variants = [
      { name: "confirm-dialog", cancel: '[data-qa-id="no-btn"]' },
      { name: "warning-dialog", cancel: '[data-qa-id="cancel-btn"]' },
    ];
    for (let i = 0; i < variants.length; i++) {
      const dialog = document.querySelector(`[data-name="${variants[i].name}"]`);
      if (!dialog) {
        continue;
      }
      const cancelBtn = dialog.querySelector(variants[i].cancel);
      if (!cancelBtn) {
        return { ok: false, reason: "cancel_button_not_found", dialog_type: variants[i].name };
      }
      cancelBtn.click();
      return { ok: true, closed: "clicked", dialog_type: variants[i].name };
    }
    return { ok: true, closed: "already", dialog_type: null };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
