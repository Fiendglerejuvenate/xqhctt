# Tool-Referenz: replay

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


Enthalten: **7 Tools** (`tv_replay_*`).

## Inhalt

- `tv_replay_get_status`
- `tv_replay_jump_to_end`
- `tv_replay_reset_to_start`
- `tv_replay_set_autoplay`
- `tv_replay_start`
- `tv_replay_step_bars`
- `tv_replay_stop`

### `tv_replay_get_status`

CLI: `tv_replay_get_status`

Liest den Zustand der Balkenwiedergabe: ob sie läuft, an welchem Zeitpunkt sie steht, ob sie selbständig weiterläuft, welche Auflösungen die Wiedergabe zulässt und wie weit die Daten zurückreichen. Alle Zeitpunkte kommen als ISO-8601 in UTC. Läuft eine Handelssitzung im Wiedergabemodus, trägt 'trading' zusätzlich Position, Gewinn und Anzahl der Geschäfte -- gelesen aus dem Bericht der Wiedergabe-Strategie, nicht aus der Oberfläche. Erste Anlaufstelle bei der Frage, ob die Datentools gerade Vergangenheitswerte liefern: dafür zählt 'at_past_point' -- steht es auf true, endet die Bar-Reihe am Wiedergabe-Zeitpunkt. Davon zu trennen ist 'mode_active': der Wiedergabe-Modus ist eingeschaltet (Leiste offen). Nach einem Sprung ans Ende gilt mode_active weiter, at_past_point nicht mehr -- dann liefern die Datentools wieder Gegenwartswerte, obwohl die Wiedergabe sichtbar läuft. Browser, Profil und Port kommen aus der Konfiguration; die optionalen Argumente haben Vorrang. Liefert ohne weitere Angabe available, mode_active, at_past_point, autoplay, current_date, current_resolution, symbol; die übrigen zwölf Felder (u. a. trading, resolutions, bar_count, saved_session_dialog) sind Diagnose des laufenden Wiedergabe-Prozesses und kommen nur auf Anforderung (fields, z. B. ['+diagnose'] oder ['alles']).

**Veraendert:** keine (reiner Lesezugriff)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt mode_active, at_past_point, status_code, status_text, autoplay, autoplay_delay_ms, current_date, selected_date, earliest_date, resolutions, current_resolution, auto_resolution, symbol, chart_resolution, bar_count, last_bar_time, trading (oder null) und saved_session_dialog. Standard-Set: available, mode_active, at_past_point, autoplay, current_date, current_resolution, symbol. Diagnose: die übrigen zwölf Felder

### `tv_replay_jump_to_end`

CLI: `tv_replay_jump_to_end`

Spult die Wiedergabe bis ans Ende der Aufzeichnung vor und BLEIBT im Wiedergabe-Modus -- die Leiste bleibt offen, ausgeschaltet wird sie nur über tv_replay_stop oder den Wiedergabe-Knopf. Danach steht 'mode_active' auf true und 'at_past_point' auf false: die Wiedergabe läuft, steht aber in der Gegenwart, weshalb die Datentools wieder Gegenwartswerte liefern. Gegengeprüft gegen den Endsprung-Knopf der Leiste, der dasselbe tut. Wartet, bis der Stand steht, statt eine feste Zeit abzusitzen.

**Veraendert:** schiebt den Wiedergabe-Zeitpunkt bis ans Ende der Aufzeichnung; der Wiedergabe-Modus bleibt dabei eingeschaltet, die Bar-Reihe reicht danach wieder bis in die Gegenwart

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt current_date, date_before, last_bar_time, bar_time_before, settled, mode_active, at_past_point, autoplay, status_code und status_text

### `tv_replay_reset_to_start`

CLI: `tv_replay_reset_to_start`

Setzt die laufende Wiedergabe auf ihren Startpunkt zurück -- denselben Zeitpunkt, mit dem tv_replay_start begonnen hat. Der Startpunkt muss nicht mitgegeben werden; er kommt aus zwei Quellen: solange die Wiedergabe in der Vergangenheit steht, aus TradingView selbst, danach aus einem Merker, den tv_replay_start in der Chartseite hinterlegt ('start_source' nennt die benutzte Quelle). Den Merker braucht es, weil TradingView den eigenen Startpunkt beim Sprung ans Ende verwirft -- sonst wäre 'zurück zum Anfang' genau nach einem Durchlauf unmöglich. Ein Neuladen der Seite löscht ihn; dann meldet das Tool 'no_start_point', statt zu raten. Die Wiedergabe bleibt aktiv, nur der Zeitpunkt geht zurück -- gehandelte Positionen der Sitzung bleiben bestehen. Ein laufendes selbständiges Abspielen wird NICHT angehalten (dafür tv_replay_set_autoplay), aber gemeldet.

**Veraendert:** setzt den Wiedergabe-Zeitpunkt des gemeinsamen Chart-Zustands auf den Startpunkt zurück; die Bar-Reihe endet danach wieder dort, alle lesenden Datentools zeigen entsprechend einen früheren Ausschnitt

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt start_date, start_source (tradingview|gemerkt), current_date, date_before, last_bar_time, arrived, autoplay, status_code und status_text

### `tv_replay_set_autoplay`

CLI: `tv_replay_set_autoplay`

Startet oder stoppt das selbständige Abspielen der Balkenwiedergabe und setzt die Geschwindigkeit. 'running' true startet, false hält an; ohne Angabe bleibt der Lauf-Zustand, wie er ist (dann lässt sich allein die Geschwindigkeit ändern). 'speed' nimmt die Beschriftung der Oberfläche ('10x', '5x', '1x', '0.1x') oder die Verzögerung in Millisekunden (100, 200, 1000 ...); nur die neun bekannten Stufen sind zulässig, ein Wert daneben wird abgelehnt statt still danebenzuliegen. Klein = schnell: 100 ms sind 10 Balken je Sekunde, 1000 ms einer. Setzt eine laufende Wiedergabe voraus (tv_replay_start). Das Tool setzt einen Zielzustand, es schaltet nicht um -- zweimal 'running: true' lässt die Wiedergabe laufen, statt sie beim zweiten Mal anzuhalten.

**Veraendert:** startet oder stoppt den selbständigen Lauf der Wiedergabe im gemeinsamen Chart-Zustand; während er läuft, rückt der Wiedergabe-Zeitpunkt fortlaufend weiter und die lesenden Datentools liefern bei jedem Aufruf einen anderen Ausschnitt

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `running` | bool | nein | `None` | true startet, false hält an; ohne Angabe unverändert |
| `speed` | str | nein | `None` | Stufe wie '5x'/'1x' oder Verzögerung in ms (100/143/200/300/1000/2000/3000/5000/10000) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt running, running_before, delay_ms, delay_ms_before, speed, toggled, delay_changed, current_date, status_code und status_text

### `tv_replay_start`

CLI: `tv_replay_start`

Startet die Balkenwiedergabe an einem Zeitpunkt. 'date' nimmt ISO-8601 (z. B. '2025-01-06' oder '2025-01-06T14:30:00Z'); ohne Zeitzone gilt UTC. Ohne 'date' beginnt die Wiedergabe am frühesten verfügbaren Zeitpunkt. Der Wiedergabe-Modus wird dabei selbst eingeschaltet -- kein Klick auf den Wiedergabe-Knopf, kein Setzen der blauen Startlinie nötig. TradingView rastet auf den Balken ein, der VOR dem Zeitpunkt endet (gemessen: 06.01.2025 00:00 UTC angefragt, 05.01. 23:59:59 gesetzt); 'requested_date' und 'current_date' stehen beide im Ergebnis. Der Startpunkt wird in die Bildmitte gerückt, damit rechts Platz für die kommenden Kerzen bleibt -- der Zoom bleibt dabei unverändert. ACHTUNG, weitreichende Folge: solange die Wiedergabe läuft, endet die Bar-Reihe am Wiedergabe-Zeitpunkt -- tv_data_get_ohlcv, tv_data_get_indicator_values, tv_data_get_symbol_quote_by_chart_switch und die Strategie-Tester-Tools liefern dann Vergangenheitswerte, ohne dass am Aufruf etwas anders aussieht. Beendet wird mit tv_replay_stop. Wirkt auf das aktive Chart-Feld.

**Veraendert:** versetzt den gemeinsamen Chart-Zustand in den Wiedergabe-Modus: die Bar-Reihe endet danach am Wiedergabe-Zeitpunkt statt in der Gegenwart und alle lesenden Datentools liefern Vergangenheitswerte; verschiebt zusätzlich die Ansicht, damit der Startpunkt mittig steht (der Zoom bleibt); steht der Dialog einer gespeicherten Wiedergabe-Sitzung im Weg, wird 'Neu starten' gewählt (der gespeicherte Fortschritt geht damit verloren) -- sonst würde der angeforderte Zeitpunkt still überschrieben

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `date` | str | nein | `None` | Startzeitpunkt als ISO-8601 (UTC, wenn ohne Zeitzone); ohne Angabe der frühest verfügbare Zeitpunkt |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt mode_active, at_past_point, status_code, status_text, requested_date, current_date, selected_date, earliest_date, bar_count, last_bar_time, bars_ready, view_centered, right_offset, visible_bars, autoplay, was_active_before und saved_session_discarded

### `tv_replay_step_bars`

CLI: `tv_replay_step_bars`

Geht in der laufenden Balkenwiedergabe eine Anzahl Balken weiter (Vorgabe 1). Jeder Schritt wartet auf den neuen Balken, nicht nur auf die Bestätigung des Befehls: der Wiedergabe-Zeitpunkt rückt sofort, die Bar-Reihe folgt rund 400 ms später (gemessen) -- wer sofort danach liest, bekäme sonst den Vorgängerbalken. Ist das Ende der Aufzeichnung erreicht, bricht der Lauf ab und meldet die tatsächlich gegangenen Schritte (ok:false bei Teilerfolg). Setzt eine laufende Wiedergabe voraus (tv_replay_start), sonst reason 'replay_not_started'.

**Veraendert:** schiebt den Wiedergabe-Zeitpunkt des gemeinsamen Chart-Zustands nach vorn; die Bar-Reihe und alle daraus lesenden Datentools zeigen danach einen anderen Ausschnitt

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `count` | int | nein | `None` | Anzahl Balken (Vorgabe 1, höchstens 500) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt requested, steps_done, finished, start_date, current_date, start_bar_time, last_bar_time, bar_count, autoplay, status_code und status_text

### `tv_replay_stop`

CLI: `tv_replay_stop`

Beendet die Balkenwiedergabe -- schaltet also den Wiedergabe-Modus aus, schließt die Leiste und stellt den Chart auf die Gegenwart zurück. Damit endet auch der Nebeneffekt auf alle Datentools. Maßgeblich ist der MODUS, nicht der Wiedergabe-Punkt: nach einem Sprung ans Ende steht die Wiedergabe zwar in der Gegenwart, läuft aber weiter -- auch dann beendet dieses Tool sie. Ist der Modus bereits aus, meldet es ok mit status 'not_active' und rührt nichts an. Der Endzustand wird gemessen (Wiedergabe inaktiv, Leiste geschlossen), nicht behauptet. Abzugrenzen von einem Sprung ans Ende der Aufzeichnung: dieses Tool verlässt den Wiedergabe-Modus.

**Veraendert:** beendet den Wiedergabe-Modus des gemeinsamen Chart-Zustands; die Bar-Reihe reicht danach wieder bis in die Gegenwart

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt mode_active, at_past_point, was_active_before, status_code, status_text, bars_restored, last_bar_time, bar_count und date_before


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
