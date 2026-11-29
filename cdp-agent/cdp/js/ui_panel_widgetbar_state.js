// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Zustand des rechten Widgetbars (Watchlist/Alarme/...,
 * `ui_open_panel`). `[data-name="widgetbar-wrap"]` ist lokalisierungs-
 * unabhängig (gemessen 23.07.2026). Offen/zu wird über die tatsächliche
 * Breite gemessen (geschlossen ~45px nur Icon-Leiste, offen ~346px mit
 * Inhalt) -- CSS-Klassennamen sind gehashte CSS-Module-Bezeichner, kein
 * stabiler Anker. Welche Seite aktiv ist, wird über einen je Seite
 * eindeutigen Inhalts-Anker erkannt (`[data-name="tree"]` für Watchlist,
 * `[data-name="set-alert-button"]` für Alarme) -- ebenfalls
 * lokalisierungsunabhängig, kein Text.
 *
 * NACHTRAG (27.07.2026, Beobachtungsliste): `[data-name="tree"]` fehlt bei
 * einer LEEREN aktiven Liste komplett im DOM (TradingView zeigt dann einen
 * Leer-Zustand) -- ohne Fallback erkennt dieser Baustein die Watchlist-Seite
 * in diesem Fall fälschlich als "other" und ein nachfolgender Klick auf
 * den Umschalter SCHLIESST die bereits offene Leiste, statt sie unverändert
 * zu lassen (gemessen: `tv_watchlist_new` legt eine leere Liste an, ein
 * direkt folgender Aufruf, der das Panel offen HALTEN will, klappte es
 * dadurch zu). `[data-name="watchlists-button"]` (Kopfzeilen-Knopf) ist
 * unabhängig von der Symbolzahl immer vorhanden, solange die Watchlist-
 * Seite aktiv ist -- als zweiter, gleichwertiger Anker ergänzt.
 *
 * NACHTRAG (28.07.2026, Alarme): derselbe Fehler, jetzt an der Alarm-Seite
 * gefunden. Das Alarm-Panel hat zwei Reiter ("Alarme"/"Protokoll");
 * `[data-name="set-alert-button"]` sitzt NUR auf dem Reiter "Alarme" und
 * fehlt komplett im DOM, sobald der Reiter "Protokoll" aktiv ist (z. B.
 * weil ein Alarm ausgelöst hat -- das schaltet den Reiter automatisch um).
 * Ohne Fallback erkennt dieser Baustein die Alarm-Seite dann fälschlich als
 * "other", und ein nachfolgender Aufruf, der das Panel offen halten will,
 * klappt es dadurch zu (live gemessen: Breite fiel von 346px auf 45px).
 * Zweiter Anker, live gemessen (28.07.2026, zwei volle Umschalt-Durchläufe):
 *   Reiter "Alarme":    `[data-qa-id="alerts-widget-header-tabs"]` vorhanden, Breite 346
 *   Reiter "Protokoll": `[data-qa-id="alerts-widget-header-tabs"]` vorhanden, Breite 346
 *   Watchlist-Seite:    `[data-qa-id="alerts-widget-header-tabs"]` NICHT vorhanden
 * -- der Anker steht auf BEIDEN Alarm-Reitern im DOM und fehlt auf der
 * Watchlist-Seite vollständig; er trennt "Alarme aktiv" von "etwas anderes
 * aktiv" unabhängig davon, welcher der beiden Alarm-Reiter gerade gewählt
 * ist, und wurde deshalb als zweiter, gleichwertiger Anker für "alerts"
 * ergänzt (Vorbild: der Watchlist-Anker oben).
 */
(() => {
  try {
    const wrap = document.querySelector('[data-name="widgetbar-wrap"]');
    if (!wrap) {
      return { ok: false, reason: "widgetbar_not_found" };
    }
    const width = wrap.getBoundingClientRect().width;
    const open = width > 100;
    let activePage = null;
    if (open) {
      if (document.querySelector('[data-name="tree"]') || document.querySelector('[data-name="watchlists-button"]')) {
        activePage = "watchlist";
      } else if (
        document.querySelector('[data-name="set-alert-button"]') ||
        document.querySelector('[data-qa-id="alerts-widget-header-tabs"]')
      ) {
        activePage = "alerts";
      } else {
        activePage = "other";
      }
    }
    return { ok: true, open: open, active_page: activePage, width: width };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
