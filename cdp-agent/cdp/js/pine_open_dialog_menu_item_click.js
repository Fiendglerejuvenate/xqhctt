// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt im geoeffneten Titel-Menue den Eintrag "Skript oeffnen...".
 *
 * Der Menuepunkt traegt weder `data-name` noch `data-qa-id` (gemessen
 * 23.07.2026) -- verankert wird deshalb ueber `aria-keyshortcuts="Ctrl+O"`.
 * Das ist ein Tastenkuerzel, kein Anzeigetext, und damit ebenso
 * lokalisierungsunabhaengig wie ein `data-name` (nie ueber lokalisierten
 * Text als Anker). Derselbe Anker ist bereits im Loeschhelfer
 * der Live-Tests in Gebrauch.
 *
 * Fehlt der Eintrag (Menue noch nicht offen, oder TradingView hat es
 * umgebaut), wird NICHTS geklickt -- kein Rateversuch auf einen
 * Nachbareintrag, dessen Nachbarn "Speichern" und "Loeschen" heissen.
 */
(() => {
  try {
    const item = document.querySelector('[aria-keyshortcuts="Ctrl+O"]');
    if (!item) {
      return { ok: false, reason: "open_item_not_found" };
    }
    if (item.getAttribute("aria-disabled") === "true") {
      return { ok: false, reason: "open_item_disabled" };
    }
    item.click();
    return { ok: true, clicked: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
