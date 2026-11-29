/*
 * Liest den Namen der aktiven Beobachtungsliste aus dem Kopfzeilen-Knopf
 * `[data-name="watchlists-button"]` -- setzt ein bereits geöffnetes
 * Watchlist-Panel voraus. Gelesen wird der vom Nutzer vergebene Listenname
 * selbst, kein TradingView-Oberflächentext -- kein Verstoß gegen die
 * Locale-Regel.
 *
 * Frueher ueber die gehashte CSS-Modul-Klasse des Titel-Elements gelesen
 * (`.titleRow-<hash>`) -- live widerlegt (28.07.2026): derselbe Knopf trug
 * zur Testzeit `.titleRow-zDcxZk2G` statt der zuvor gemessenen
 * `.titleRow-cxaTnjzs`, in zwanzig Poll-Versuchen durchgehend `None` statt
 * einer Verzoegerung. Kein Timing-Fehler, sondern ein rotierter Build-Hash --
 * dieselbe Lehre wie beim Breiten-Anker in `ui_panel_widgetbar_state.js`
 * ("CSS-Klassennamen sind gehashte CSS-Module-Bezeichner, kein stabiler
 * Anker"). Der Knopf traegt sonst nur Icon-SVGs ohne Textknoten -- der
 * volle, ungetrunkierte Textinhalt des Knopfs IST bereits der Listenname,
 * ganz ohne Kopplung an einen Klassennamen.
 */
(() => {
	try {
		const btn = document.querySelector('[data-name="watchlists-button"]');
		if (!btn) {
			return { ok: false, reason: "watchlists_button_not_found" };
		}
		const name = (btn.textContent || "").trim();
		if (!name) {
			return { ok: false, reason: "title_empty" };
		}
		return { ok: true, name: name };
	} catch (error) {
		return { ok: false, reason: "exception", error: String(error) };
	}
})();
