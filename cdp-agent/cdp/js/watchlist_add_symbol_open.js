// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt den "Symbol hinzufügen"-Knopf im Kopf der aktiven Beobachtungsliste
 * (`[data-name="add-symbol-button"]`) -- öffnet den Symbolsuche-Dialog.
 * Setzt ein bereits geöffnetes Watchlist-Panel voraus.
 */
(() => {
  try {
    const btn = document.querySelector('[data-name="add-symbol-button"]');
    if (!btn) {
      return { ok: false, reason: "add_symbol_button_not_found" };
    }
    btn.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
