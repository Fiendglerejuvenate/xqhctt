// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Liest TradingViews Loesch-Rueckfrage (`[data-name="confirm-dialog"]`),
 * OHNE zu klicken. Gemessen 02.08.2026: nach dem Klick auf "Entfernen" im
 * Oeffnen-Dialog erscheint sie mit dem Text "Dies wird Ihr Script
 * \"<name>\" permanent loeschen ..." und zwei Knoepfen,
 * `[data-qa-id="yes-btn"]` (Loeschen) und `[data-qa-id="no-btn"]`
 * (Abbrechen) -- die qa-ids sind sprachunabhaengig, der Text nicht.
 *
 * Der Dialogtext NENNT den Namen des betroffenen Skripts. Das ist die
 * letzte Gelegenheit, das Ziel gegenzupruefen, bevor unwiderruflich
 * geloescht wird -- `pine_delete.py` wertet ihn genau dafuer aus.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="confirm-dialog"]');
    if (!dialog) {
      return { ok: true, present: false };
    }
    return {
      ok: true,
      present: true,
      text: (dialog.textContent || "").trim(),
      has_yes: !!dialog.querySelector('[data-qa-id="yes-btn"]'),
      has_no: !!dialog.querySelector('[data-qa-id="no-btn"]'),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
