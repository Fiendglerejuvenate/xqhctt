Alle Werkzeuge dieser Gruppe: [`tools/watchlist.md`](tools/watchlist.md)

## Beobachtungslisten
`tv_watchlist_list_all_lists` (alle Listen), `tv_watchlist_get_active_list_symbols` / `tv_watchlist_add`
(ein Symbol oder JSON-Array) / `tv_watchlist_remove_symbols`. Alle fünf Werkzeuge
(`get_active_list_symbols`, `add`, `remove_symbols`, `remove_all_symbols`, `delete_entire_list`) nehmen ein optionales `name` --
ohne Angabe die aktive Liste, mit Angabe wird sie aktiviert und danach die
vorher aktive wiederhergestellt (außer `tv_watchlist_delete_entire_list`, das über die
Zeilen-ID wirkt und keinen Wechsel braucht). Bei `watchlist_full` ist
TradingViews Eintragslimit erreicht — kein Defekt.

`tv_watchlist_list_all_lists` liefert je Liste ohne Angabe `id`, `name`,
`symbols` (die Anzahl der Symbole), `active`, `is_system`, dazu `count`;
nur `sections` — ebenfalls eine Zahl — kommt erst mit `fields`. `tv_watchlist_delete_entire_list` liefert `name`, `before_count`,
`after_count` — bewusst im Standard-Set, nicht Diagnose: bei einem Löschtool
ist der Nachweis „wirklich weg" das Ergebnis selbst. `verify_timeline`/
`verify_elapsed_total` (Diagnose der Wartezeit) kommen erst mit
`["+diagnose"]`.

`tv_watchlist_set_active_list` ist anders: es macht eine BESTEHENDE, benannte
Liste **dauerhaft** aktiv und stellt am Ende nichts zurück -- anders als die
vier Tools oben, die tatsächlich zurückstellen. (`tv_watchlist_new` legt
dagegen eine NEUE Liste an und lässt sie aktiv, `tv_watchlist_delete_entire_list`
wechselt gar nicht erst.) Die vorher aktive Liste steht gemessen in
`previous_list`. Nur benutzen, wenn genau das gewollt ist.

**Namen sind der Schlüssel dieser Gruppe** — fast jedes Tool hier adressiert
darüber. `tv_watchlist_new` lehnt einen vergebenen Namen deshalb ab
(`name_already_exists`, Groß-/Kleinschreibung egal) und legt nichts an: zwei
gleichnamige Listen wären über den Namen nicht mehr auseinanderzuhalten, und
jedes folgende `add`/`remove`/`delete` träfe irgendeine davon.

**Ein Symbol zweimal im selben Aufruf zu nennen, ist unschädlich** — die
Mehrfachnennung wird zusammengefasst, jedes Symbol genau einmal geklickt, und
es steht danach genau einmal in `added`/`already_contained`.
