// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Bedient TradingViews Loesch-Rueckfrage ueber ihre sprachunabhaengigen
 * qa-ids: `yes-btn` loescht endgueltig, `no-btn` bricht ab. Welcher geklickt
 * wird, entscheidet `pine_delete.py` -- dieser Baustein klickt nur, was
 * ihm gesagt wird, und meldet, wenn der Knopf fehlt.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="confirm-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "confirm_dialog_not_found" };
    }
    const button = dialog.querySelector('[data-qa-id="__BUTTON__"]');
    if (!button) {
      return { ok: false, reason: "button_not_found" };
    }
    button.click();
    return { ok: true, clicked: "__BUTTON__" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
