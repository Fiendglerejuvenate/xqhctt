# Tool-Referenz: pine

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


Enthalten: **18 Tools** (`tv_pine_*`).

## Inhalt

- `tv_pine_compile_and_add_to_chart`
- `tv_pine_create_copy_from_script`
- `tv_pine_create_editor_template`
- `tv_pine_delete_script`
- `tv_pine_get_code_name`
- `tv_pine_get_compile_errors`
- `tv_pine_get_editor_name`
- `tv_pine_get_editor_source`
- `tv_pine_get_runtime_errors`
- `tv_pine_get_script_source`
- `tv_pine_lint_source_text_offline`
- `tv_pine_list_scripts`
- `tv_pine_open_chart_indicator_source`
- `tv_pine_open_script_in_editor`
- `tv_pine_rename_code_name`
- `tv_pine_rename_editor_name`
- `tv_pine_save`
- `tv_pine_set_editor_source`

### `tv_pine_compile_and_add_to_chart`

CLI: `tv_pine_compile_and_add_to_chart`

Kompiliert das Skript im Pine-Editor (Klick auf 'Dem Chart hinzufügen', data-qa-id-Selektor -- lokalisierungsunabhängig) und legt es damit auf den Chart. Kein Smart-Erkennungs-Fallback: wird der Button nicht gefunden, ist er deaktiviert oder ausgeblendet, meldet das Tool ok:false und klickt NICHTS anderes (Kernmine: der Vorgänger fiel hier auf den lokalisierten 'Speichern'-Button durch und überschrieb ein Nutzerskript). Zeigt TradingView stattdessen den 'Ungespeicherte Änderungen'-Dialog (Editor-Session an ein gespeichertes Skript gebunden), wird AUSSCHLIESSLICH 'Abbrechen' geklickt, nie 'Speichern' -- ok:false, nichts wird überschrieben. Meldet die tatsächliche Wirkung auf den Chart (chart_effect: study_added/study_updated/no_change_detected, per Vorher-Nachher-Vergleich) und die Compile-Marker (severity-gefiltert, s. pine_get_compile_errors). Sagt NICHTS darüber, ob das Skript danach auch rechnet: ein sauber kompiliertes Skript kann zur LAUFZEIT scheitern, und dieser Fehler entsteht erst während TradingView über die Kerzen rechnet -- wie lange das dauert, hängt am Skript und ist vorher unbekannt. ok:true heißt hier also 'kompiliert und auf dem Chart', NICHT 'läuft fehlerfrei'. Compile-FEHLER sind dagegen ok:false (status compile_failed): das Skript kommt dann gar nicht erst auf den Chart. Warnungen (severity < 8, etwa die Pine-v5-Veraltet-Warnung) zählen dabei NICHT als Fehler. Meldet der Nutzer, dass das Skript nicht funktioniert, oder steht am Indikator im Chart ein Fehlersymbol: tv_pine_get_runtime_errors gezielt aufrufen. NEBENWIRKUNG AUF DIE CLOUD: ist die Editor-Session an ein gespeichertes Skript gebunden, schreibt TradingViews eigener 'Dem Chart hinzufügen'-Knopf den Editor-Inhalt zusätzlich in die Cloud und überschreibt damit den gespeicherten Stand (gemessen 21.08.2026: vier Aufrufe, Version 11.0 -> 15.0). Das ist Plattformverhalten und nicht abstellbar -- das Tool misst es und meldet es in 'cloud_saved' plus einer Warnung. Wer den gespeicherten Stand behalten will, kompiliert aus einer UNGEBUNDENEN Session (tv_pine_create_editor_template) oder legt vorher eine Kopie an. Liefert ohne weitere Angabe clicked, chart_effect, added_indicator_ids, updated_indicator_ids, has_errors, error_count, warning_count, errors und cloud_saved; der Volltext der Warn-Marker (warnings) kommt nur auf Anforderung (fields, z. B. ['+warnings']).

**Veraendert:** legt das Skript ggf. als neue Studie auf dem gemeinsamen Chart-Zustand an oder aktualisiert eine bestehende -- siehe 'chart_effect' im Ergebnis für die tatsächlich eingetretene Wirkung; SPEICHERT bei gebundener Editor-Session außerdem den Editor-Inhalt in die TradingView-Cloud und überschreibt damit den dort gespeicherten Stand (TradingViews eigenes Verhalten beim 'Dem Chart hinzufügen'-Knopf, gemessen und in 'cloud_saved' gemeldet); öffnet ggf. den Pine-Editor-Dialog

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt clicked (in JEDEM Rückgabepfad gesetzt), chart_effect, added_indicator_ids, updated_indicator_ids, has_errors, error_count, warning_count, errors, cloud_saved, warnings, detail -- die übrigen Felder nur, soweit der jeweilige Pfad sie ermitteln konnte. Standard-Set: clicked, chart_effect, added_indicator_ids, updated_indicator_ids, has_errors, error_count, warning_count, errors, cloud_saved (true/false/null -- null heißt nicht feststellbar, nicht 'nein'). Nur auf Anforderung: warnings. Diagnosefeld: detail (Rohtext, nur im Nebenpfad 'Marker nach erfolgreichem Kompilieren unlesbar' -- die menschenlesbare Meldung dazu steht unabhängig von der Feldauswahl bereits im Kontrakt-Feld warnings)

### `tv_pine_create_copy_from_script`

CLI: `tv_pine_create_copy_from_script`

Legt von einem gespeicherten Pine-Skript eine KOPIE unter neuem Namen an -- 'target' (Editor-Name der Quelle) und 'new_name' sind beide Pflicht. Geht über TradingViews Menüpunkt 'Kopie erstellen...' im Pine-Titelmenü, der über seine Icon-Signatur erkannt wird (nicht über lokalisierten Text). Steuert die Bindung selbst an: ist die Session nicht bereits an 'target' gebunden, wird zuerst über TradingViews Öffnen-Dialog dorthin gebunden (dieselbe Mechanik wie tv_pine_open_script_in_editor). Vor dem Klick wird der Bindungszustand erneut gelesen -- zeigt er nicht GENAU auf 'target', bricht das Tool ab, ok:false, kein Klick. Existiert 'new_name' bereits, bricht es ebenfalls ab, ohne das Menü zu öffnen. Der CODE-NAME im indicator()/strategy()-Aufruf wird NICHT mitgeaendert: Kopie und Original tragen danach denselben Code-Namen, nur ihre Editor-Namen unterscheiden sich (TradingView erlaubt das ausdrücklich; zum Angleichen tv_pine_rename_code_name). Die Editor-Session ist danach an die KOPIE gebunden -- ein anschließendes tv_pine_save schreibt in sie, nicht ins Original. Schreibt SOFORT in die Cloud. Verifiziert danach über pine_list_scripts: Bestand genau +1, Zielname genau einmal unter neuer ID, Quelle unverändert. Lässt den Editor OFFEN -- zum Schließen tv_ui_close_panel mit panel='pine-editor'.

**Veraendert:** legt ein NEUES Cloud-Skript an (die Kopie, sofort in der Cloud wirksam) und bindet die Editor-Session daran -- die Bindung an die Quelle ist danach gelöst; lässt Quelltext und Code-Name der Kopie unangetastet; bindet die Session ggf. zuvor an 'target' (TradingViews Öffnen-Dialog); öffnet den Editor ggf. zuvor (gemeinsame Chart-UI) und lässt ihn offen stehen; bricht ohne jeden Klick ab, wenn die Session nicht an 'target' gebunden werden kann oder 'new_name' bereits vergeben ist

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `target` | str | ja | — | Editor-Name des Skripts, von dem kopiert wird |
| `new_name` | str | ja | — | Editor-Name der Kopie (muss frei sein) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt target, new_name, source_script_id, copy_script_id, code_name (unverändert aus dem Quelltext), before_count, after_count; status 'copied' bei Erfolg

### `tv_pine_create_editor_template`

CLI: `tv_pine_create_editor_template`

Legt über TradingViews eigenes Titelmenü ('Neu erstellen' -> Indicator/Strategy/Library) ein neues Editor-Template an -- TradingViews EIGENER Lizenzkopf samt '© <Nutzername>', kein selbst geschriebenes Minimal-Snippet. ERSETZT NUR DEN EDITOR-INHALT -- legt KEIN Skript in der TradingView-Cloud an (dafür: pine_save). Die Editor-Session ist danach ungebunden: ein nachfolgender pine_save legt zuverlässig ein NEUES Cloud-Skript an. Öffnet den Editor bei Bedarf. Trägt der Editor bereits ungespeicherte Änderungen an einem GESPEICHERTEN Cloud-Skript, bricht das Tool ab, statt TradingViews Speichern-Rückfrage zu beantworten. Steht dagegen kein gespeichertes Skript dahinter -- ungebundene Session ODER Bindung an einen nie gespeicherten Entwurf --, wird die Rückfrage mit 'Nicht speichern' beantwortet; der verworfene Text kommt in data.discarded_draft zurück. Ob ein Entwurf vorliegt, wird an der Skriptliste gemessen (die führt nur Gespeichertes); lässt sie sich nicht lesen, gilt die strengere Lesart und das Tool bricht ab. Damit ist dies der Weg aus einer Session, die an einen ungespeicherten Entwurf gebunden ist -- wer den Entwurf BEHALTEN will, nimmt stattdessen pine_save.

**Veraendert:** ersetzt den Inhalt des geoeffneten Pine-Editors durch TradingViews eigenes Template und löst dabei die Bindung der Editor-Session an ein zuvor gebundenes Cloud-Skript; verwirft dabei ggf. einen ungespeicherten Entwurf, hinter dem kein gespeichertes Cloud-Skript steht (liefert ihn in data.discarded_draft zurück); legt selbst KEIN Cloud-Skript an; öffnet den Editor ggf. zuvor (gemeinsame Chart-UI)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `script_type` | str | nein | `'indicator'` | 'indicator' (Vorgabe), 'strategy' oder 'library' |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt script_type, source, cloud_script_created (immer false), discarded_draft (verworfener Entwurf oder null)

### `tv_pine_delete_script`

CLI: `tv_pine_delete_script`

Löscht ein gespeichertes Pine-Skript ENDGUELTIG -- es gibt keinen Papierkorb und keinen Weg zurück, auch nicht zum Quelltext. 'name' ist der Editor-Name (der Eintrag in der Bibliothek) und muss dort GENAU EINMAL vorkommen; bei zwei gleichnamigen Skripten bricht das Tool ab, statt zu raten. 'confirm' muss ausdrücklich gesetzt sein, sonst passiert nichts. Gelöscht wird über den Entfernen-Knopf im Öffnen-Dialog; TradingViews Rückfrage wird nur dann bestätigt, wenn ihr Text den Zielnamen nennt -- steht dort ein anderer Name, wird abgebrochen. Verifiziert danach über pine_list_scripts: die Ziel-ID ist weg und der Bestand genau um eins kleiner. Lässt den Editor offen.

**Veraendert:** LOESCHT ein Pine-Skript endgültig aus der TradingView-Cloud (unumkehrbar, kein Papierkorb); öffnet dafür den Pine-Editor und TradingViews Öffnen-Dialog und schließt den Dialog danach wieder; ohne confirm=True wird nichts geklickt und nichts gelöscht

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | ja | — | Editor-Name des Skripts (Eintrag in der Bibliothek) |
| `confirm` | bool | nein | `None` | Muss True sein -- ohne diese Bestätigung wird nichts gelöscht |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt name, script_id, before_count und after_count; status 'deleted' bei Erfolg. Auf die gefilterte Trefferliste des Öffnen-Dialogs wird gepollt (sie baut sich nach dem Tippen in die Suche neu auf) -- 'script_not_visible' meldet das Tool erst, wenn die Zeile über das ganze Fenster ausbleibt, und nennt dann search_poll_attempts

### `tv_pine_get_code_name`

CLI: `tv_pine_get_code_name`

Liest den CODE-NAMEN aus dem Editor-Text: den Titel im indicator()/strategy()/library()-Aufruf. Das ist der Name, den der Chart in der Legende zeigt. Er ist NICHT zwingend der Editor-Name (so heißt das Skript in TradingViews Bibliothek und im Öffnen-Dialog) -- beide dürfen auseinanderlaufen, TradingView erlaubt das ausdrücklich; den Editor-Namen liefert tv_pine_get_editor_name. Gelesen wird der AKTUELLE Editor-Text, auch ungespeichert. Die Deklaration wird gesucht, nicht an einer Zeilennummer erwartet -- ein Lizenzkopf davor stört nicht. Der Titel wird in jeder Schreibweise gefunden, die Pine erlaubt: in einfachen wie doppelten Anführungszeichen und als benannter Parameter title=. GRENZE: Er muss auf EINER Zeile beginnen und enden -- eine über mehrere Zeilen umgebrochene Deklaration wird nicht gefunden. Dann ist das kein Absturz: ok:false mit status 'code_name_not_found'.

**Veraendert:** öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); liest ausschließlich, verändert den Editor-Inhalt nicht

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt code_name und line (1-basierte Zeile der Deklaration)

### `tv_pine_get_compile_errors`

CLI: `tv_pine_get_compile_errors`

Liest die Compile-Diagnosen des zuletzt kompilierten Pine-Skripts aus den Monaco-Markern und filtert nach severity: nur severity>=8 (Error) zählt in 'has_errors'/'errors' -- severity<8 (Warning/Info/Hint, z. B. eine Pine-v5-Veraltet-Warnung) landet in 'warnings', nicht in 'has_errors'. Kompiliert selbst NICHT neu -- vorher pine_compile_and_add_to_chart aufrufen, sonst zeigt dies den Stand des letzten Kompilier-Laufs.

**Veraendert:** öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); verändert nichts

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt has_errors, error_count, warning_count, errors, warnings

### `tv_pine_get_editor_name`

CLI: `tv_pine_get_editor_name`

Liest den EDITOR-NAMEN des gerade im Pine-Editor geoeffneten Skripts -- so heißt es in TradingViews Bibliothek und im Öffnen-Dialog, und genau dieses Skript würde ein tv_pine_save ohne weiteres Zutun aktualisieren. Der Editor-Name ist NICHT zwingend derselbe wie der Code-Name (der Titel im indicator()/strategy()-Aufruf, den der Chart in der Legende zeigt) -- beide dürfen auseinanderlaufen, TradingView erlaubt das ausdrücklich; den Code-Namen liefert tv_pine_get_code_name. Ist die Session ungebunden (nie gespeichert, oder nach tv_pine_create_editor_template), ist das kein Fehler: ok:true mit status 'unbound' und editor_name null -- ein tv_pine_save legt dann ein NEUES Skript an. Den lokalisierten Anzeigetext, den TradingView in diesem Zustand führt (deutsch: 'Unbenanntes Skript'), trägt dann unbound_placeholder. Der ist reiner Anzeigetext und KEIN Skriptname: als 'name' an tv_pine_save weitergereicht legte er ein Skript namens 'Unbenanntes Skript' an. Ob eine Session gebunden ist, entscheidet ausschließlich bound/status -- NIE ein Textvergleich: der Platzhalter ist lokalisiert, und ein echtes Skript darf tatsächlich 'Unbenanntes Skript' heißen. Öffnet den Editor bei Bedarf, weil der Bindungszustand nur bei geoeffnetem Editor lesbar ist. Für den ganzen Bestand: tv_pine_list_scripts.

**Veraendert:** öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); liest ausschließlich, verändert weder Editor-Inhalt noch Bindung noch Cloud

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt bound, editor_name (Eintrag in der Bibliothek, null wenn ungebunden), unbound_placeholder (nur wenn ungebunden: TradingViews lokalisierter Anzeigetext, kein Skriptname) und script_id; status unterscheidet ok (gebunden) von unbound (ungebunden)

### `tv_pine_get_editor_source`

CLI: `tv_pine_get_editor_source`

Liest den aktuellen Code aus dem Pine-Editor. Öffnet den Editor bei Bedarf (unverändert, falls schon offen). Der Quelltext kann groß werden (Altprojekt maass 200 KB+).

**Veraendert:** öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); verändert den Editor-Inhalt nicht

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt source, length, line_count

### `tv_pine_get_runtime_errors`

CLI: `tv_pine_get_runtime_errors`

Liest Pine-LAUFZEITfehler über die Roh-Objekt-API (dataSources()[i].status()), locale-frei -- deckt die Lücke, die pine_get_compile_errors (nur Compile-Zeit-Marker) und die Editor-Konsole beide nicht sehen. Liefert je Studie 'has_runtime_error'; im Fehlerfall zusätzlich 'code', eine aufgelöste Fehlermeldung (Platzhalter aus 'ctx' eingesetzt) und 'line' aus dem Stack-Trace. Ausgeblendete Studies liefern gemessen weder type 2 noch type 3 -- 'has_runtime_error' bleibt dort 'null' statt eines erratenen 'false'. Optional auf eine Study per 'indicator_id' einschränken (Indikator-ID aus chart_get_state). ZEITPUNKT BEACHTEN: gelesen wird der Zustand im Moment der Abfrage. Ein Laufzeitfehler entsteht erst, während TradingView das Skript über die Kerzen rechnet, und wie lange das dauert, ist vorher unbekannt -- 'has_runtime_error: false' heißt 'jetzt kein Fehler eingetragen', nicht 'fehlerfrei durchgelaufen'. Direkt nach dem Kompilieren aufgerufen kann der Weg einen Fehler also noch nicht sehen; im Zweifel erneut fragen. Liefert ohne weitere Angabe je Indikator indicator_id, description, visible, has_runtime_error, code, message und line, dazu count; die unveränderten Rohfelder (raw) kommen nur auf Anforderung (fields, z. B. ['+raw']).

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Optionale Indikator-ID -- ohne Angabe alle Study-Quellen |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicators (indicator_id/description/visible/has_runtime_error/code/message/line/raw), count. Standard-Set je Indikator: indicator_id, description, visible, has_runtime_error, code, message, line -- dazu count. Diagnosefeld (nur auf Anforderung): raw

### `tv_pine_get_script_source`

CLI: `tv_pine_get_script_source`

Liest den QUELLTEXT eines gespeicherten Pine-Skripts per exaktem EDITOR-NAMEN (dem Bibliothekseintrag) ODER CODE-NAMEN (dem Titel aus dem indicator()/strategy()-Aufruf), Groß-/Kleinschreibung egal -- über die interne pine-facade-API, unter 1s. Reines Lesen: es FASST DEN PINE-EDITOR NICHT AN -- es öffnet ihn nicht, ersetzt seinen Inhalt nicht und ändert die Bindung der Editor-Session nicht. Wer ein Skript zum BEARBEITEN in den Editor holen will, nimmt tv_pine_open_script_in_editor (das bindet die Session, sodass ein späteres tv_pine_save genau dieses Skript aktualisiert). Welcher der beiden Namen den Treffer erzeugt hat, steht als matched_by im Ergebnis; die Namen des getroffenen Skripts kommen getrennt als editor_name und code_name zurück. NUR exakter Treffer, kein Teilstring-Fallback: im Zweifel scheitert das Tool, statt den Quelltext des falschen Skripts zu liefern. Zum Auflisten: tv_pine_list_scripts. Liefert ohne weitere Angabe editor_name, code_name, script_id und source; matched_by (über welchen der beiden Namen der Treffer zustande kam) kommt nur auf Anforderung (fields, z. B. ['+diagnose']). Ist out_file gesetzt, wird der Quelltext UTF-8-kodiert in diese Datei geschrieben; source fällt dann aus dem Standard-Set (bei großen Skripten zehntausende Zeichen) und ist über ['+source'] weiterhin abrufbar, dafür kommen out_file und length (Zeichenzahl) mit. GRENZE: Es sieht nur die EIGENE Bibliothek. Ein fremdes Chart-Skript (pineId beginnt mit PUB;) findet es NICHT -- weder dieses Tool noch tv_pine_open_script_in_editor; dort kommt script_not_found. Den Quelltext eines solchen Skripts liest tv_pine_open_chart_indicator_source über die Entity-ID aus tv_chart_get_state.

**Veraendert:** keine -- fasst weder den Pine-Editor noch die Cloud an; öffnet den Editor NICHT, ersetzt seinen Inhalt NICHT und ändert den Bindungszustand der Editor-Session NICHT (reiner Lesezugriff über die interne API). Einzige Wirkung außerhalb der Antwort: die Datei unter out_file, falls angegeben

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | ja | — | Exakter Editor-Name ODER Code-Name des Skripts (case-insensitive); welcher gegriffen hat, sagt matched_by |
| `out_file` | str | nein | `None` | Optional: absoluter Pfad, in den der Quelltext UTF-8-kodiert geschrieben wird (der Prozess läuft Windows-nativ, also z. B. D:\pfad\skript.pine -- kein /tmp, kein relativer Pfad). Gesetzt fällt source aus dem Standard-Set und bleibt über fields=['+source'] abrufbar |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt editor_name, code_name, matched_by ('editor_name' oder 'code_name' -- über welchen der beiden der Treffer zustande kam), script_id und source -- bei gesetztem out_file zusätzlich out_file (der geschriebene Pfad) und length (Zeichenzahl des Quelltextes). Standard-Set: editor_name, code_name, script_id, source; mit out_file statt source die Felder out_file und length. Diagnose: matched_by. Scheitert das Schreiben: ok:false mit status out_file_write_failed

### `tv_pine_lint_source_text_offline`

CLI: `tv_pine_lint_source_text_offline`

Statische Analyse eines Pine-Quelltexts OHNE Compile -- reine Heuristik (Array-Zugriffe außerhalb der Grenzen als error, .first()/.last() auf möglicherweise leeren Arrays als warning, strategy.entry/close ohne strategy()-Deklaration als error, alte Versions-Pragma als info). Kein Browserzugriff, keine Nebenwirkung -- der Quelltext wird als Parameter übergeben, nicht aus dem Editor gelesen.

**Veraendert:** keine (reine Textanalyse, kein Browserzugriff)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `source` | str | ja | — | Pine-Quelltext, der analysiert werden soll |

**Liefert:** Kontrakt-Ergebnis; data trägt issue_count, diagnostics (line/column/message/severity)

### `tv_pine_list_scripts`

CLI: `tv_pine_list_scripts`

Listet gespeicherte Pine-Skripte (id, editor_name, code_name, version, modified) über die interne pine-facade-API. Braucht den Editor nicht geoeffnet. EDITOR-NAME ist der Eintrag in TradingViews Bibliothek und im Öffnen-Dialog (tv_pine_get_editor_name liest ihn für das gerade geoeffnete Skript), CODE-NAME der Titel aus dem indicator()/strategy()-Aufruf, den der Chart in der Legende zeigt (tv_pine_get_code_name). Beide dürfen auseinanderlaufen, TradingView erlaubt das ausdrücklich; liefert TradingView keinen Editor-Namen, steht dort null statt eines Rückfalls auf den Code-Namen. Liefert je Skript ohne weitere Angabe id, editor_name und modified, dazu count; code_name und version kommen nur auf Anforderung (fields, z. B. ['+code_name']) -- gemessen 20.08.2026: 14.768 Zeichen bei 66 Skripten.

**Veraendert:** keine (reiner Lesezugriff über die interne API)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt scripts (Liste mit id, editor_name, code_name, version, modified) und count. Standard-Set je Skript: id, editor_name, modified -- dazu count. Nur auf Anforderung: code_name, version

### `tv_pine_open_chart_indicator_source`

CLI: `tv_pine_open_chart_indicator_source`

Liest den QUELLTEXT eines Indikators, der bereits im Chart liegt, über seine ENTITY-ID aus tv_chart_get_state -- der einzige Weg zum Quelltext eines FREMDEN, quelloffen veröffentlichten Skripts (pineId beginnt mit PUB;). tv_pine_get_script_source und tv_pine_open_script_in_editor sehen nur die eigene Bibliothek und melden dort script_not_found. Geht über TradingViews Oberfläche: Quellcode-Icon der Legendenzeile anklicken, Pine-Editor öffnet sich, Quelltext auslesen. GRENZE: Bei einem eingebauten Indikator (z. B. Volume) und bei einem GESCHUETZT veröffentlichten Skript gibt es kein Quellcode-Icon -- dann ok:false mit status source_button_not_available, ohne Klick. GRENZE: Trägt der Editor ungespeicherte Änderungen an einem GEBUNDENEN Cloud-Skript, bricht das Tool ab (unsaved_changes_in_editor), statt TradingViews Speichern-Rückfrage zu beantworten. Ein Entwurf in einer UNGEBUNDENEN Session wird dagegen verworfen -- TradingView fragt dabei nicht -- und kommt als discarded_draft zurück. NACH dem Aufruf ist die Editor-Session an das geoeffnete Skript gebunden und bei einem fremden Skript schreibgeschützt (read_only). Der Anker wird VOR dem Klick dreifach gemessen (Zeile, Icon-Signatur, Trefferprobe an der Klickstelle); trifft eine Messung nicht zu, sagt das Tool ab -- 28 px daneben sitzt 'Entfernen'.

**Veraendert:** öffnet den Pine-Editor und BINDET die Editor-Session an das Skript des Indikators; der bisherige Editor-Inhalt wird ersetzt (ein ungespeicherter Entwurf einer ungebundenen Session geht dabei verloren und kommt als discarded_draft zurück). Bewegt den Mauszeiger über die Legendenzeile und klickt dort EINEN Knopf. Berührt den Chart-Zustand nicht: kein Indikator wird entfernt, hinzugefügt oder umgestellt; schreibt nichts in die TradingView-Cloud

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | ja | — | ID des Indikators aus tv_chart_get_state (z. B. 'WSag5V') |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt indicator_id, indicator_name, pine_id, source, length, line_count, read_only, bound_script_name und discarded_draft. Absagen ohne Klick: indicator_not_in_legend, source_button_not_available, source_icon_signature_mismatch, click_target_mismatch, click_target_overlaps_neighbour, click_target_not_reachable, unsaved_changes_in_editor

### `tv_pine_open_script_in_editor`

CLI: `tv_pine_open_script_in_editor`

Bindet die Pine-Editor-Session an ein bestehendes Cloud-Skript (exakter EDITOR-NAME, Groß-/Kleinschreibung egal) -- über TradingViews eigenen Öffnen-Dialog, den einzigen gemessenen Weg, der den Bindungszeiger umstellt. Adressiert wird ausschließlich über den Editor-Namen, den Eintrag in TradingViews Bibliothek: der Öffnen-Dialog listet nur diesen. Ein CODE-NAME (der Titel aus dem indicator()/strategy()-Aufruf) findet hier KEINE Zeile -- wer nur ihn kennt, schlägt den Editor-Namen erst über tv_pine_list_scripts nach. Erst nach dem Binden aktualisiert pine_save dieses Skript (status: saved_updated); tv_pine_get_script_source liest den Quelltext nur AUS und fasst den Editor gar nicht erst an. Nur exakter Namenstreffer, bei mehreren gleichnamigen Skripten Abbruch -- gleichnamig zählt dabei ohne Rücksicht auf Groß-/Kleinschreibung. Trägt der Editor ungespeicherte Änderungen an einem bereits GEBUNDENEN Skript, bricht das Tool ab, statt TradingViews Speichern-Rückfrage zu beantworten. Ist die Session dagegen UNGEBUNDEN (Normalfall nach dem Laden von TradingView), wird der lokale Entwurf verworfen -- kein Cloud-Skript kann dabei Schaden nehmen; der verworfene Text kommt als 'discarded_draft' zurück. Dauert rund 5-8s (Oberflächenweg mit Cloud-Roundtrip), während das bloße LESEN des Quelltextes über tv_pine_get_script_source unter 1s bleibt. GRENZE: Es sieht nur die EIGENE Bibliothek. Ein fremdes Chart-Skript (pineId beginnt mit PUB;) findet es NICHT -- weder dieses Tool noch tv_pine_get_script_source; dort kommt script_not_found. Den Quelltext eines solchen Skripts liest tv_pine_open_chart_indicator_source über die Entity-ID aus tv_chart_get_state.

**Veraendert:** wählt das Skript in TradingViews Öffnen-Dialog aus: die Editor-Session wird an dieses Cloud-Skript GEBUNDEN und dessen Quelltext ersetzt den Editor-Inhalt -- ein nachfolgendes pine_save mit demselben Namen aktualisiert damit dieses Skript; öffnet den Editor ggf. zuvor (gemeinsame Chart-UI); schreibt selbst NICHTS in die Cloud

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | ja | — | Exakter EDITOR-NAME des Zielskripts (case-insensitive) -- nicht der Code-Name, den der Öffnen-Dialog nicht kennt |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt name, script_id, bound_script_name, previous_script_name; status 'bound' bei erfolgreichem Wechsel

### `tv_pine_rename_code_name`

CLI: `tv_pine_rename_code_name`

Setzt den CODE-NAMEN im Editor-Text: den Titel im indicator()/strategy()/library()-Aufruf, also den Namen, den der Chart in der Legende zeigt. Ersetzt AUSSCHLIESSLICH diesen Titel -- alle übrigen Zeilen und der Rest der Deklarationszeile (weitere Parameter, Zeilenende) bleiben zeichengleich stehen. Die Deklaration wird gesucht, nicht an einer Zeilennummer erwartet -- ein Lizenzkopf davor stört nicht; die Anführungszeichen-Art des Originals (' oder ") bleibt erhalten, und der Titel wird auch als benannter Parameter title= gefunden. GRENZE: Er muss auf EINER Zeile beginnen und enden -- bei einer über mehrere Zeilen umgebrochenen Deklaration bricht das Tool mit 'code_name_not_found' ab und ändert nichts. SPEICHERT NICHT: die Änderung steht im Editor und wird erst mit tv_pine_save in der Cloud wirksam. Ändert NICHT den Editor-Namen (den Bibliothekseintrag) -- dafür gibt es tv_pine_rename_editor_name.

**Veraendert:** ersetzt den Titel in der Deklarationszeile des geoeffneten Pine-Editors; öffnet den Editor ggf. zuvor (gemeinsame Chart-UI) und lässt ihn offen; berührt keine TradingView-Cloud

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `new_name` | str | ja | — | Neuer Code-Name (Titel im indicator()/strategy()-Aufruf) |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt previous_code_name, code_name und line

### `tv_pine_rename_editor_name`

CLI: `tv_pine_rename_editor_name`

Benennt ein bereits gespeichertes Pine-Skript um -- 'target' (aktueller Name) und 'new_name' sind beide Pflicht. Steuert die Bindung selbst an: ist die Session nicht bereits an 'target' gebunden, wird zuerst über TradingViews Öffnen-Dialog dorthin gebunden (dieselbe Mechanik wie tv_pine_open_script_in_editor). Vor dem Klick auf 'Umbenennen...' wird der Bindungszustand erneut gelesen -- zeigt er nicht GENAU auf 'target', bricht das Tool ab, ok:false, kein Klick. Existiert 'new_name' bereits unter einer anderen Skript-ID, bricht das Tool ebenfalls ab, ohne das Menü zu öffnen. Ändert AUSSCHLIESSLICH den EDITOR-NAMEN -- so heißt das Skript in TradingViews Bibliothek und im Öffnen-Dialog. Der Quelltext wird NICHT angefasst: der Code-Name im indicator()/strategy()-Aufruf bleibt stehen, wie er ist (dafür gibt es tv_pine_rename_code_name). Beide dürfen auseinanderlaufen, TradingView erlaubt das -- der Chart zeigt dann den Code-Namen, der Öffnen-Dialog den Editor-Namen. PRUEFT NICHT, welcher Quelltext im Editor steht: das Ergebnisfeld bound_script_code_name kommt aus der Bibliothek und beschreibt das umbenannte SKRIPT, nicht den Editor-Inhalt. Schreibt SOFORT in die Cloud, ein tv_pine_save ist dafür nicht nötig. Verifiziert danach über pine_list_scripts: neuer Name, dieselbe Skript-ID, unveränderte Bestandszahl. Lässt den Editor OFFEN -- zum Schließen tv_ui_close_panel mit panel='pine-editor'.

**Veraendert:** benennt den EDITOR-NAMEN eines bestehenden Cloud-Skripts um (der Bibliothekseintrag, sofort in der Cloud wirksam) und lässt den Quelltext unangetastet; bindet die Editor-Session ggf. zuvor an 'target' (TradingViews Öffnen-Dialog); öffnet den Editor ggf. zuvor (gemeinsame Chart-UI) und lässt ihn offen stehen; bricht ohne jeden Klick ab, wenn die Session nicht an 'target' gebunden werden kann oder 'new_name' bereits vergeben ist

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `target` | str | ja | — | Heutiger Editor-Name des Skripts (Eintrag in der Bibliothek) |
| `new_name` | str | ja | — | Neuer Editor-Name (Eintrag in der Bibliothek) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt target, new_name, script_id, bound_script_code_name (der Titel aus dem indicator()-Aufruf des umbenannten Skripts, aus der BIBLIOTHEK gelesen und vom Umbenennen unberührt -- KEINE Aussage darüber, welcher Quelltext gerade im Editor steht); status 'renamed' bei Erfolg

### `tv_pine_save`

CLI: `tv_pine_save`

Speichert das Skript im Pine-Editor per Ctrl+S (macOS: Cmd+S) in die TradingView-Cloud. 'name' ist Pflicht und benennt das Ziel ausdrücklich. Der Bindungszustand der Editor-Session wird VOR dem Tastendruck festgestellt: ist die Session an ein Cloud-Skript gebunden, DESSEN NAME NICHT 'name' entspricht, bricht das Tool mit ok:false ab, OHNE Ctrl+S zu drücken -- ein Direkt-Speichern ohne Rückfrage könnte sonst ein anderes, gebundenes Skript überschreiben. Entspricht der gebundene Name 'name', wird direkt gespeichert (status: saved_updated). Ist die Session ungebunden, wird ein neues Skript über den Namensdialog angelegt (status: saved_new). Hängt die Session an einem nie GESPEICHERTEN Entwurf, gilt derselbe Weg wie bei einer ungebundenen Session -- es gibt kein Cloud-Skript, das überschrieben werden könnte, also wird regulär neu angelegt statt mit bound_to_different_script abzubrechen. Gemessen wird das an der Skriptliste (die führt nur Gespeichertes); lässt sie sich nicht lesen, gilt die strengere Lesart und der Aufruf bricht ab. Beim AKTUALISIEREN eines gebundenen Skripts (saved_updated) wird der Erfolg an der Cloud-Bibliothek belegt, nicht am Speichern-Knopf: Version und Änderungszeitpunkt des Zielskripts werden VOR dem Ctrl+S gelesen und danach gepollt, bis sie sich ändern. Der DOM-Merker unterscheidet 'gerade gespeichert' nicht von 'war schon vorher gespeichert' und meldete deshalb Erfolge, die nie stattfanden (gemessen 20.08.2026). Ist der Vorher-Stand nicht lesbar, wird gar nicht erst gedrückt (status: revision_check_failed). Trägt der Editor gar keine ungespeicherten Änderungen mehr, ist das Ziel bereits erreicht: ok:true mit status already_saved, ohne Tastendruck und ohne neue Version -- häufigste Ursache ist ein vorangegangenes tv_pine_compile_and_add_to_chart, das den Editor-Inhalt schon mitgespeichert hat. Vorher meldete dieser Fall ok:false/not_confirmed_saved_direct, weil sich die Revision nicht mehr änderte (gemessen 21.08.2026). Gedacht für pine_create_editor_template -> pine_set_editor_source -> pine_save (neu). Zum AKTUALISIEREN muss die Editor-Session bereits an das Zielskript gebunden sein -- dafür gibt es tv_pine_open_script_in_editor; tv_pine_get_script_source stellt diese Bindung NICHT her, es liest den Quelltext nur aus und fasst den Editor gar nicht an. Lässt den Editor OFFEN -- zum Schließen tv_ui_close_panel mit panel='pine-editor'. Liefert ohne weitere Angabe name, saved, editor_name und code_name; wie lange eine verzögerte Bestätigung gedauert hat (confirmed_after_seconds, observe_timeline) kommt nur auf Anforderung (fields, z. B. ['+diagnose']).

**Veraendert:** speichert das im Editor geoeffnete Skript in der TradingView-Cloud -- als NEUES Skript (ungebundene Session, Namensdialog) oder als AKTUALISIERUNG des per 'name' bestätigten, bereits gebundenen Skripts; bricht ohne jeden Tastendruck ab, wenn eine gebundene Session nicht zum angeforderten Namen passt; öffnet den Pine-Editor bei Bedarf und lässt ihn offen stehen

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | ja | — | Editor-Name, unter dem gespeichert werden soll (Eintrag in der Bibliothek) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt name, saved sowie die beiden nach dem Speichern frisch gelesenen Namen des Skripts: editor_name (der Eintrag in TradingViews Bibliothek) und code_name (der Titel aus dem indicator()/strategy()-Aufruf) -- das Standard-Set, ohne weitere Angabe. Was sich nicht lesen lässt, steht als null da und kippt das Speicher-Ergebnis nicht. Fehlerpfade tragen statt der beiden Namen title_button_text -- den bloßen Anzeigetext des Titel-Knopfes; Fehlerantworten kennen keine Feldauswahl und kommen immer vollständig. Status unterscheidet saved_new (neu angelegt) von saved_updated (bestehendes, per name bestätigtes Skript aktualisiert). Bestätigt TradingView das Speichern nicht sofort, sondern erst im Lauf des Poll-Fensters, ist das trotzdem ein Erfolg -- data trägt dann zusätzlich confirmed_after_seconds und die rohe Zeitreihe observe_timeline (beides Diagnosefelder, nur auf Anforderung), und eine Warnung nennt die Dauer. Erst wenn die Bestätigung über das GANZE Fenster ausbleibt, lautet der Status not_confirmed_saved. Im direkten Pfad (saved_updated) trägt data zusätzlich version -- die Cloud-Version nach dem Speichern, also den Wert, an dem der Erfolg gemessen wurde (Diagnosefeld). Bleibt sie über das ganze Fenster unverändert, lautet der Status not_confirmed_saved_direct und die Zeitreihe liegt bei

### `tv_pine_set_editor_source`

CLI: `tv_pine_set_editor_source`

Schreibt Code in den Pine-Editor (überschreibt den kompletten Editor-Inhalt) und verifiziert INTERN Zeichengleichheit gegen die sofortige Rücklesung -- inklusive Umlauten/Sonderzeichen. Speichert NICHTS in der Cloud (dafür: pine_save). Öffnet den Editor bei Bedarf. Liefert ohne weitere Angabe length und line_count; die Rücklesung selbst (source) -- derselbe Text, den der Aufrufer gerade gesendet hat -- kommt nur auf Anforderung (fields, z. B. ['+source']). Gemessen 20.08.2026: 127.080 Zeichen über 17 Aufrufe.

**Veraendert:** ersetzt den Inhalt des geoeffneten Pine-Editors; öffnet ihn ggf. zuvor (gemeinsame Chart-UI); berührt keine TradingView-Cloud

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `source` | str | ja | — | Pine-Quelltext, der den Editor-Inhalt ersetzt |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt source, length, line_count. Standard-Set: length, line_count. Nur auf Anforderung: source (die Rücklesung des gesendeten Textes)
