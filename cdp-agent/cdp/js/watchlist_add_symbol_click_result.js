/*
 * Klickt das Suchergebnis mit exakt passendem `data-symbol-name`
 * (case-insensitiver Vergleich) im geöffneten "Symbol hinzufügen"-Dialog --
 * jede Ergebniszeile ist `[data-name="symbol-search-dialog-content-item"]`
 * mit `data-symbol-name="BINANCE:BTCUSDT"` (voll qualifiziert), gemessen
 * 27.07.2026.
 *
 * FALLE (gemessen): ein normaler Enter-
 * Tastendruck OHNE echten Treffer fügt trotzdem den roh getippten
 * Suchstring als Symbol hinzu -- TradingView validiert das NICHT gegen
 * einen echten Treffer (ein unbekanntes Symbol landete so in der Liste,
 * obwohl die Ergebnisliste 0 Treffer zeigte). Der direkte Klick auf die
 * Ergebniszeile mit exakt passendem `data-symbol-name` ist deshalb der
 * einzige gemessene Weg, der garantiert nur einen ECHTEN Treffer
 * hinzufügt: kein Treffer -> kein Klick -> nichts wird hinzugefügt. Ein
 * synthetisches `.click()` genügt hier (anders als bei den
 * Bestätigungsdialogen).
 *
 * __SYMBOL__ ist bereits durch `safe_string()` gelaufen.
 */
(() => {
  try {
    const target = __SYMBOL__.toUpperCase();
    const items = document.querySelectorAll('[data-name="symbol-search-dialog-content-item"]');
    for (let i = 0; i < items.length; i++) {
      const name = (items[i].getAttribute("data-symbol-name") || "").toUpperCase();
      if (name === target) {
        items[i].click();
        return { ok: true };
      }
    }
    return { ok: false, reason: "no_exact_match" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
