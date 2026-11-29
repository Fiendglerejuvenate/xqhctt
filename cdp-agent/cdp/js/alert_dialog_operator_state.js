// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den aktuell angezeigten Bedingungstext (z. B. "Kreuzend", "Kleiner
 * als") und den Aufklapp-Zustand des Operator-Dropdowns im geöffneten
 * Alarm-Dialog -- Rückmeldung für den Aufrufer, ob eine Auswahl
 * tatsächlich griff und das Menü wieder zu ist (ein offenes Dropdown
 * überlagert den Dialog-Footer, s. Moduldocstring `tools/alert_write.py`).
 */
(() => {
  try {
    const dialog = document.querySelector('[data-qa-id="alerts-create-edit-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const drop = dialog.querySelector('[data-qa-id="operator-dropdown"]');
    if (!drop) {
      return { ok: false, reason: "dropdown_not_found" };
    }
    return {
      ok: true,
      text: drop.textContent.trim(),
      expanded: drop.getAttribute("aria-expanded") === "true",
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
