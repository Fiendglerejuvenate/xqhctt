// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schreibt den Suchbegriff ins Suchfeld des geöffneten "Symbol
 * hinzufügen"-Dialogs -- Anker ist der Dialog-Container
 * `[data-name="watchlist-symbol-search-dialog"]` mit seinem einzigen
 * `input[role="searchbox"]`, nicht mehr die gehashte CSS-Modul-Klasse
 * (`input.search-k2RBvLVM`): live widerlegt (28.07.2026), die Klasse hiess
 * zur Testzeit `search-lANubSc2`/`search-MslQqvS6` -- derselbe rotierte
 * Build-Hash wie bei `watchlist_active_list_name.js`. Reines Setzen von
 * `.value` würde von Reacts kontrolliertem Input ignoriert -- derselbe
 * native-Setter-Umweg wie `indicator_dialog_type_query.js`. Der Treffer wird
 * ANSCHLIESSEND per direktem Klick auf die Ergebniszeile mit exakt
 * passendem `data-symbol-name` hinzugefügt
 * (`watchlist_add_symbol_click_result.js`), NICHT per Enter -- ein
 * Enter-Tastendruck ohne echten Treffer fügt gemessen trotzdem den roh
 * getippten Suchstring als Symbol hinzu.
 *
 * __QUERY__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
	try {
		const input = document.querySelector(
			'[data-name="watchlist-symbol-search-dialog"] input[role="searchbox"]',
		);
		if (!input) {
			return { ok: false, reason: "search_input_not_found" };
		}
		// Kategorie-Filter auf "Alle": TradingView merkt sich den zuletzt
		// gewaehlten Reiter (gemessen 16.09.2026, "Futures" aktiv -> das
		// Spot-Paar BINANCE:BTCUSDT fehlte in den Treffern, jedes Symbol lief
		// in not_found). Die Reiter sind `role="tab"`; jeder Filter traegt
		// eine sprachfreie `id` (`futures`, `stocks`, ...), nur "Alle" keine.
		// Zurueckgemeldet wird der vorher aktive Reiter, damit der Aufrufer
		// ihn beim Schliessen wiederherstellt.
		const dialog = input.closest('[data-name="watchlist-symbol-search-dialog"]');
		const tabs = Array.from(dialog.querySelectorAll('[role="tab"]'));
		const selected = tabs.find((tab) => tab.getAttribute("aria-selected") === "true");
		let filterResetFrom = null;
		if (selected?.id) {
			const allTab = tabs.find((tab) => !tab.id);
			if (allTab) {
				allTab.click();
				filterResetFrom = selected.id;
			}
		}
		input.focus();
		const setter = Object.getOwnPropertyDescriptor(
			window.HTMLInputElement.prototype,
			"value",
		).set;
		setter.call(input, __QUERY__);
		input.dispatchEvent(new Event("input", { bubbles: true }));
		return { ok: true, filter_reset_from: filterResetFrom };
	} catch (error) {
		return { ok: false, reason: "exception", error: String(error) };
	}
})();
