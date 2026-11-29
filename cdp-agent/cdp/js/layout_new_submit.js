// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Bestaetigt den "Layout erstellen"-Dialog (`layout_new_and_activate`) --
 * legt das Layout in der TradingView-Cloud an und oeffnet es (Checkbox
 * "In neuem Tab oeffnen" ist per Vorgabe angehakt, gemessen 22.07.2026,
 * wird hier bewusst nicht angefasst) in einem NEUEN Tab.
 *
 * NUR ueber den Mock-Test aufgerufen (kein verlaesslicher
 * Loeschweg fuer angelegte Cloud-Layouts gefunden -- der Live-Test bricht vor
 * diesem Schritt ab, s. `layout_new_cancel.js`).
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="create-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const button = dialog.querySelector('button[data-qa-id="save-btn"]');
    if (!button) {
      return { ok: false, reason: "save_button_not_found" };
    }
    button.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
