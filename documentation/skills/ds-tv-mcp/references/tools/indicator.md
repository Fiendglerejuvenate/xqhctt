# Tool-Referenz: indicator

> **Erzeugt aus der Registry — nicht von Hand bearbeiten.**
> Quelle ist `cdp-agent/tools/registry.py`; erzeugt von
> `cdp-agent/tests/skill_reference.py`. Aenderungen an dieser Datei gehen beim
> naechsten Lauf verloren, und `test_skill_reference_echt.py` schlaegt fehl,
> solange sie von der Registry abweicht.

Jedes Tool steht hier unter seinem MCP-Namen. Der Name in Klammern ist der
CLI-Unterbefehl. **Veraendert** nennt die deklarierten Nebenwirkungen — was das
Tool am Zustand des Charts oder des Kontos anfasst. **Liefert** nennt, was im
`data`-Teil des Ergebnisses steht: lies es, bevor du einen zweiten Aufruf
machst, um einen Wert zu holen, den der erste schon zurueckgegeben hat.


Enthalten: **10 Tools** (`tv_indicator_*`).

## Inhalt

- `tv_indicator_chart_get_inputs`
- `tv_indicator_chart_remove_by_id`
- `tv_indicator_chart_set_inputs`
- `tv_indicator_chart_set_visibility`
- `tv_indicator_search_add_chart`
- `tv_indicator_search_dialog_add`
- `tv_indicator_search_dialog_close`
- `tv_indicator_search_dialog_find`
- `tv_indicator_search_dialog_open`
- `tv_indicator_search_dialog_scroll`

### `tv_indicator_chart_get_inputs`

CLI: `tv_indicator_chart_get_inputs`

Liest Einstellungen/Inputs einer Studie über die Roh-Objekt-API. Ohne 'indicator_id' wird automatisch die einzige aktuell sichtbare Study gewählt; sind mehrere oder keine sichtbar, meldet das Tool 'ambiguous_study' bzw. 'no_visible_study' und verlangt eine explizite indicator_id (Indikator-ID aus chart_get_state). Liefert 'name' nie (Sweep-Befund) -- 'description' ist der Identifikator. Jeder String-Input über 500 Zeichen wird generisch gefiltert (Blob-Filter), nicht nur der bekannte 'text'-Blob -- statt des Werts steht dann {'_filtered': true, 'length': N} in der Antwort. Mit 'raw_blobs': true kommt der vollständige, ungekürzte Wert zurück; das kann die Antwort um Kilobytes verlängern und ist deshalb nicht die Vorgabe. Liefert ohne weitere Angabe indicator_id, description, visible, inputs; blobs_filtered (ob gefiltert wurde) kommt nur auf Anforderung (fields, z. B. ['+diagnose'] oder ['alles']) -- es beschreibt den Lesevorgang, nicht die Einstellungen selbst.

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Indikator-ID (aus chart_get_state) -- ohne Angabe Auto-Auswahl bei genau einer sichtbaren Study |
| `raw_blobs` | bool | nein | `False` | String-Inputs über 500 Zeichen ungefiltert ausgeben statt sie durch einen Platzhalter zu ersetzen |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicator_id, description, visible, inputs, blobs_filtered (ob gefiltert wurde). Standard-Set: indicator_id, description, visible, inputs. Diagnosefeld: blobs_filtered

### `tv_indicator_chart_remove_by_id`

CLI: `tv_indicator_chart_remove_by_id`

Entfernt eine Studie per Indikator-ID (aus chart_get_state) -- reine JS-Injektion über removeEntity(), kein Dialog. Verifiziert per chart_get_state vor/nach dem Eingriff.

**Veraendert:** entfernt eine Studie vom gemeinsamen Chart-Zustand; mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | ja | — | Indikator-ID der Studie (aus chart_get_state) |
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt action, indicator_id, before_count, after_count (mit chart_index zusätzlich chart_index)

### `tv_indicator_chart_set_inputs`

CLI: `tv_indicator_chart_set_inputs`

Ändert Einstellungen einer Studie (Länge, Source, Periode, ...). Geprüft wird, ob es den Schlüssel gibt -- sonst steht er in unknown_inputs. NICHT geprüft wird, ob der WERT zulässig ist: welche Werte ein Auswahl-Input annimmt, steht nur im Quelltext des Skripts. Eine Pine-Studie kann dabei kaputtgehen. Verliert sie ihre technischen Felder (text, pineId, pineVersion), meldet das Tool study_inputs_lost -- sie ist dann nur durch Entfernen (tv_indicator_chart_remove_by_id) und erneutes tv_pine_compile_and_add_to_chart zu retten, mit neuer ID und Vorgabe-Eingaben. Nimmt sie den gesetzten Wert nicht an, meldet das Tool study_runtime_error -- das ist durch Zurücksetzen auf den vorherigen Wert reversibel. Einen unzulässigen Wert kann sie aber auch klaglos annehmen und still falsch weiterrechnen. Beides wird gemeldet, nicht verhindert.

**Veraendert:** ändert die Einstellungen einer Studie auf dem gemeinsamen Chart-Zustand; kann dabei eine Pine-Studie unbrauchbar machen -- Verlust des Quelltextes ist nur durch Neuauflegen zu beheben, ein unzulässiger Wert durch Zurücksetzen. Gemeldet, nicht verhindert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | ja | — | Indikator-ID der Studie (aus chart_get_state) |
| `inputs` | str | ja | — | JSON-Objekt als String, z. B. '{"length": 21, "source": "close"}' |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt indicator_id, applied, unknown_inputs, confirmed, studies_unchanged, inputs_intact und runtime_error_seen samt runtime_checked_seconds. inputs_intact: false heißt UNGEPRUEFT, nicht beschädigt. runtime_error_seen: false heißt, im beobachteten Fenster wurde keiner GESEHEN -- kein Beweis für Fehlerfreiheit. Bei study_inputs_lost kommen lost_input_keys und is_pine dazu, bei study_runtime_error das Feld runtime_error (code/message/line)

### `tv_indicator_chart_set_visibility`

CLI: `tv_indicator_chart_set_visibility`

Setzt die Sichtbarkeit einer Studie auf den übergebenen Wert (visible true/false) -- Voraussetzung für die Datentools, da eine ausgeblendete Studie leere Werte liefert. Es wird gesetzt, nicht umgeschaltet: derselbe Aufruf zweimal führt zum selben Zustand. Verifiziert per chart_get_state vor/nach dem Setzen.

**Veraendert:** ändert die Sichtbarkeit einer Studie auf dem gemeinsamen Chart-Zustand

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | ja | — | Indikator-ID der Studie (aus chart_get_state) |
| `visible` | bool | ja | — | true zum Einblenden, false zum Ausblenden |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt indicator_id, before, after

### `tv_indicator_search_add_chart`

CLI: `tv_indicator_search_add_chart`

Sucht im Indikator-Dialog per Stichwort und fügt den passendsten Treffer (exakter Titel vor Teiltreffer) auf den Chart hinzu -- deckt eingebaute Indikatoren, Strategien UND Community-Skripte ab und ist damit der einzige Anlege-Weg. Der Treffer wird über den ANGEZEIGTEN TITEL gewählt: ein Kürzel findet nur, was das Kürzel im Titel trägt -- 'supertrend' trifft 'Supertrend', 'RSI' trifft NICHT den eingebauten 'Relative Strength Index' (der Titel enthält die Buchstabenfolge nicht), wohl aber 'RSI Divergence'. Bei ausgeschrieben benannten Standardindikatoren den vollen Titel angeben. 'match' wählt einen anderen Titel aus der Trefferliste als den Suchbegriff selbst. Verifiziert per chart_get_state vor/nach dem Klick -- keine Behauptung ohne Rücklesen.

**Veraendert:** legt einen neuen Indikator auf dem gemeinsamen Chart-Zustand an; öffnet und schließt kurzzeitig den Indikator-Dialog; mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `query` | str | ja | — | Suchbegriff, z. B. 'RSI', 'supertrend' |
| `match` | str | nein | `None` | Abweichender exakter/enthaltener Titel aus der Trefferliste |
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt added (id/name/visible), matched_title, source, before_count, after_count (mit chart_index zusätzlich chart_index)

### `tv_indicator_search_dialog_add`

CLI: `tv_indicator_search_dialog_add`

Fügt aus dem BEREITS OFFENEN Indikator-Dialog eine Zeile auf den Chart hinzu -- der zweite Schritt des Research-Wegs: nach tv_indicator_search_dialog_find hat der Nutzer sich einen Treffer ausgesucht und benennt ihn ('nimm den zweiten', 'nimm RSI Candles'). Adressiert wird über position (1-basiert, wie am Bildschirm von oben gezählt) ODER title (exakter Titel vor Teiltreffer) -- genau eines von beiden. Öffnet den Dialog NICHT selbst und sucht auch nicht: ist er zu, kommt ok:false mit status 'dialog_not_open' (dafür gibt es tv_indicator_search_add_chart). Grund: die Ergebnisspalte ist virtualisiert -- eine neue Suche würde eine andere Liste aufbauen als die, auf die der Nutzer gerade schaut. Verifiziert per chart_get_state vor/nach dem Klick -- keine Behauptung ohne Rücklesen. Schließt den Dialog danach: der Research-Weg ist mit dem Hinzufügen zu Ende. Nur wenn der Nutzer ausdrücklich weitersuchen will ('such mir RSI und SMA raus'), hält keep_dialog_open=True ihn offen.

**Veraendert:** legt einen neuen Indikator auf dem gemeinsamen Chart-Zustand an und schließt danach den Indikator-Dialog -- mit keep_dialog_open=True bleibt er offen; der tatsächliche Zustand steht als dialog_open im Ergebnis

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `position` | int | nein | `None` | 1-basierte Zeile der sichtbaren Liste (wie von oben gezählt) |
| `title` | str | nein | `None` | Titel der Zeile, exakter Treffer vor Teiltreffer |
| `keep_dialog_open` | bool | nein | `None` | Dialog offen lassen statt ihn zu schließen (Vorgabe False) -- nur auf ausdrückliche Ansage, etwa wenn mehrere Indikatoren nacheinander ausgesucht werden |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt added (id/name/visible), matched_title, source, position, before_count, after_count, dialog_open

### `tv_indicator_search_dialog_close`

CLI: `tv_indicator_search_dialog_close`

Schließt TradingViews Indikator-Dialog (die Indikatorsuche) per echtem Escape-Tastendruck über die CDP-Input-Domain -- ein synthetisches Tastenereignis schließt ihn nachweislich nicht. Liest den Zustand zurück, statt den Tastendruck als Erfolg zu behaupten. Ist der Dialog bereits zu, ist der Aufruf ein No-op (applied:false). Zum Öffnen: tv_indicator_search_dialog_open.

**Veraendert:** schließt den Indikator-Dialog -- kein Chart-Zustand betroffen (weder Symbol/Timeframe noch die Indikator-Liste); ein im Dialog getippter Suchbegriff geht dabei verloren

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt before_open, after_open, applied

### `tv_indicator_search_dialog_find`

CLI: `tv_indicator_search_dialog_find`

Öffnet TradingViews Indikator-Dialog, tippt den Suchbegriff ein und lässt den Dialog OFFEN stehen -- der Research-Weg: der Nutzer scrollt selbst durch die gefilterte Liste und sucht sich einen Indikator aus. Meldet standardmäßig nur, wie viele Treffer sichtbar sind; die Trefferliste selbst kommt NUR mit include_matches=True -- sonst ist sie Ballast, der Nutzer schaut ja auf den Bildschirm. Mit include_matches=True liefert sie Position (wie am Bildschirm von oben gezählt), Titel, Entity-ID und Herkunft -- für Rückfragen wie 'such mir davon einen von Anbieter X'. ACHTUNG: auch dann ist es ein AUSSCHNITT, keine vollständige Trefferliste -- die Ergebnisspalte ist virtualisiert und lädt beim Scrollen nach (visible_only:true). Einen dialogfreien Weg zur Trefferliste gibt es nicht -- die Liste entsteht erst im geoeffneten Dialog. Zum Schließen: tv_indicator_search_dialog_close.

**Veraendert:** öffnet den Indikator-Dialog und lässt ihn mit eingetipptem Suchbegriff offen -- der Dialog verdeckt einen Teil des Charts, bis er geschlossen wird; kein Chart-Zustand betroffen (weder Symbol/Timeframe noch die Indikator-Liste)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `query` | str | ja | — | Suchbegriff, z. B. 'RSI', 'supertrend', 'order block' |
| `include_matches` | bool | nein | `None` | Trefferliste mitschicken (Vorgabe False -- nur auf ausdrückliche Ansage, sonst genügt der offene Dialog am Bildschirm) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt query, count, visible_only, note, matches_included sowie before_open/applied -- matches (position/id/title/source) nur bei include_matches=True

### `tv_indicator_search_dialog_open`

CLI: `tv_indicator_search_dialog_open`

Öffnet TradingViews Indikator-Dialog (die Indikatorsuche) und lässt ihn OFFEN stehen -- für den Nutzer sichtbar am Bildschirm. Anders als tv_indicator_search_dialog_find, das gleich mitfiltert, die Treffer als Daten liefert und ihn wieder schließt. Wartet bis der Dialog samt Suchfeld tatsächlich steht und liest den Zustand zurück, statt den Klick als Erfolg zu behaupten. Ist der Dialog schon offen, ist der Aufruf ein No-op (applied:false). Zum Schließen: tv_indicator_search_dialog_close.

**Veraendert:** öffnet den Indikator-Dialog und lässt ihn offen -- der Dialog verdeckt einen Teil des Charts, bis er geschlossen wird; kein Chart-Zustand betroffen (weder Symbol/Timeframe noch die Indikator-Liste)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt before_open, after_open, applied, search_input_ready

### `tv_indicator_search_dialog_scroll`

CLI: `tv_indicator_search_dialog_scroll`

Blättert die Trefferliste des OFFENEN Indikator-Dialogs um ein Sichtfenster weiter -- für 'der, den ich suche, ist nicht dabei, scroll mal runter'. Ein Fenster je Aufruf, KEIN eigenständiges Durchscrollen bis zum Ende: geblättert wird nur auf Ansage. Meldet mit at_end/at_start, ob es weitergeht. Die Trefferliste kommt wie bei tv_indicator_search_dialog_find nur mit include_matches=True. ACHTUNG: nach dem Blättern bezieht sich die position von tv_indicator_search_dialog_add auf die JETZT sichtbaren Zeilen, nicht mehr auf den Anfang der Liste -- nach dem Scrollen sicherer über title adressieren. Ist der Dialog zu, kommt ok:false mit 'dialog_not_open'.

**Veraendert:** scrollt die Ergebnisspalte des Indikator-Dialogs -- der Nutzer sieht danach andere Zeilen; kein Chart-Zustand betroffen, es wird nichts angeklickt

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `direction` | str | nein | `None` | 'down' (Vorgabe) oder 'up' |
| `include_matches` | bool | nein | `None` | Trefferliste der jetzt sichtbaren Zeilen mitschicken (Vorgabe False) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt direction, moved, at_start, at_end, count, matches_included -- matches (position/id/title/source) nur bei include_matches=True
