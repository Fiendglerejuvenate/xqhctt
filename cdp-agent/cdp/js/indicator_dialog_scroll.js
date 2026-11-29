// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Scrollt die Ergebnisspalte des GEOEFFNETEN Indikator-Dialogs um ein
 * Sichtfenster weiter -- die Voraussetzung dafuer, ueberhaupt an Treffer
 * heranzukommen, die nicht im ersten Fenster stehen.
 *
 * Der Scroll-Container traegt einen hash-generierten Klassennamen
 * (`listContainer-xwSDgy2h`, gemessen 02.08.2026) und ist damit KEIN
 * stabiler Anker. Gesucht wird er stattdessen ueber seine Eigenschaft: das
 * erste Element im Dialog, das ueberhaupt scrollbar ist (`scrollHeight`
 * deutlich groesser als `clientHeight`) und gross genug fuer eine Liste ist.
 * Das ist locale- und versionsfrei.
 *
 * Ein Fenster (`clientHeight`) je Aufruf, nicht bis zum Ende: der Nutzer
 * blaettert, das Tool nimmt ihm das Blaettern nicht ab -- eigenstaendiges
 * Durchscrollen ist ausdruecklich nicht gewollt.
 *
 * `at_end`/`at_start` melden, ob weitergeblaettert werden kann. Gemessen
 * wird NACH dem Setzen von `scrollTop`, weil der Browser den Wert am Rand
 * kappt -- die tatsaechlich erreichte Position steht in `scroll_top`.
 *
 * __DIRECTION__ ist "down" oder "up", bereits durch
 * `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="indicators-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    let container = null;
    const kandidaten = dialog.querySelectorAll("*");
    for (let i = 0; i < kandidaten.length; i++) {
      const el = kandidaten[i];
      if (el.scrollHeight > el.clientHeight + 5 && el.clientHeight > 100) {
        container = el;
        break;
      }
    }
    if (!container) {
      return { ok: false, reason: "result_list_not_scrollable" };
    }

    const vorher = container.scrollTop;
    const schritt = container.clientHeight;
    container.scrollTop = __DIRECTION__ === "up" ? vorher - schritt : vorher + schritt;

    return {
      ok: true,
      moved: container.scrollTop !== vorher,
      scroll_top: container.scrollTop,
      scroll_height: container.scrollHeight,
      client_height: container.clientHeight,
      at_start: container.scrollTop <= 0,
      at_end: container.scrollTop + container.clientHeight >= container.scrollHeight - 1,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
