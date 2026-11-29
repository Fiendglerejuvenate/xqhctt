// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schliesst den Pine-Editor-Dialog (`tools/pine_common.close_editor`).
 *
 * `[data-name="pine-dialog"]` (der Dialog selbst) ist lokalisierungsunabhaengig,
 * sein Schliessen-Button aber nicht -- er traegt kein `data-name`, nur ein
 * lokalisiertes `aria-label`/`title` ("Schliessen"). Der umschliessende
 * Container war frueher ueber eine gehashte CSS-Modul-Klasse gefunden --
 * TradingView rotiert diese zwischen Deploys (live widerlegt 28.07.2026:
 * `.buttons-IedWfkri` existiert nicht mehr, derselbe Container heisst jetzt
 * `.buttons-ITRSDHoo`, unveraendert zwei Buttons "Feld zusammenklappen" und
 * "Schliessen"). Deshalb kein Klassenname mehr, sondern ein rein
 * struktureller Anker: dieser Container ist -- in Dokumentreihenfolge --
 * das ERSTE `div` im Dialog mit mindestens zwei direkten `<button>`-Kindern
 * (die naechste Kandidatengruppe, die Editor-Werkzeugleiste, liegt im DOM
 * dahinter). Der LETZTE Button in diesem Container ist der Anker (kein
 * Text). Escape schliesst den Dialog NICHT (gemessen, anders als beim
 * Indikator-Dialog).
 *
 * Best-effort: wirft nie, ein bereits geschlossener Dialog ist kein Fehler --
 * genau wie `indicator_dialog.close_dialog()`.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="pine-dialog"]');
    if (!dialog) {
      return { ok: true, closed: "already" };
    }
    const container = Array.from(dialog.querySelectorAll("div")).find(
      (el) => Array.from(el.children).filter((child) => child.tagName === "BUTTON").length >= 2
    );
    if (!container) {
      return { ok: false, reason: "close_container_not_found" };
    }
    const buttons = container.querySelectorAll("button");
    if (buttons.length === 0) {
      return { ok: false, reason: "close_button_not_found" };
    }
    buttons[buttons.length - 1].click();
    return { ok: true, closed: "clicked" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
