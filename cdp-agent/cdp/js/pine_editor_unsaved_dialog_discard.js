// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Beantwortet TradingViews "Ungespeicherte Aenderungen"-Rueckfrage im
 * `warning-dialog` MIT "Nicht speichern" (`dontSave-btn`) -- verwirft den
 * lokalen Entwurf bewusst, OHNE etwas zu speichern.
 *
 * Ausschliesslich fuer eine UNGEBUNDENE Editor-Session vorgesehen: dort kann
 * kein Cloud-Skript ueberschrieben werden, "Nicht speichern" verwirft nur
 * lokal ungespeicherten Text. Der `confirm-dialog` (erscheint bei einer
 * GEBUNDENEN Session) kennt diesen Knopf nicht und wird hier bewusst nicht
 * behandelt -- dort bleibt es beim Abbrechen (s.
 * `pine_editor_unsaved_dialog_cancel.js`).
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="warning-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_found" };
    }
    const btn = dialog.querySelector('[data-qa-id="dontSave-btn"]');
    if (!btn) {
      return { ok: false, reason: "dont_save_button_not_found" };
    }
    btn.click();
    return { ok: true, clicked: "dontSave" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
