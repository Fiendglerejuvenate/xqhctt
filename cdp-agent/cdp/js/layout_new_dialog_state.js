// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Zustand des "Layout erstellen"-Dialogs (`layout_new_and_activate`):
 * offen ja/nein und ob der "Erstellen"-Button (durch getippten Namen) aktiv
 * geworden ist (`data-qa-id="save-btn"`, `aria-disabled` faellt weg, sobald
 * das Namensfeld nicht leer ist -- gemessen 22.07.2026).
 *
 * Wirft nie: liefert `open:false`, wenn der Dialog nicht (mehr) da ist.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="create-dialog"]');
    if (!dialog) {
      return { ok: true, open: false };
    }
    const button = dialog.querySelector('button[data-qa-id="save-btn"]');
    const enabled = Boolean(button) && button.getAttribute("aria-disabled") !== "true" && !button.disabled;
    return { ok: true, open: true, create_enabled: enabled };
  } catch (error) {
    return { ok: false, error: String(error) };
  }
})();
