/*
 * Klickt den Pine-Editor-Toggle-Button (`tools/pine_common.ensure_editor_open`).
 * `data-name="pine-dialog-button"` ist lokalisierungsunabhaengig (gemessen
 * 23.07.2026 gegen die deutschsprachige Oberflaeche). Kein Toggle-Verhalten:
 * ein zweiter Klick bei bereits offenem Editor schliesst ihn NICHT (gemessen)
 * -- `ensure_editor_open()` prueft deshalb vorher `is_editor_open()` und
 * klickt nur, wenn wirklich zu.
 */
(() => {
  try {
    const btn = document.querySelector('[data-name="pine-dialog-button"]');
    if (!btn) {
      return { ok: false, reason: "button_not_found" };
    }
    btn.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
