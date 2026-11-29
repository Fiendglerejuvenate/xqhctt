# Tool-Referenz: chart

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


Enthalten: **8 Tools** (`tv_chart_*`).

## Inhalt

- `tv_chart_get_state`
- `tv_chart_get_visible_range`
- `tv_chart_scroll_to_date`
- `tv_chart_set_candle_type`
- `tv_chart_set_symbol`
- `tv_chart_set_timeframe`
- `tv_chart_set_visible_range`
- `tv_chart_symbol_info`

### `tv_chart_get_state`

CLI: `tv_chart_get_state`

Liest den Chart-Zustand: Symbol, Timeframe, Chart-Typ und alle Indikatoren mit Entity-ID und visible-Flag. Lese-Fundament der Chart-Tool-Gruppe -- vor jeder Analyse zuerst aufrufen. 'layout' nennt das gerade geladene Layout (id/name/url, feldgleich mit dem Standard-Set von tv_layout_list) und beantwortet damit VOR jedem Schreibzugriff, ob der Chart auf dem Layout steht, das der Nutzer meint; null heißt: an kein gespeichertes Layout gebunden. Entity-IDs gelten nur für die laufende Sitzung, nicht als dauerhafter Bezeichner. Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann gelesen. Ohne chart_index wird das aktive Feld gelesen. 'replay_active' sagt, ob die Balkenwiedergabe auf einem Zeitpunkt in der Vergangenheit steht: in diesem Zustand endet die Bar-Reihe dort und ALLE lesenden Datentools liefern Vergangenheitswerte, ohne dass am Aufruf etwas anders aussieht -- an der Balkenzahl allein ist das nicht zu erkennen (gemessen), deshalb steht es im Standard-Set. 'has_changes' sagt, ob der Chart seit dem letzten Speichern ungesicherte Änderungen trägt (der 'Speichern'-Hinweis neben dem Layoutnamen, TradingViews hasChanges()); null, wenn sich der Wert nicht lesen lässt -- das kippt das übrige Ergebnis nicht. Der Wert gilt für den CHART, nicht für den Pine-Editor -- dafür gibt es einen eigenen, davon unabhängigen Zustand (siehe tv_system_get_object_inventory). Liefert ohne weitere Angabe symbol, resolution, chart_type, indicators, layout, replay_active und has_changes; replay_mode_active (Wiedergabe-Modus eingeschaltet, unabhängig davon ob auf Vergangenheit gestellt) und replay_date kommen nur auf Anforderung (fields, z. B. ['+replay_date']), ebenso die Diagnosefelder bar_count und symbol_resolved (['+diagnose']). Browser, Profil und Port kommen aus der Konfiguration; die optionalen Argumente haben Vorrang.

**Veraendert:** ohne chart_index keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her); mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt symbol, resolution, chart_type, indicators (id/name/visible), layout (id/name/url oder null), replay_active, has_changes (oder null), replay_mode_active, replay_date, bar_count, symbol_resolved (mit chart_index zusätzlich chart_index). Standard-Set: symbol, resolution, chart_type, indicators, layout, replay_active, has_changes. Nur auf Anforderung: replay_mode_active, replay_date, chart_index. Diagnosefelder: bar_count, symbol_resolved

### `tv_chart_get_visible_range`

CLI: `tv_chart_get_visible_range`

Liest den aktuell sichtbaren Zeitraum (Unix-Timestamps in Sekunden) und den sichtbaren Bar-Bereich. Reiner Lesezugriff. Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird dafür zuerst fokussiert. Ohne chart_index wird das aktive Feld gelesen.

**Veraendert:** ohne chart_index keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her); mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt visible_range ({from, to}) und bars_range (mit chart_index zusätzlich chart_index)

### `tv_chart_scroll_to_date`

CLI: `tv_chart_scroll_to_date`

Springt zu einem Datum (ISO-Format, z. B. '2025-01-15', oder Unix-Timestamp) und setzt ein festes Fenster von 25 Bars JE SEITE, also 50 insgesamt, abhängig von der aktuellen Auflösung. Die vorherige Zoomstufe bleibt dabei NICHT erhalten, sie wird durch dieses feste Fenster ersetzt -- für einen frei wählbaren Zeitraum ist tv_chart_set_visible_range zuständig. Liegt das Datum vor den geladenen Bars, wird Historie nachgeladen (bis 25 Runden mit 1800 ms Pause); reicht das nicht, wird begründet gemeldet, wie weit es kam. Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann gesprungen. Ohne chart_index trifft es das aktive Feld.

**Veraendert:** wechselt den sichtbaren Bereich des gemeinsamen Chart-Zustands und kann Historie nachladen; mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `date` | str | ja | — | ISO-Datum ('2025-01-15') oder Unix-Timestamp |
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt centered_on, resolution, window ({from, to}), actual und history (Nachlade-Bericht) (mit chart_index zusätzlich chart_index)

### `tv_chart_set_candle_type`

CLI: `tv_chart_set_candle_type`

Wechselt die Chart-Darstellung: Bars(0), Candles(1), Line(2), Area(3), Renko(4), Kagi(5), PointAndFigure(6), LineBreak(7), HeikinAshi(8), HollowCandles(9) -- Name oder Zahl. Wartet auf Chart-Bereitschaft und liest den neuen Zustand über chart_get_state zurück. Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann die Darstellung gesetzt. Ohne chart_index trifft es das aktive Feld.

**Veraendert:** wechselt den Darstellungstyp des gemeinsamen Chart-Zustands; mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `chart_type` | str | ja | — | Name (z. B. 'Candles') oder Zahl 0..9 |
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt chart_type, type_num, before, wait (mit chart_index zusätzlich chart_index)

### `tv_chart_set_symbol`

CLI: `tv_chart_set_symbol`

Wechselt das Ticker-Symbol auf dem Chart (z. B. 'AAPL', 'BINANCE:BTCUSDT', 'ES1!'). Wartet auf Chart-Bereitschaft und liest den neuen Zustand über chart_get_state zurück. Ein nicht auflösbares Symbol wird erkannt (symbolExt()==null und keine Bars) und der Chart auf das vorherige Symbol zurückgestellt -- kein Chart in undefiniertem Zustand. Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann das Symbol gesetzt. Ohne chart_index trifft es das aktive Feld. Browser, Profil und Port kommen aus der Konfiguration; die optionalen Argumente haben Vorrang.

**Veraendert:** wechselt das Symbol des gemeinsamen Chart-Zustands; bei nicht auflösbarem Symbol wird auf das vorherige Symbol zurückgestellt; mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `symbol` | str | ja | — | Ticker-Symbol, z. B. 'AAPL' oder 'BINANCE:BTCUSDT' |
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt symbol, requested, before, bar_count, wait (mit chart_index zusätzlich chart_index)

### `tv_chart_set_timeframe`

CLI: `tv_chart_set_timeframe`

Wechselt die Chart-Auflösung/Timeframe (z. B. '1', '5', '15', '60', 'D', 'W'). Wartet auf Chart-Bereitschaft und liest den neuen Zustand über chart_get_state zurück. Eine unbekannte Auflösung wird von TradingView klaglos ignoriert (gemessen) -- das Tool erkennt das an der unveränderten Auflösung und meldet ok:false statt Erfolg zu behaupten. Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann die Auflösung gesetzt. Ohne chart_index trifft es das aktive Feld.

**Veraendert:** wechselt die Auflösung des gemeinsamen Chart-Zustands; mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `timeframe` | str | ja | — | Auflösung, z. B. '1', '5', '60', 'D', 'W' |
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt resolution, requested, before, wait (mit chart_index zusätzlich chart_index)

### `tv_chart_set_visible_range`

CLI: `tv_chart_set_visible_range`

Zoomt auf einen exakten Zeitraum (Unix-Timestamps in Sekunden). Lädt bei Bedarf aktiv Historie nach (das Chart hält initial nur ~300 Bars), bis 25 Runden mit 1800 ms Pause -- reicht der angeforderte Zeitraum darüber hinaus, wird begründet gemeldet, wie weit es kam, statt unbegrenzt weiterzuladen. Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird zuerst fokussiert, dann geladen und gezoomt. Ohne chart_index trifft es das aktive Feld.

**Veraendert:** wechselt den sichtbaren Bereich des gemeinsamen Chart-Zustands und kann Historie nachladen; mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `from_ts` | float | ja | — | Start des Zeitraums (Unix-Timestamp, Sekunden) |
| `to_ts` | float | ja | — | Ende des Zeitraums (Unix-Timestamp, Sekunden) |
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt requested, actual (visible_range) und history (Nachlade-Bericht) (mit chart_index zusätzlich chart_index)

### `tv_chart_symbol_info`

CLI: `tv_chart_symbol_info`

Liest Metadaten zum Symbol des Charts: Börse, Typ, Beschreibung, voller Name. Meldet ok:false mit Grund 'symbol_not_resolved', wenn das aktuelle Symbol nicht auflösbar ist (z. B. nach einem gescheiterten chart_set_symbol, den der Nutzer trotzdem sehen will). Bei mehreren Chart-Feldern sagt chart_index, welches gemeint ist (0-basiert wie bei multichart_list_charts/multichart_set_active_chart): das Feld wird dafür zuerst fokussiert. Ohne chart_index wird das aktive Feld gelesen.

**Veraendert:** ohne chart_index keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her); mit chart_index wird zusätzlich das gemeinte Chart-Feld fokussiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `chart_index` | int | nein | `None` | 0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt symbol, full_name, exchange, description, type, pro_name, typespecs, resolution, chart_type (mit chart_index zusätzlich chart_index)
