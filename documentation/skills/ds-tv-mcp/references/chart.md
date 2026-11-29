Alle Werkzeuge dieser Gruppe: [`tools/chart.md`](tools/chart.md)

## Chart ansehen
`tv_system_ensure_chart_session_ready` → `tv_chart_get_state` → bei Bedarf `tv_chart_set_symbol` /
`tv_chart_set_timeframe` → `tv_data_get_ohlcv` (max. 500 Bars; `summary=True`
für eine kompakte Statistik) oder `tv_data_get_symbol_quote_by_chart_switch`
für den letzten Preis.

`tv_chart_get_state` liefert ohne Angabe `symbol`, `resolution`, `chart_type`,
`indicators`, `layout`, `replay_active`, `has_changes` — `bar_count`/`symbol_resolved`
(Diagnose) und `replay_mode_active`/`replay_date` kommen erst mit
`fields: ["+diagnose"]` bzw. `["+replay_mode_active", …]`.

`has_changes` sagt, ob der Chart seit dem letzten Speichern ungesicherte
Änderungen trägt (TradingViews `hasChanges()`, derselbe „Speichern"-Hinweis
neben dem Layoutnamen); `null`, wenn sich der Wert nicht lesen lässt — das
kippt das übrige Ergebnis nicht. Der Wert gilt für den **Chart**, nicht für
den Pine-Editor — dafür gibt es einen eigenen, davon unabhängigen Zustand
(siehe `references/system.md`, Abschnitt „Kontostand", `pine_editor_binding`).

`tv_data_get_symbol_quote_by_chart_switch` mit einem **abweichenden**
`symbol` wechselt das Chart-Symbol real und stellt es danach zurück. Für
einen reinen Snapshot des aktuellen
Symbols den Parameter weglassen.

**Kennst du das Symbol nicht genau, rate es nicht:** `tv_symbol_search` sucht per
Stichwort über TradingViews eigene Suche (`"crude oil"`, `"ES"`), optional auf
einen Typ eingeschränkt (`type_filter="futures"`), und liefert bis zu 15 Treffer
mit dem voll qualifizierten Namen, den `tv_chart_set_symbol` erwartet. Je Treffer
kommen ohne Angabe nur `symbol`/`description`/`exchange` — `type` und
`full_name` erst mit `fields`. `count: 0`
heißt kein Treffer — kein Fehler. Metadaten zum bereits gesetzten Symbol (Börse,
Typ, Beschreibung) liest `tv_chart_symbol_info`.

**Darstellung und Zeitraum:** `tv_chart_set_candle_type` wechselt zwischen Bars,
Candles, Line, Area, Heikin Ashi und den übrigen Typen — Name oder Zahl.
`tv_chart_set_visible_range` zoomt auf einen exakten Zeitraum (Unix-Sekunden) und
**lädt dafür aktiv Historie nach**; das Chart hält anfangs nur rund 300 Bars.
Reicht der angeforderte Zeitraum weiter zurück, als das Nachladen kommt, sagt das
Ergebnis begründet, wie weit es kam — es lädt nicht endlos weiter.
`tv_chart_scroll_to_date` ist der kleinere Griff: es springt zu einem Datum und
zentriert ein festes Fenster von 25 Bars je Seite darum; die vorherige
Zoomstufe geht dabei verloren.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
