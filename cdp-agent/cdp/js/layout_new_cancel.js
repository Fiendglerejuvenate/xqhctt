// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Bricht den "Layout erstellen"-Dialog ab, ohne etwas anzulegen
 * (`layout_new_and_activate`) -- `[data-name="close"]` ist lokalisierungsunabhaengig
 * (gemessen 22.07.2026), Escape schliesst denselben Dialog ebenfalls
 * zuverlaessig (anders als beim Bestand keine CDP-Input-Domain noetig, ein
 * `.click()` genuegt hier).
 *
 * Best-effort: wirft nie, ein bereits geschlossener Dialog ist kein Fehler.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="create-dialog"]');
    if (!dialog) {
      return { ok: true, closed: "already" };
    }
    const button = dialog.querySelector('[data-name="close"]');
    if (!button) {
      return { ok: false, reason: "close_button_not_found" };
    }
    button.click();
    return { ok: true, closed: "clicked" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
