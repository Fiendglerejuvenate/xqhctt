Alle Werkzeuge dieser Gruppe: [`tools/multichart.md`](tools/multichart.md)

## Mehrere Chart-Felder in einem Layout
Ein Layout kann in mehrere Felder geteilt sein. `tv_multichart_list_charts` zeigt
sie mit Symbol und Aktiv-Status, `tv_multichart_set_active_chart` fokussiert eins
per 0-basiertem `chart_index`, `tv_multichart_set_grid` ändert die Aufteilung
(`"single"`, `"2h"`, `"2v"`, `"3h"`, `"3v"`).

**`chart_index` ist nicht `tab_index`.** Ein Chart-**Feld** ist eine Kachel im
geteilten Layout; ein **Reiter** ist ein Browser-Tab. Elf Tools nehmen
`chart_index` und fokussieren damit das gemeinte Feld, bevor sie arbeiten — unter
anderem `tv_chart_get_state`, `tv_chart_set_symbol`, `tv_chart_set_timeframe`,
`tv_chart_symbol_info` und `tv_indicator_search_add_chart`. Ohne Angabe gilt das
aktive Feld. Bei einem geteilten Layout ist das die häufigste Quelle für
„das Tool hat auf dem falschen Chart gearbeitet".

**Ein einzelnes Feld ist der Normalfall — frag nicht jedes Mal nach.** Ob ein
Layout überhaupt geteilt ist, sagt dir **nur** `tv_multichart_list_charts`
(`pane_count`); `tv_chart_get_state` verrät es nicht. Diesen Aufruf brauchst du
nicht vorsorglich vor jeder Arbeit — er lohnt, wenn der Nutzer von mehreren
Charts spricht, wenn er ein Feld ausdrücklich meint, oder wenn ein Ergebnis
nicht zu dem passt, was er beschreibt (fremdes Symbol, unerwartete Indikatoren).
Im Zweifel einmal nachsehen ist billiger als auf dem falschen Feld zu schreiben.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
