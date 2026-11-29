# Tool-Referenz: ui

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


Enthalten: **6 Tools** (`tv_ui_*`).

## Inhalt

- `tv_ui_capture_screenshot`
- `tv_ui_click_at_position`
- `tv_ui_click_element`
- `tv_ui_close_panel`
- `tv_ui_get_panel_state`
- `tv_ui_open_panel`

### `tv_ui_capture_screenshot`

CLI: `tv_ui_capture_screenshot`

Macht ein Bild der laufenden Chartseite -- ganze sichtbare Seite (Vorgabe) oder ein einzelnes Element über selector (CSS, bevorzugt data-name). GRENZE, wann dieses Tool die erste Handlung ist: bei 'geht das überhaupt' oder 'wo ist das' -- statt aus mehreren API-Antworten auf die Oberfläche zu schließen, hinsehen. RUECKGABEWEG IST AUSSCHLIESSLICH DIE DATEI, kein Base64 im data-Feld. Ablageort: out_file (absoluter Pfad) schlägt alles; sonst das Verzeichnis aus der Umgebungsvariable TV_SCREENSHOT_DIR (dort erzeugt das Tool selbst einen Dateinamen mit Zeitstempel). Fehlt beides, ok:false mit status nicht_eingerichtet -- kein OS-Temp, kein projektrelativer Ersatzwert. Ein selector ohne Treffer liefert ok:false mit status selector_not_found, es wird KEINE Datei geschrieben. Berührt den Chart-Zustand nicht (kein Symbol-, Auflösungs- oder Study-Wechsel, kein Chart-Lock).

**Veraendert:** keine -- reiner Lesezugriff auf die dargestellte Seite, Chart-Zustand bleibt unverändert. Einzige Wirkung außerhalb der Antwort: die geschriebene Bilddatei

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `out_file` | str | nein | `None` | Absoluter Pfad der Zieldatei (Windows-nativ, z. B. D:\...\bild.png) -- schlägt TV_SCREENSHOT_DIR |
| `selector` | str | nein | `None` | CSS-Selektor für einen Ausschnitt, bevorzugt [data-name="..."]; ohne Angabe die ganze Seite |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt out_file (geschriebener Pfad), width, height (aus dem PNG-Header), byte_size und selector (null bei ganzer Seite). Scheitert der Selektor: ok:false mit selector_not_found, keine Datei. Fehlt der Ablageort: ok:false mit nicht_eingerichtet. Liefert die CDP-Antwort kein data-Feld: ok:false mit leere_antwort, ebenfalls keine Datei

### `tv_ui_click_at_position`

CLI: `tv_ui_click_at_position`

Klickt mit einem echten CDP-Mausklick auf eine genaue Position im Sichtbereich der Seite (x/y in CSS-Pixeln, Ursprung links oben). Der einzige Weg auf die Chartfläche selbst -- die ist ein Canvas und hat keine anklickbaren Elemente. Vor dem Klick wird gemessen, ob der Punkt überhaupt im Fenster liegt (sonst reason 'position_out_of_viewport') und welcher Knoten dort liegt; beides steht im Ergebnis. GRENZE: das Tool misst NICHT, ob die Anwendung reagiert hat -- die Wirkung mit einem lesenden Tool nachprüfen. Ist das Ziel ein Bedienelement, ist tv_ui_click_element der stabilere Weg: der adressiert über data-name und bricht nicht, wenn sich das Layout verschiebt.

**Veraendert:** klickt in die laufende Oberfläche -- die Folge hängt daran, was an der Position liegt, und ist vom Tool nicht eingegrenzt (sie kann bis zu Symbol-, Timeframe- oder Kontoaenderungen reichen); nimmt deshalb das Chart-Lock. Die Wirkung des Klicks wird nicht gemessen, nur das Absetzen an der gemessenen Stelle

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `x` | float | ja | — | X-Koordinate in CSS-Pixeln, vom linken Rand |
| `y` | float | ja | — | Y-Koordinate in CSS-Pixeln, vom oberen Rand |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt x, y, target (tag/data_name/id), viewport

### `tv_ui_click_element`

CLI: `tv_ui_click_element`

Klickt ein Bedienelement der Oberfläche an, adressiert über einen CSS-Selektor -- bevorzugt über `data-name` (z. B. '[data-name="base"]'), weil TradingViews data-name-System sprachunabhängig ist und textbasierte Selektoren auf deutscher Oberfläche brechen. method='mouse' (Vorgabe) setzt einen echten CDP-Mausklick auf die Elementmitte und misst vorher, dass dort auch wirklich dieses Element liegt: ist es verdeckt (reason 'element_covered') oder ausgescrollt ('element_out_of_viewport'), sagt das Tool ab, statt einen Klick ins Blaue zu melden. method='dom' löst stattdessen ein synthetisches element.click() aus -- erreicht auch verdeckte Elemente, wird aber von manchen TradingView-Knöpfen nachweislich ignoriert. GRENZE: das Tool misst NICHT, ob die Anwendung reagiert hat -- die Wirkung mit einem lesenden Tool nachprüfen. Für die Chartfläche (Canvas) gibt es keine Elemente: dafür tv_ui_click_at_position. Liefert ohne weitere Angabe selector, method, target und bei method='mouse' zusätzlich x, y; rect und viewport (die Messung vor dem Klick) kommen nur auf Anforderung (fields, z. B. ['+diagnose'] oder ['alles']). Eine Fehlerantwort kommt immer vollständig, einschließlich covered_by/detail.

**Veraendert:** klickt in die laufende Oberfläche -- die Folge hängt am getroffenen Element und ist vom Tool nicht eingegrenzt (sie kann bis zu Symbol-, Timeframe- oder Kontoaenderungen reichen); nimmt deshalb das Chart-Lock. Die Wirkung des Klicks wird nicht gemessen, nur das Absetzen an der gemessenen Stelle

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `selector` | str | ja | — | CSS-Selektor des Elements, bevorzugt [data-name="..."] |
| `method` | str | nein | `'mouse'` | mouse = echter Mausklick (Vorgabe), dom = synthetisches element.click() |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt selector, method, target (tag/data_name/id) und bei method='mouse' zusätzlich x, y, rect, viewport -- im Fehlerfall covered_by bzw. detail. Standard-Set: selector, method, target, bei method='mouse' zusätzlich x, y. Diagnose: rect, viewport, covered_by, detail

### `tv_ui_close_panel`

CLI: `tv_ui_close_panel`

Schließt eines von fünf Panels: 'pine-editor' (bestehende Editor-Mechanik), 'watchlist'/'alerts' (rechte Widgetbar-Leiste), 'strategy-tester' (Footer-Panel über die offizielle bottomWidgetBar-API), 'trading' (misst den tatsächlichen Panel-Zustand -- ist er bereits zu, No-op; hat der Nutzer selbst eine Broker-/Paper-Trading-Verbindung hergestellt und das Panel steht offen, sagt das Tool ehrlich ab mit reason:'trading_panel_close_not_built', es gibt keinen gebauten Klickpfad zum Schließen). Ist das Panel bereits zu, ist der Aufruf ein No-op (applied:false). Zum Öffnen: tv_ui_open_panel.

**Veraendert:** schließt ein UI-Panel -- kein Chart-Zustand betroffen (das Chart-Lock gilt nur Symbol/Timeframe/Study-Sichtbarkeit); tatsächlich eingetretene Änderung steht in side_effects des Ergebnisses

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `panel` | str | ja | — | einer von pine-editor, strategy-tester, watchlist, alerts, trading |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt panel, before_open, after_open, applied

### `tv_ui_get_panel_state`

CLI: `tv_ui_get_panel_state`

Meldet für alle fünf Panels, ob sie offen sind: 'pine-editor', 'watchlist', 'alerts', 'strategy-tester', 'trading'. Das lesende Gegenstück zu tv_ui_open_panel/tv_ui_close_panel -- ohne es müsste man ein schreibendes Tool aufrufen, nur um den Zustand zu erfahren. Rein lesend, verändert nichts. Zusätzlich: active_page sagt, welche Seite die rechte Leiste zeigt ('watchlist', 'alerts', 'other' -- z. B. Details oder Nachrichten -- oder null bei geschlossener Leiste), und beim Strategie-Tester sagt available, ob überhaupt ein Strategie-Report auf dem Chart liegt (ohne einen gibt es nichts zu öffnen). GRENZE: fällt ein Messweg aus, steht das betroffene Panel unter unmeasured und das Ergebnis ist ok:false -- eine Teilmessung wird nicht als Erfolg gemeldet.

**Veraendert:** keine -- rein lesend, kein Panel und kein Chart-Zustand wird berührt

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt panels (je Panel open, beim Strategie-Tester zusätzlich available), active_page und unmeasured (Panel -> Grund, leer im Normalfall)

### `tv_ui_open_panel`

CLI: `tv_ui_open_panel`

Öffnet eines von fünf Panels: 'pine-editor' (bestehende Editor-Mechanik), 'watchlist'/'alerts' (rechte Widgetbar-Leiste), 'strategy-tester' (Footer-Panel über die offizielle bottomWidgetBar-API -- der im Vorgänger defekte Zweig), 'trading' (Handelspanel -- der Trade-Knopf im Header ist real und klickbar, führt aber nur zu einer Broker-Auswahl mit nachgelagerter 'Verbinden'-Bestätigung; diese Kontoaenderung trifft das Tool nicht ungefragt, meldet ehrlich ok:false mit reason:'broker_connection_required'). Ist das Panel bereits offen, ist der Aufruf ein No-op (applied:false). Zum Schließen: tv_ui_close_panel.

**Veraendert:** öffnet ein UI-Panel -- kein Chart-Zustand betroffen (das Chart-Lock gilt nur Symbol/Timeframe/Study-Sichtbarkeit); tatsächlich eingetretene Änderung steht in side_effects des Ergebnisses

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `panel` | str | ja | — | einer von pine-editor, strategy-tester, watchlist, alerts, trading |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt panel, before_open, after_open, applied


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
