// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Speicher-Status nach einem Save-Versuch (`pine_save`)
 * -- Kriterium "wirklich gespeichert", nicht "Klick abgesetzt"
 * (Verifikations-Pattern: Zustand nachlesen statt dem Klick zu glauben).
 *
 * `pine-script-save-button` traegt einen Klassen-Token, der mit "unsaved"
 * beginnt, solange ungespeicherte Aenderungen bestehen (gemessen 23.07.2026:
 * "unsaved-fF7iXGw2" -- der Hash-Teil ist ein CSS-Modul-Suffix und kann sich
 * mit jedem TradingView-Deploy aendern, deshalb Praefix-Vergleich statt
 * exaktem String).
 */
(() => {
  try {
    const title = document.querySelector('[data-qa-id="pine-script-title-button"]');
    const saveBtn = document.querySelector('[data-qa-id="pine-script-save-button"]');
    const dialog = document.querySelector('[data-name="rename-dialog"]');
    let unsaved = null;
    if (saveBtn) {
      unsaved = false;
      for (let i = 0; i < saveBtn.classList.length; i++) {
        if (saveBtn.classList[i].indexOf("unsaved") === 0) {
          unsaved = true;
          break;
        }
      }
    }
    return {
      ok: true,
      title: title ? title.textContent.trim() : null,
      unsaved: unsaved,
      dialog_open: !!(dialog && dialog.offsetParent !== null),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
