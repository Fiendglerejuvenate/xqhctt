// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liefert die Bildschirm-Koordinaten des Schliessen-Knopfs des ERSTEN
 * offenen generischen Dialogs (s. `generic_dialog_state.js` --
 * `confirm-dialog` ist dort schon ausgeschlossen, dieser Baustein sieht ihn
 * nie). KEIN Klick hier drin -- `tests/dialog_guard.py` dispatcht einen
 * ECHTEN `Input.dispatchMouseEvent` auf die hier gelieferte Position
 * (Vorbild: echte Klicks sind in dieser Dialog-Familie an anderer Stelle
 * bereits als notwendig gemessen).
 *
 * **Tatsaechlicher Fehler der ersten Fassung (23.07.2026, Nacharbeit):**
 * nicht der Klick-Typ, sondern der SELEKTOR war falsch -- diese Datei suchte
 * nur `[data-name="close"]`, `open-user-script-dialog`s Kopfzeilen-Knopf
 * traegt aber `data-qa-id="close"` (gemessen: `<button ... data-qa-id=
 * "close">`, kein `data-name` am Button selbst). Der Knopf wurde dadurch nie
 * gefunden -- jede Runde lief ins Leere, unabhaengig vom Klick-Mechanismus.
 * Beide Attribut-Varianten werden deshalb geprueft.
 */
(() => {
  const btn = document.querySelector('[data-dialog-name] [data-name="close"], [data-dialog-name] [data-qa-id="close"]');
  if (!btn) {
    return { ok: false, reason: "close_button_not_found" };
  }
  const rect = btn.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) {
    return { ok: false, reason: "close_button_not_visible" };
  }
  return { ok: true, x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
})();
