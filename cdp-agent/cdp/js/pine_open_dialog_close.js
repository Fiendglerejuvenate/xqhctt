// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schliesst TradingViews Oeffnen-Dialog ueber dessen Kopfzeilen-Knopf.
 *
 * Der Knopf traegt `data-qa-id="close"`, NICHT `data-name="close"`
 * (live gemessen -- der alte Selektor traf nichts und liess den
 * Dialog nach jedem Vorgang offen stehen). `data-name` bleibt als
 * Rueckfallebene stehen, falls TradingView es nachtraegt. Escape schliesst
 * diesen Dialog nicht zuverlaessig.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="open-user-script-dialog"]');
    if (!dialog) {
      return { ok: true, closed: "already" };
    }
    const btn = dialog.querySelector('[data-qa-id="close"]') || dialog.querySelector('[data-name="close"]');
    if (!btn) {
      return { ok: false, reason: "close_button_not_found" };
    }
    btn.click();
    return { ok: true, closed: "clicked" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
