Alle Werkzeuge dieser Gruppe: [`tools/layout.md`](tools/layout.md)

## Tabs und Layouts
`tv_tab_list` zeigt den Bestand in zwei Mengen: Chart-Tabs (mit `tab_index`) und
alle übrigen Seiten, die nur über ihre `target_id` ansprechbar sind. Ohne
Angabe liefert es `tabs`, `count`, `other_count` — die fremden Browser-Tabs
selbst (`other_tabs`, mit Titel und URL) kommen erst mit
`["+other_tabs"]`/`["alles"]`; dass es sie gibt, steht trotzdem immer in
`other_count` und einer Warnung.

**Der `tab_index` ist nicht die Position in der Reiterleiste.** Er zählt die
CDP-Zielliste ab, in der zuletzt geöffnete oder aktivierte Reiter vorn stehen:
nach `tv_tab_open_new_and_activate` trägt der **neue** Reiter die 0 und alle
übrigen rutschen eins weiter. Ein Index, den du vor dem Öffnen abgelesen hast,
zeigt danach auf einen anderen Reiter — vor jeder Index-Nutzung frisch listen.
Meinst du einen **bestimmten** Reiter, nimm seine `target_id`; sie bezeichnet
immer denselben. Bei `tv_tab_close` ist das keine Stilfrage: ein veralteter Index
schließt unwiderruflich den falschen Reiter.

`tv_tab_open_new_and_activate` **wechselt das aktive Ziel**: alle folgenden
Aufrufe arbeiten im neuen Tab. `tv_layout_new_and_activate` nur dann, wenn
TradingView dabei einen neuen Tab öffnet — das tut es manchmal; ob es geschah,
sagt `new_tab_opened`. `tv_tab_set_active_for_tools` wechselt zurück.

Der **Chart** hängt nach `tv_layout_new_and_activate` in jedem Fall am neuen
Layout: kommt kein neuer Tab, wird es im laufenden geladen. `activated` sagt
gemessen, ob das gelungen ist — steht dort `false`, ist das Layout zwar angelegt,
der Chart hängt aber noch am alten, und eine Warnung nennt den Weg dorthin. Bis
zum 21.08.2026 unterblieb dieser Wechsel ganz, während das Tool Erfolg meldete;
wer danach schrieb, traf das alte Layout des Nutzers. Und wie bei
`tv_layout_switch` gilt: **was im verlassenen Layout nicht gespeichert war, ist
weg** — vorher `has_changes` aus `tv_chart_get_state` lesen.
`tv_layout_switch` bleibt im selben Tab. Sein `identifier` (Name, URL-Slug oder
ID aus `tv_layout_list`) wird **exakt** verglichen, nie als Teilstring —
`Strategie` trifft also nie `Strategie_2`. Und er **verwirft beim Wechsel, was
im verlassenen Layout nicht gespeichert war**, so wie ein Nutzerklick auf „Nicht
speichern": nicht blind wechseln, wenn der Nutzer dort gerade arbeitet.

`tv_tab_close` schließt einen Reiter (`tab_index` oder `target_id`). Den
**letzten** verbliebenen Chart-Tab schließt es nie — der ganze Zugriffsweg hängt
an einer offenen Chartseite.

`tv_layout_list` liefert je Anordnung nur `id`, `name` und `url`, dazu `count`.
Zeiteinheit, Favoritenmarke und Änderungszeitpunkt kommen erst auf Anforderung
(`fields: ["+modified"]` oder `["alles"]`). Diagnosefelder hat es keine —
`["+diagnose"]` liefert dort das Standard-Set und einen Hinweis in `warnings`.

`tv_layout_save` schreibt in das Layout, an das der Chart **gerade gebunden**
ist. Mit dem optionalen `identifier` bestätigst du das erwartete Ziel — hängt
der Chart an einem anderen Layout, bricht der Aufruf ab, bevor irgendetwas
geschrieben wird. **Bei fremden Layouts immer setzen.**

`tv_layout_rename` benennt das Layout um, an dem der Chart **gerade hängt** —
ein anderes erreicht es nicht, dafür vorher `tv_layout_switch`. Es schreibt
sofort in die Cloud, ein `tv_layout_save` ist dafür nicht nötig, und der alte
Name ist weg. Wie bei `tv_layout_save` bestätigt der optionale `identifier` das
erwartete Ziel; bei Abweichung bricht es ab, bevor überhaupt ein Menü aufgeht.
Steht schon ein anderes TradingView-Menü offen, bricht es ebenfalls ab
(`menu_already_open`) — der Menüknopf schaltet um, ein Klick würde deins
schließen. `list_confirmed: false` im Ergebnis ist **kein** Fehlschlag: die
Layout-Liste hinkt einem frischen Schreibvorgang gemessen nach, maßgeblich ist
der Bindungszustand.
