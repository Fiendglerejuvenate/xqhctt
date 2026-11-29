/*
 * Klickt "Anwenden" (`[data-qa-id="submit"]`) in einem der beiden
 * Alarm-Unterdialoge (Nachricht, Benachrichtigungen) -- MIT Vorprüfung,
 * dass genau der erwartete Unterdialog-Container gerade offen ist
 * (`__CONTAINER__`, z. B. "alerts-message-edit-dialog"), statt blind den
 * ersten `[data-qa-id="submit"]` im Dokument zu klicken (nur EIN
 * Unterdialog ist je Zeitpunkt offen, gemessen 28.07.2026 -- die
 * Vorprüfung schützt trotzdem gegen einen Aufrufer-Fehler in der
 * Reihenfolge).
 *
 * __CONTAINER__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  try {
    const container = document.querySelector(`[data-qa-id=${JSON.stringify(__CONTAINER__)}]`);
    if (!container) {
      return { ok: false, reason: "subdialog_not_open" };
    }
    const btn = container.querySelector('[data-qa-id="submit"]');
    if (!btn) {
      return { ok: false, reason: "submit_not_found" };
    }
    btn.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
