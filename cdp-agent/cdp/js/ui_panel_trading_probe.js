/*
 * Handelspanel ("Handelsfeld", Trading Panel) -- `ui_open_panel`.
 *
 * **Nachgemessen 23.07.2026 (widerlegt die
 * urspruengliche Einschaetzung "kein erreichbarer Umschalt-Weg"):** der
 * reale, stabile, sprachunabhaengige Einstiegspunkt EXISTIERT --
 * `#header-toolbar-trade-desktop` (ID, kein `data-name`, aber genauso stabil
 * wie einer -- das `data-name`-Gebot richtet sich gegen LOKALISIERTEN TEXT
 * als Selektor, nicht gegen eine stabile ID). Ein echter CDP-Mausklick
 * darauf toggelt aber NICHT direkt das Panel, sondern oeffnet
 * `[data-name="select-broker-dialog"]` (Broker-Liste, u. a. `[data-broker=
 * "Paper"]` fuer TradingViews eigenen "Paper Trading"-Simulator). Ein Klick
 * auf einen Broker-Eintrag oeffnet eine ZWEITE, verschachtelte Bestaetigung
 * mit einem "Verbinden"-Knopf -- ERST danach wuerde tatsaechlich ein Broker/
 * Papierhandel-Konto verbunden und das Handelsfeld befuellt (gemessen:
 * `layout__area--tradingpanel` bleibt bis dahin durchgehend `width:0`).
 *
 * **Nachtrag 24.07.2026:** der zugehoerige Live-Test wirkte
 * zeitweise rot ("Dialog erscheint nicht mehr", zunaechst wie ein
 * strukturell weggefallener Weg gedeutet -- deckungsgleich mit einem
 * frueheren Befund bei einem Nachbartest). Live breiter
 * nachgemessen (Wegwerf-Skripte): kein Wegfall, sondern ein
 * einmaliger Lazy-Load-Effekt -- der ALLERERSTE Klick auf diesen Knopf seit
 * Tab-Start laedt offenbar einen JS-Chunk fuer den Dialog nach; bei
 * isoliertem Testlauf (genau ein Klick, kurze Wartezeit) reicht das
 * Zeitfenster teils nicht. Jeder folgende Klick in derselben Tab-Sitzung
 * oeffnete den Dialog danach reproduzierbar (5/5 Wiederholungen, je < 1s).
 * Der Weg bleibt also bestehen -- der Live-Test wartet seitdem robust per
 * Poll statt fixer kurzer Sleep (s. `tests/test_strategy_tester_live_smoke.py`).
 *
 * **KORRIGIERT 26.07.2026:** hier stand, ein
 * `pine_compile` blockiere diesen Weg DAUERHAFT fuer den Rest der
 * Tab-Sitzung. Das war eine Fehldeutung. Gemessen wurde jeweils mit noch
 * OFFENEM Pine-Editor -- dessen `position:fixed`-Dialog liegt geometrisch
 * ueber dem Trade-Knopf, `document.elementFromPoint()` auf dem
 * Knopf-Mittelpunkt liefert dann den Dialog-Kopf statt des Knopfs. Der
 * Zustand ist auf demselben Tab umschaltbar (Editor zu -> Dialog nach
 * 0,02-0,28 s; Editor auf -> keiner, 12 s gepollt), ohne neuen Tab und ohne
 * Reload; beide halfen frueher nur, weil sie den offenen Dialog
 * mitentfernen. `pine_compile` laesst den Editor offen zurueck -- wer diesen
 * Weg danach benutzt, schliesst ihn vorher.
 *
 * Dieser Baustein klickt bewusst NICHT bis zur "Verbinden"-Bestaetigung
 * durch: das waere eine Kontoaenderung am echten Nutzerkonto (auch wenn
 * "Paper Trading" selbst ein TradingView-eigener, geldloser Simulator ist),
 * die dieses Tool nicht ungefragt treffen darf. Die
 * zweistufige "Verbinden"-Bestaetigung ist erkennbar genau dafuer gebaut,
 * eine unabsichtliche Verbindung zu verhindern -- ein automatischer Klick
 * darauf wuerde diesen Schutz aushebeln.
 *
 * `select-broker-dialog` traegt KEINEN eigenen `[data-name="close"]`-Knopf
 * (gemessen) -- Escape schliesst ihn zuverlaessig (s. `tests/dialog_guard.py`,
 * das einen so provozierten Dialog aus einem Live-Test heraus automatisch
 * aufraeumt).
 *
 * `panel_open` misst den tatsaechlichen Panel-Zustand ueber `offsetWidth`
 * derselben `.layout__area--tradingpanel` (bei bestehender Broker-/
 * Paper-Trading-Verbindung, z. B. vom Nutzer selbst hergestellt, ungleich 0)
 * -- fuer den `close`-Zweig von `_toggle_trading_panel`, der sonst einen
 * ungemessenen Zustand behaupten wuerde.
 */
(() => {
  const button = document.getElementById("header-toolbar-trade-desktop");
  // .layout__area--tradingpanel statt [aria-label="Handelsfeld"] --
  // aria-label ist lokalisierter Text, verboten als Selektor.
  const panel = document.querySelector(".layout__area--tradingpanel");
  return {
    ok: false,
    reason: "broker_connection_required",
    button_present: !!button,
    panel_present_but_empty: !!panel,
    panel_open: !!panel && panel.offsetWidth > 0,
  };
})();
