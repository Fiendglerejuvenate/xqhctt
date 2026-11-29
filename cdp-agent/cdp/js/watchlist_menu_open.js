// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt den Kopfzeilen-Knopf der aktiven Beobachtungsliste
 * (`[data-name="watchlists-button"]`), der das Dropdown-Menü öffnet
 * ("Liste öffnen…", "Neue Liste erstellen", "Liste löschen", ...). Setzt
 * ein bereits geöffnetes Watchlist-Panel voraus.
 */
(() => {
  try {
    const btn = document.querySelector('[data-name="watchlists-button"]');
    if (!btn) {
      return { ok: false, reason: "watchlists_button_not_found" };
    }
    btn.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
