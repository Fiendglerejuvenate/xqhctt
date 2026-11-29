// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Oeffnet TradingViews Layout-Menue (`layout_rename`) ueber den Knopf in der
 * Kopfzeile -- `[data-name="save-load-menu"]`, ein Attribut-Anker ohne
 * Build-Hash im Namen.
 *
 * **Der Knopf schaltet um, er oeffnet nicht.** Ein Klick auf ein bereits
 * offenes Menue schliesst es wieder. Der Aufrufer stellt deshalb VOR diesem
 * Baustein fest, dass kein Menue offen ist (`layout_menu_items.js` meldet
 * die Zahl der Container); hier wird nur geklickt.
 *
 * Der Menue-Inhalt steht danach nicht zwingend im naechsten CDP-Roundtrip im
 * DOM -- das Popup entsteht per React-State-Update im Portal
 * `#overlap-manager-root` (gemessen 18.08.2026). Der Aufrufer pollt.
 */
(() => {
  try {
    const btn = document.querySelector('[data-name="save-load-menu"]');
    if (!btn) {
      return { ok: false, reason: "menu_button_not_found" };
    }
    btn.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
