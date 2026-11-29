Alle Werkzeuge dieser Gruppe: [`tools/indicator.md`](tools/indicator.md)

## Indikator hinzufügen und auslesen
- **Anlegen:** `tv_indicator_search_add_chart` mit einem Stichwort. Es sucht im
  Indikator-Dialog und nimmt den besten Treffer — exakter Titel vor Teiltreffer.
  Deckt eingebaute Indikatoren, Strategien und Community-Skripte gleichermaßen ab.
  **Gewählt wird über den angezeigten Titel**, nicht über geläufige Kürzel:
  `"supertrend"` trifft „Supertrend", aber `"RSI"` trifft **nicht** den
  eingebauten „Relative Strength Index" — dessen Titel enthält die Buchstabenfolge
  nicht (wohl aber „RSI Divergence" und andere Community-Skripte). Bei
  ausgeschrieben benannten Standardindikatoren den vollen Titel angeben.
- **Die ID kommt zurück, hol sie nicht zweimal.** Das Ergebnis trägt den neuen
  Indikator in `data.added` (mit `id`) — kein zweiter Aufruf nötig, um ihn
  gleich darauf auszulesen oder zu entfernen.
- **Direkt danach lesen ist in Ordnung.** Das Anlegen kehrt erst zurück, wenn die
  Study wirklich auf dem Chart liegt (es pollt darauf, statt fest zu warten) —
  ein sofortiges `tv_data_get_indicator_values` liefert Werte. Der Poll hat
  einen Deckel von 6 Sekunden; läuft er ab, kommt `ok:false` mit
  `indicator_not_added`. Kommt `values: null` bei `visible: true`, hat der Indikator
  noch nicht gerechnet: dann ein zweites Mal lesen, nicht neu anlegen.
- **Unsicher, was es gibt — oder der Nutzer will selbst auswählen:**
  `tv_indicator_search_dialog_find` mit dem Stichwort. Es öffnet den Dialog und
  **lässt ihn offen stehen**: der Nutzer scrollt selbst und sagt dann, welchen
  er will. Danach `tv_indicator_search_dialog_add` mit `position` (1-basiert,
  wie am Bildschirm von oben gezählt) oder `title`; es schließt den Dialog
  danach, mit `keep_dialog_open` bleibt er für einen zweiten Griff offen.
  Aufräumen von Hand: `tv_indicator_search_dialog_close`.
- **„Der, den ich suche, ist nicht dabei":** `tv_indicator_search_dialog_scroll`
  blättert die Trefferliste des **offenen** Dialogs um genau ein Sichtfenster
  weiter (`direction`), nie von selbst bis zum Ende — `at_end`/`at_start` sagt,
  ob es weitergeht. `tv_indicator_search_dialog_open` öffnet den Dialog ohne zu
  suchen, wenn der Nutzer einfach nur hineinsehen will.
- **Die Trefferliste ist immer nur ein Ausschnitt.** Die Ergebnisspalte des
  Dialogs ist virtualisiert und lädt beim Scrollen nach — was nicht im Bild
  ist, steht nicht in der Rückgabe und kann auch nicht angeklickt werden. Für
  `tv_indicator_search_add_chart` heißt das: ein Treffer außerhalb des
  ersten Fensters wird als `no_matching_result` gemeldet, obwohl es ihn gibt.
  Bei mehrdeutigen Stichwörtern den gewünschten Titel über `match` erzwingen —
  ein Kürzel wie `RSI` findet den eingebauten Indikator nicht, weil dessen
  Titel ("Relative Strength Index") die Buchstabenfolge nicht enthält.
- **Die Titel im Dialog sind englisch, auch auf einer deutschen Oberfläche.**
  „Relative Strength Index" trifft, nicht „Relativer Stärkeindex".
  Übersetze den gesuchten Namen also nicht mit — das
  ist die eine Stelle, an der die Locale-Regel dieses Projekts *nicht* greift,
  weil hier kein gerenderter Anzeigewert gelesen, sondern ein Titel gesucht wird.

Entfernt wird über `tv_indicator_chart_remove_by_id` mit der Indikator-ID — aus
`data.added.id` des Anlege-Ergebnisses, wenn du ihn selbst angelegt hast, sonst
aus `tv_chart_get_state` (Feld `indicators`).

**Danach musst du nichts nachlesen.** Anlegen und Entfernen prüfen ihre eigene
Wirkung bereits über `tv_chart_get_state` und legen das Ergebnis als
`before_count`/`after_count` bei. Ein zusätzliches `tv_chart_get_state` „zur
Sicherheit" ist ein Zugriff auf den Chart des Nutzers, der nichts Neues sagt.

**Werte lesen: `tv_data_get_indicator_values`, und gib die `indicator_id` gleich
mit.** Ohne sie liefert es **alle** Studies auf einmal — die ausgeblendeten mit
`visible: false` und `values: null`. Kein Fehler, aber du musst deinen Indikator
dann selbst aus der Liste heraussuchen. Sobald mehr
als eine Study sichtbar ist, ist das der Regelfall und nicht die Ausnahme:
`Volume` liegt auf den meisten Charts bereits.

Die Werte kommen als `values`-Liste zum Bar aus `bar_time` (**Unix-Sekunden**,
wie überall in diesem Toolset — nicht Millisekunden), daneben `plot_ids` und
`plot_titles`. Die `plot_ids` sind technische Kennungen (`plot_0`, `plot_1`, …);
**welcher Plot was ist, steht in `plot_titles`** — dem Klartextnamen aus
TradingViews Studien-Metadaten (`"RSI"`, `"RSI-based MA"`, `"Upper Bollinger
Band"`). Alle drei Listen sind gleich lang und gleich sortiert: **ordne über den
Index zu, nicht über die Reihenfolge geraten.**

Ohne Angabe fehlen die `plot_ids` (technische Kennungen `plot_0`, `plot_1`, …
— neben `plot_titles` doppelt): sie kommen erst mit `fields: ["+plot_ids"]`
oder `["alles"]`; `visible` und die übrigen Felder bleiben Standard.

`plot_titles[i]` ist `null`, wenn dieser Plot keinen eigenen Namen führt — das
sind die Färbe-Plots, die nur einen anderen Plot einfärben. Dann gib den Wert
mit seiner `plot_id` weiter und benenne ihn nicht.

Zwei Grenzen, die bleiben: Ein Titel kann **nichtssagend** sein — schreibt der
Autor eines Community-Skripts `plot()` ohne `title=`, setzt TradingView den
Vorgabetitel `"Plot"`. Das ist kein Fehler, aber auch keine Auskunft; behandle
es wie `null`. Und die Titel sind **englisch**, auch auf `de.tradingview.com` —
übersetze sie nicht stillschweigend, wenn du den Wert zitierst.

`null` in `values` heißt etwas anderes: dass dieser Plot auf dem letzten Bar
nichts liefert (z. B. die inaktive Seite eines Supertrend).

**Einstellungen** über `tv_indicator_chart_set_inputs`; dort ist die
`indicator_id` **Pflicht**. `ambiguous_study` gibt es bei den Tools, die ohne
`indicator_id` auskommen: `tv_indicator_chart_get_inputs` wählt automatisch die
einzige sichtbare Study und meldet `ambiguous_study` bzw. `no_visible_study`,
wenn es mehrere oder keine sind — genauso die drei Strategie-Tester-Tools
(`tv_data_get_strategy_results`, `tv_data_get_strategy_trades`,
`tv_data_get_strategy_equity_curve`), die dabei die Strategien auf dem Chart
zählen. Auch das erledigst du besser vorher, indem du die `indicator_id`
mitgibst.

**Vorbehalt bei Pine-Studies — das Setzen kann die Study zerstören.**
`tv_indicator_chart_set_inputs` schreibt über die Inputs-Liste,
in der die technischen Felder einer Pine-Study nicht vorkommen — `text` (der
kompilierte Quelltext), `pineId`, `pineVersion`. Fällt `text` weg, meldet die
Study „Can't parse pine" und liefert keine Werte mehr; zu retten ist sie nur
über `tv_indicator_chart_remove_by_id` und erneutes
`tv_pine_compile_and_add_to_chart` — mit **neuer ID** und auf die
Vorgabe-Eingaben zurückgefallen.

Das Tool prüft das und meldet `ok:false` mit
`study_inputs_lost` samt `lost_input_keys`, statt wie vorher `ok:true` über
einer kaputten Study. **Verhindert ist der Verlust damit nicht, nur sichtbar.**
Bei einer eigenen Pine-Study also: die Eingaben lieber im Quelltext ändern und
neu kompilieren, statt sie an der laufenden Study zu setzen. Bei eingebauten
Studies ist das Verhalten nicht gemessen.

Kommt `inputs_intact: false` zurück, heißt das **ungeprüft**, nicht beschädigt
— das Roh-Objekt war vor oder nach dem Setzen nicht lesbar.

**Der zweite Weg, eine Study kaputtzumachen: ein ungültiger Wert.** Ein
Auswahl-Input nimmt nur die Werte an, die im **Quelltext** stehen —
`tv_indicator_chart_get_inputs` zeigt den aktuellen Wert und seinen Typ, nicht
die Liste. Setzt du einen Wert außerhalb, prüft das Tool nur den Schlüssel:
`unknown_inputs` bleibt leer (den *Schlüssel* gibt es ja), und `confirmed` gibt
den Wert brav zurück.

Danach sind zwei Ausgänge möglich. Die Study bricht mit einem Laufzeitfehler —
dann meldet das Tool `study_runtime_error`, und Zurücksetzen auf den vorherigen
Wert repariert sie; ob die Input-Felder erhalten sind, sagt `inputs_intact` —
`false` heißt dort **ungeprüft**, nicht beschädigt. Oder sie nimmt den Wert klaglos an und rechnet mit einem
Ersatzwert weiter. **Der zweite Fall ist der gefährliche: nichts sieht falsch
aus, gerechnet wird trotzdem etwas anderes als eingestellt.** Bei fremden
Skripten deshalb nicht raten.

Zwei Feinheiten, die du an den Feldern abliest:

- `runtime_error_seen: false` heißt **im Fenster keiner gesehen**, nicht
  „fehlerfrei". Der Fehler entsteht, während TradingViews Server rechnet
  (rund 0,7 s); geschaut wird `runtime_checked_seconds` lang. `null`
  heißt, der Status war nicht lesbar — dann ist gar nichts gemessen.
- `study_runtime_error_persists` heißt: der Fehler lag **schon vorher** an und
  besteht weiter. Kein Befund über deinen Aufruf. Umgekehrt sagt eine Warnung
  „…nach dem Setzen ist er verschwunden", wenn dein Aufruf die Study repariert
  hat.

Im Zweifel `tv_pine_get_runtime_errors` nachschlagen.

**Vor dem Setzen lesen:** `tv_indicator_chart_get_inputs` liefert die
tatsächlichen Kennungen und Werte der Einstellungen aus der Objekt-API. Rate die
Input-Namen nicht aus der Oberfläche zusammen — sie heißen intern anders als am
Bildschirm, und `tv_indicator_chart_set_inputs` braucht die internen.

Ohne Angabe liefert es `indicator_id`, `description`, `visible`, `inputs`;
`blobs_filtered` (ob ein langer String-Input durch einen Platzhalter ersetzt
wurde) ist Diagnose und kommt erst mit `["+diagnose"]` oder `["alles"]`.
