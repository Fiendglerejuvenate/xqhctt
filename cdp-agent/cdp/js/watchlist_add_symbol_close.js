// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schließt den "Symbol hinzufügen"-Dialog über seinen Schließen-Knopf
 * (gemessen 27.07.2026: weder synthetisches noch echtes CDP-Escape schließt
 * diesen Dialog).
 *
 * Der Dialog trägt `[data-name="watchlist-symbol-search-dialog"]`, sein X
 * den generischen Dialog-Anker `[data-qa-id="close"]` -- beide sprachfrei
 * (gemessen 31.07.2026). Der frühere Weg suchte stattdessen die
 * Überschrift "Symbol hinzufügen" per Textvergleich und kletterte von dort
 * bis zu acht Ebenen aufwärts zum ersten `button`-Nachfahren; er brach bei
 * englischer Oberfläche und hätte nach einem Umbau irgendeinen Knopf
 * getroffen.
 *
 * Die Suche läuft bewusst über den Dialog-Container statt direkt auf
 * `[data-qa-id="close"]`: der Anker ist generisch und gehört anderen
 * Dialogen genauso.
 *
 * Best-effort: ein offen bleibender Dialog ist kein Datenrisiko (die
 * Symbole selbst werden über die Symbolliste vor/nach dem Eingriff
 * verifiziert, nicht über den Dialogzustand) -- ein Fehlschlag hier meldet
 * `ok:false`, bricht den Aufrufer aber nicht ab.
 *
 * `__RESTORE_FILTER__`: `id` des Kategorie-Reiters, der vor dem Hinzufuegen
 * aktiv war (s. `watchlist_add_symbol_type.js`) -- leer, wenn nichts
 * zurueckgesetzt wurde. Wird VOR dem Schliessen wieder angeklickt; Vergleich
 * ueber `tab.id`, nicht als CSS-Selektor, weil ids wie `bitcoin,crypto`
 * Sonderzeichen tragen.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="watchlist-symbol-search-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_found" };
    }
    const restoreFilter = __RESTORE_FILTER__;
    if (restoreFilter) {
      const tab = Array.from(dialog.querySelectorAll('[role="tab"]')).find((t) => t.id === restoreFilter);
      if (tab) {
        tab.click();
      }
    }
    const btn = dialog.querySelector('[data-qa-id="close"]');
    if (!btn) {
      return { ok: false, reason: "close_button_not_found" };
    }
    btn.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
