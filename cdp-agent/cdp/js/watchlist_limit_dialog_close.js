// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Erkennt und schließt TradingViews Eintragslimit-Warnung beim Hinzufügen zur
 * aktiven Beobachtungsliste (`[data-name="warning-dialog"]`, live reproduziert
 * 29.07.2026 an `zz_test_grosse_liste` bei 1000 Einträgen -- Symbole UND
 * Trennzeichen zusammengezählt): "Die Watchlist kann keine weiteren Einträge
 * mehr aufnehmen [...]". GLEICHER `data-name`-Anker wie die "Ungespeicherte
 * Änderungen"-Dialoge des Pine-Editors (`pine_editor_unsaved_dialog_state.
 * js`) -- generisch, deshalb NUR innerhalb des Watchlist-Zugabezyklus
 * aufgerufen (`tools/watchlist_write.py:_add_symbols()`), nie standalone.
 *
 * GEMESSEN (29.07.2026, `zz_test_grosse_liste`): der Dialog trägt genau zwei
 * Knöpfe -- `[data-qa-id="ok-btn"]` ("Ok") und einen unbenannten Schließen-
 * Knopf (kein `data-qa-id`, Text "close"). Ein synthetisches `element.
 * click()` auf `ok-btn` schließt den Dialog zuverlässig (DOM-Scan direkt
 * danach: 0 Treffer für `[data-name="warning-dialog"]`) -- ANDERS als der
 * Bestätigungsdialog derselben Tool-Gruppe (`watchlist_confirm_dialog_
 * button_rect.js`), der dafür Rect + echten CDP-Mausklick braucht. Ein
 * zweiter Zugabeversuch direkt danach lief ungestört weiter, kein Rest.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="warning-dialog"]');
    if (!dialog) {
      return { ok: true, present: false, closed: false };
    }
    const okBtn = dialog.querySelector('[data-qa-id="ok-btn"]');
    if (!okBtn) {
      return { ok: false, reason: "ok_button_not_found", present: true };
    }
    okBtn.click();
    return { ok: true, present: true, closed: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
