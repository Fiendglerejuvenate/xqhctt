# Tool-Referenz: data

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


Enthalten: **11 Tools** (`tv_data_*`).

## Inhalt

- `tv_data_get_indicator_values`
- `tv_data_get_market_depth`
- `tv_data_get_ohlcv`
- `tv_data_get_pine_boxes`
- `tv_data_get_pine_labels`
- `tv_data_get_pine_lines`
- `tv_data_get_pine_tables`
- `tv_data_get_strategy_equity_curve`
- `tv_data_get_strategy_results`
- `tv_data_get_strategy_trades`
- `tv_data_get_symbol_quote_by_chart_switch`

### `tv_data_get_indicator_values`

CLI: `tv_data_get_indicator_values`

Liest aktuelle Zahlenwerte aller sichtbaren Indikatoren aus den Roh-Objekten (echte Floats, locale-frei) -- letzter geladener Bar, nicht das Fadenkreuz. Ausgeblendete Studies liefern 'visible: false' und 'values: null' statt einer leeren Erfolgsliste. Optional auf einen Indikator per 'indicator_id' einschränken (Indikator-ID aus chart_get_state). Liefert ohne weitere Angabe je Indikator indicator_id, description, visible, bar_time, plot_titles, values sowie count; plot_ids kommt nur auf Anforderung (fields, z. B. ['+plot_ids'] oder ['alles']) -- technische Kennungen, die neben plot_titles doppelt stehen.

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Optionale Indikator-ID -- ohne Angabe alle sichtbaren Studies |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicators (indicator_id/visible/description/bar_time/plot_ids/plot_titles/values) und count. Standard-Set je Indikator: indicator_id, description, visible, bar_time, plot_titles, values -- dazu count. Nur auf Anforderung: plot_ids. Diagnosefelder hat dieses Tool keine. bar_time ist der Zeitstempel des Bars in UNIX-SEKUNDEN; plot_ids sind technische Kennungen (plot_0, plot_1, ...), plot_titles nennt dazu den Klartextnamen aus TradingViews Studien-Metadaten ('RSI', 'RSI-based MA', ...) -- gleiche Reihenfolge und Länge wie plot_ids und values, also über den Index zuzuordnen. null steht dort, wo der Plot keinen eigenen Namen führt (Färbe-Plots vom Typ colorer)

### `tv_data_get_market_depth`

CLI: `tv_data_get_market_depth`

Liefert den Anzeigetext der Markttiefe (Order Book, Bid/Ask) des aktuellen Chart-Symbols -- lokalisiert und nicht als Zahl, wer damit rechnet, rechnet falsch (Locale-Falle). Per DOM-Scraping gelesen -- das einzige Datentool ohne interne Objekt-API, Preis/Größe stehen deshalb in '*_display'-Feldern. Meldet ok:false mit 'no_depth_data', wenn für das aktuelle Symbol/Konto keine Markttiefe verfügbar ist (kein verbundener Broker mit Level-2-Daten) -- das ist kein Fehler, sondern der Normalfall bei vielen Symbolen. Liefert ohne weitere Angabe bids und asks; open_attempted (Diagnose: ob das Tool versucht hat, das DOM-Panel zu öffnen) kommt nur auf Anforderung (fields, z. B. ['+open_attempted'] oder ['+diagnose']).

**Veraendert:** versucht, das DOM-Panel über die Panel-Leiste zu öffnen -- ob das tatsächlich ein Panel geoeffnet hat, steht in data.open_attempted (reiner Versuch) plus dem Ergebnis selbst (Zeilen vorhanden = offen)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt bids, asks (je price_display/size_display), open_attempted. Standard-Set: bids, asks. Diagnosefeld (nur auf Anforderung): open_attempted

### `tv_data_get_ohlcv`

CLI: `tv_data_get_ohlcv`

Liest die letzten Preis-Bars (OHLCV) der Hauptserie -- Obergrenze 500 Bars je Aufruf. 'summary: true' liefert eine kompakte Statistik (High/Low/Change/Avg-Volume) statt der vollen Bar-Liste. Meldet, wenn weniger Bars vorliegen als angefragt (z. B. Symbol erst kürzlich gelistet).

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `count` | int | nein | `100` | Anzahl Bars, max. 500 |
| `summary` | bool | nein | `False` | Kompakte Statistik statt Bar-Liste |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt symbol, resolution, requested, count, total_available, capped und je nach 'summary' entweder bars oder summary

### `tv_data_get_pine_boxes`

CLI: `tv_data_get_pine_boxes`

Liest Preiszonen aus box.new() über die Objekt-API -- {high, low}-Paare, dedupliziert und absteigend nach 'high' sortiert. Echte Floats, locale-frei. Standard-Set (alle Felder): indicator_id, description, visible, total_boxes, zones, dazu count -- 'fields' erlaubt trotzdem die enge Auswahl einzelner Felder.

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Optionale Indikator-ID (aus chart_get_state) -- ohne Angabe alle Studies mit Graphics |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicators (indicator_id/description/visible/total_boxes/zones) und count -- alles Standard-Set, keine Diagnosefelder

### `tv_data_get_pine_labels`

CLI: `tv_data_get_pine_labels`

Liest Text-Labels aus label.new() über die Objekt-API -- Text+Preis-Paare, echte Floats, locale-frei. 'max_labels' kappt auf die zuletzt gezeichneten (Vorgabe 50 je Study). Liefert ohne weitere Angabe je Indikator indicator_id, description, visible, total_labels, labels sowie count; 'showing' kommt nur auf Anforderung (fields, z. B. ['+showing']) -- bei gleicher Länge wie labels ist es dort bereits abzulesen.

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Optionale Indikator-ID (aus chart_get_state) -- ohne Angabe alle Studies mit Graphics |
| `max_labels` | int | nein | `50` | Maximale Labelzahl je Study (Vorgabe 50) |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicators (indicator_id/description/visible/total_labels/showing/labels) und count. Standard-Set je Indikator: indicator_id, description, visible, total_labels, labels -- dazu count. Nur auf Anforderung: showing. Diagnosefelder hat dieses Tool keine

### `tv_data_get_pine_lines`

CLI: `tv_data_get_pine_lines`

Liest horizontale Preis-Levels aus line.new() über die Objekt-API  -- dedupliziert und absteigend sortiert. Echte Floats, locale-frei. Ausgeblendete Studies liefern leere Listen (kein Fehler). Standard-Set (alle Felder): indicator_id, description, visible, total_lines, horizontal_levels, dazu count -- 'fields' erlaubt trotzdem die enge Auswahl einzelner Felder.

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Optionale Indikator-ID (aus chart_get_state) -- ohne Angabe alle Studies mit Graphics |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicators (indicator_id/description/visible/total_lines/horizontal_levels) und count -- alles Standard-Set, keine Diagnosefelder

### `tv_data_get_pine_tables`

CLI: `tv_data_get_pine_tables`

Liest Tabellendaten aus table.new()/table.cell() über die Objekt-API  -- Zeilen als 'a | b', locale-frei. Mehrere Tabellen einer Study stehen einzeln in der Liste. Standard-Set (alle Felder): indicator_id, description, visible, tables, dazu count -- 'fields' erlaubt trotzdem die enge Auswahl einzelner Felder.

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Optionale Indikator-ID (aus chart_get_state) -- ohne Angabe alle Studies mit Graphics |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicators (indicator_id/description/visible/tables) und count -- alles Standard-Set, keine Diagnosefelder

### `tv_data_get_strategy_equity_curve`

CLI: `tv_data_get_strategy_equity_curve`

Rekonstruiert eine trade-diskrete Equity-Kurve aus reportData().trades[].cp (kumuliertes Profit/Prozent je Trade, Zeitstempel aus x.tm bzw. e.tm bei noch offenen Trades) -- eine eigene, bar-diskrete Equity-Zeitreihe existiert NICHT in der TradingView-API (gemessen). 'note' im Ergebnis sagt das ausdrücklich, keine vorgetäuschte Präzision. Wartet aktiv auf einen fertigen Report (Deckel 6 s), blendet eine ausgeblendete Strategie automatisch ein und öffnet das Panel -- beides als Nebenwirkung im Ergebnis (Gegenmassnahme zum Vorgänger, der das Einblenden hier verschwieg). Liefert ohne weitere Angabe indicator_id, equity_curve und point_count; note und die Diagnosefelder unhidden_strategies/panel_opened kommen nur auf Anforderung (fields, z. B. ['+note']).

**Veraendert:** blendet die Ziel-Strategie ein, falls sie ausgeblendet war (chart-zustandsändernd); öffnet best-effort das Strategie-Tester-Panel (kein Chart-Zustand) -- tatsächlich Eingetretenes steht in side_effects/data des Ergebnisses

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Indikator-ID der Strategie (aus chart_get_state) -- ohne Angabe Auto-Auswahl bei genau einer isTVScriptStrategy-Quelle |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicator_id, equity_curve, point_count, note, unhidden_strategies, panel_opened. Standard-Set: indicator_id, equity_curve, point_count. Nur auf Anforderung: note. Diagnosefelder: unhidden_strategies, panel_opened

### `tv_data_get_strategy_results`

CLI: `tv_data_get_strategy_results`

Liest die Kennzahlen des Strategy Tester (netProfit, sharpeRatio, maxStrategyDrawDown, performance je all/long/short, ...) über reportData() -- echte Zahlen, kein DOM-Scraping. Die Feldmenge ist strategieabhängig (gemessen: einmal mit, einmal ohne 'marginUsage') -- fehlende Felder sind kein Fehler, es wird durchgereicht, was da ist. Wartet aktiv auf einen fertigen Report (Deckel 6 s) statt halb gefüllte Kennzahlen zu liefern. Blendet eine ausgeblendete Strategie automatisch ein und öffnet das Strategie-Tester-Panel -- beides steht als Nebenwirkung im Ergebnis. Liefert ohne weitere Angabe indicator_id, description, currency und performance; buy_hold(_percent), filled_orders, margin_usage und first_trade_index kommen nur auf Anforderung (fields, z. B. ['+filled_orders']) -- gemessen 46.213 Zeichen je Aufruf, davon 79 % Orders und Margin-Verlauf.

**Veraendert:** blendet die Ziel-Strategie ein, falls sie ausgeblendet war (chart-zustandsändernd); öffnet best-effort das Strategie-Tester-Panel (kein Chart-Zustand) -- tatsächlich Eingetretenes steht in side_effects/data des Ergebnisses

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Indikator-ID der Strategie (aus chart_get_state) -- ohne Angabe Auto-Auswahl bei genau einer isTVScriptStrategy-Quelle |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicator_id, description, currency, buy_hold(_percent), filled_orders, margin_usage, first_trade_index, performance, unhidden_strategies, panel_opened. Standard-Set: indicator_id, description, currency, performance. Nur auf Anforderung: buy_hold, buy_hold_percent, filled_orders, margin_usage, first_trade_index. Diagnosefelder: unhidden_strategies, panel_opened

### `tv_data_get_strategy_trades`

CLI: `tv_data_get_strategy_trades`

Liest die Trade-Liste des Strategy Tester über reportData().trades -- echte Objekte (e/x mit Preis/Zeit/Bar-Index, q, tp/cp/rn/dd je {v,p}, v, cm). Deckelt bei 20 Trades -- 'truncated'/'total_trades' im Ergebnis zeigen, ob nur ein Ausschnitt geliefert wird. Wartet aktiv auf einen fertigen Report (Deckel 6 s), blendet eine ausgeblendete Strategie automatisch ein und öffnet das Panel -- beides als Nebenwirkung im Ergebnis. Liefert ohne weitere Angabe indicator_id, total_trades, truncated und trades; unhidden_strategies/panel_opened kommen nur auf Anforderung (fields, z. B. ['+diagnose']).

**Veraendert:** blendet die Ziel-Strategie ein, falls sie ausgeblendet war (chart-zustandsändernd); öffnet best-effort das Strategie-Tester-Panel (kein Chart-Zustand) -- tatsächlich Eingetretenes steht in side_effects/data des Ergebnisses

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `indicator_id` | str | nein | `None` | Indikator-ID der Strategie (aus chart_get_state) -- ohne Angabe Auto-Auswahl bei genau einer isTVScriptStrategy-Quelle |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt indicator_id, total_trades, truncated, trades, unhidden_strategies, panel_opened. Standard-Set: indicator_id, total_trades, truncated, trades. Diagnosefelder (nur auf Anforderung): unhidden_strategies, panel_opened

### `tv_data_get_symbol_quote_by_chart_switch`

CLI: `tv_data_get_symbol_quote_by_chart_switch`

Liest einen Echtzeit-Preis-Snapshot (letzter Preis, OHLC, Volumen -- echte Zahlen, locale-frei) eines frei wählbaren Symbols: bei einem vom aktuellen Chart-Symbol abweichenden 'symbol' wechselt das Tool das Chart-Symbol REAL, liest die Quote und stellt das ursprüngliche Symbol danach IMMER zurück -- auch wenn der Aufruf mitten im Lauf scheitert. Ohne 'symbol' wird das aktuelle Chart-Symbol gelesen, kein Symbolwechsel. Nimmt das Chart-Lock, weil es den gemeinsamen Chart-Zustand kurzzeitig ändert.

**Veraendert:** keine bei gleichem/fehlendem 'symbol' (reiner Lesezugriff); bei abweichendem 'symbol' wechselt und stellt es das Chart-Symbol zurück -- der tatsächliche Ablauf steht in side_effects des Ergebnisses

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `symbol` | str | nein | `None` | Optionales Fremdsymbol -- wird gelesen und zurückgestellt |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt symbol_used, requested_symbol, original_symbol, restored, time, open, high, low, close, volume


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
