// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Zustand des "Skript speichern"-Namensdialogs (`pine_save`).
 * `[data-name="rename-dialog"]` und die Buttons
 * `data-qa-id="save-btn"`/`"cancel-btn"` sind lokalisierungsunabhaengig
 * (gemessen 23.07.2026 gegen de_DE). `save-btn` traegt
 * `aria-disabled="true"`, solange das Namensfeld leer ist -- gemessen, nicht
 * angenommen.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="rename-dialog"]');
    if (!dialog || dialog.offsetParent === null) {
      return { ok: true, present: false };
    }
    const saveBtn = dialog.querySelector('[data-qa-id="save-btn"]');
    const input = dialog.querySelector("input");
    return {
      ok: true,
      present: true,
      save_disabled: saveBtn ? saveBtn.getAttribute("aria-disabled") === "true" : null,
      input_value: input ? input.value : null,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
