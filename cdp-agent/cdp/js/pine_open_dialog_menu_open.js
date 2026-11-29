// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Oeffnet das Menue des Skript-Titel-Knopfes im Pine-Editor --
 * erster Schritt zu TradingViews Oeffnen-Dialog ("Skript oeffnen...", der
 * einzige gemessene Weg, der die Editor-Session tatsaechlich an ein
 * bestehendes Skript BINDET, s. `tools/pine_bind.py`).
 *
 * Der Titel-Knopf traegt `data-qa-id="pine-script-title-button"` (gemessen
 * 23.07.2026, lokalisierungsunabhaengig). Sein TEXT ist untauglich als Anker
 * -- bei ungebundener Session steht dort der lokalisierte Platzhalter
 * "Unbenanntes Skript" (s. `pine_editor_binding_state.js`).
 *
 * Ein synthetisches `click()` genuegt HIER (das Menue oeffnet sich damit
 * nachweislich, gemessen in `_delete_test_script_by_exact_name()`); nur die
 * AUSWAHL einer Zeile im Dialog braucht spaeter einen echten Mausklick.
 */
(() => {
  try {
    const titleBtn = document.querySelector('[data-qa-id="pine-script-title-button"]');
    if (!titleBtn) {
      return { ok: false, reason: "title_button_not_found" };
    }
    titleBtn.click();
    return { ok: true, clicked: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
