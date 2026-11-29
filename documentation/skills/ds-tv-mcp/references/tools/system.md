# Tool-Referenz: system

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


Enthalten: **4 Tools** (`tv_system_*`).

### `tv_system_ensure_chart_session_ready`

CLI: `tv_system_ensure_chart_session_ready`

Stellt den benutzbaren Zustand her: prüft Port/CDP (wie tv_system_get_health), startet den Browser bei Bedarf (wie tv_system_launch_browser), stellt eine TradingView-Chartseite her (vorhandenen Tab nutzen, sonst per CDP dorthin navigieren) und wartet auf window.TradingViewApi. Eine bereits offene Chartseite wird nie ersetzt, auch nicht bei abweichendem Layout -- weicht sie von der konfigurierten Chart-URL ab, meldet eine warnings-Eintrag das ausdrücklich, statt still 'ok' auf der falschen Seite zu melden. Ein abgemeldetes Profil wird als eigener Fall 'login_required' gemeldet -- das Login selbst kann kein Tool übernehmen. Browser, Profil, Port und Chart-URL kommen aus der Konfiguration; die optionalen Argumente haben Vorrang vor allem anderen.

**Veraendert:** startet ggf. den Browser (kein Kill vorhandener Instanzen, kein --headless) und navigiert ggf. einen bestehenden Tab zur konfigurierten Chart-URL -- niemals einen zusätzlichen Tab, solange irgendeiner wiederverwendet werden kann, und niemals eine bereits offene Chartseite

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `chart_url` | str | nein | `None` | Chart-URL, falls noch keine Chartseite offen ist |

**Liefert:** Kontrakt-Ergebnis (ok/status/warnings/side_effects/data); data trägt Konfiguration, die Wartezeit des Pollers, den Login-Status und -- nur nach einem selbst ausgelösten Browser- oder Seitenaufbau -- unter content_wait die Wartezeit auf den Chart-Inhalt

### `tv_system_get_health`

CLI: `tv_system_get_health`

Passiver Verbindungsstatus zum Automations-Browser: läuft der konfigurierte Browser, ist der Debug-Port offen, antwortet CDP, ist eine TradingView-Seite mit window.TradingViewApi geladen. Startet nichts und verändert keinen Chart-Zustand. Browser, Profil und Port kommen aus der Konfiguration; die optionalen Argumente entsprechen den CLI-Flags und haben Vorrang vor allem anderen.

**Veraendert:** keine

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** dict mit Status, Konfiguration und den vier Einzelprüfungen (checks)

### `tv_system_get_object_inventory`

CLI: `tv_system_get_object_inventory`

Liest den vollständigen Kontostand in EINEM Aufruf: Cloud-Pine-Skripte, Beobachtungslisten (Zeilen im 'Watchlisten'-Dialog, nicht die Symbole der aktiven Liste), Alarme, Zeichnungen, Chart-Zustand (Symbol/Timeframe/Typ/sichtbare Studies) und den Bindungszustand der Pine-Editor-Session -- jeweils mit Namen bzw. IDs, nicht nur Anzahlen. Mit optionalen `expected_*`-Sollwerten benennt es Abweichungen selbst (data.deviations), statt zwei Listen zum Vergleichen auszugeben. Ruft für die Bestände ausschließlich bestehende Lese-Tools auf, kein eigener CDP-Zugriff; läuft dadurch in Sekunden. Der Bindungszustand kommt aus pine_common (derselbe Baustein, auf dem tv_pine_get_editor_name aufsetzt) -- OHNE dessen Nebenwirkung, den Editor bei Bedarf zu öffnen. Ist der Editor zu, steht in data.pine_editor_binding ein ausdrückliches 'checked: false' mit Grund, NIE ein geratenes 'bound: false'. Liefert ohne weitere Angabe die fünf Bereiche (je mit count und Namen/IDs) sowie compared, checked, deviations, clean; pine_editor_binding und duration_seconds kommen nur auf Anforderung (fields, z. B. ['+diagnose'] oder ['alles']) -- sie beschreiben den Lesevorgang, nicht den Bestand.

**Veraendert:** ändert keinen Bestand -- liest nur; öffnet über die aufgerufenen Tools vorübergehend das Watchlist- bzw. Alarm-Panel (bestehende Vorbedingung dieser Lesewege) und stellt die ursprünglich aktive Widgetbar-Seite danach wieder her. EIN Nebeneffekt bleibt: ein zuvor GEOEFFNETER Pine-Editor ist nach dem Aufruf zu (live gemessen 02.08.2026 -- Editor geoeffnet, Kontostand gelesen, Editor zu). Deshalb wird der Bindungszustand als ERSTES gelesen, vor den fünf Lesevorgängen; wiederhergestellt wird der Editor nicht

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `expected_pine_scripts` | int | nein | `None` | Sollwert: Anzahl gespeicherter Cloud-Pine-Skripte |
| `expected_watchlist_rows` | int | nein | `None` | Sollwert: Anzahl Beobachtungslisten (Zeilen im 'Watchlisten'-Dialog, inkl. Systemeintrag) |
| `expected_alerts` | int | nein | `None` | Sollwert: Anzahl Alarme |
| `expected_drawings` | int | nein | `None` | Sollwert: Anzahl Zeichnungen |
| `expected_symbol` | str | nein | `None` | Sollwert: Chart-Symbol, z. B. BINANCE:BTCUSDT |
| `expected_resolution` | str | nein | `None` | Sollwert: Timeframe, z. B. 1D |
| `expected_chart_type` | int | nein | `None` | Sollwert: Chart-Typ (Zahl) |
| `expected_visible_indicators` | list | nein | `None` | Sollwert: Namen der Studies, die (und nur die) sichtbar sein sollen |
| `expected_bound` | bool | nein | `None` | Sollwert: ob die Pine-Editor-Session an ein Skript gebunden sein soll (bei geschlossenem Editor nicht pruefbar -- dann Warnung statt Abweichung) |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt pine_scripts/watchlist/alerts/drawings/chart (je mit count und Namen/IDs), pine_editor_binding (checked; bei checked:true zusätzlich bound, script_id, script_name, script_title und unbound_placeholder -- bei ungebundener Session stehen die Namen auf null und der lokalisierte Anzeigetext in unbound_placeholder, und script_title bleibt nach einem Kopiervorgang leer; zum Identifizieren script_id/script_name nehmen), compared, checked (Namen der tatsächlich durchgeführten Teilprüfungen), deviations, clean (null, wenn nichts verglichen wurde), duration_seconds. Standard-Set: die fünf Bereiche als Ganzes, compared, checked, deviations, clean. Diagnose: pine_editor_binding, duration_seconds

### `tv_system_launch_browser`

CLI: `tv_system_launch_browser`

Startet den konfigurierten Automations-Browser sichtbar mit eigenem Debug-Port und eigenem Profil (kein headless, keine Kill-Flags). Ist der Port bereits offen und benutzbar, wird keine zweite Instanz gestartet, sondern die vorhandene als benutzbar gemeldet. Läuft bereits eine andere Instanz desselben Profils, wird genau das benannt (Profilpfad in der Meldung) statt eines generischen Timeouts. Browser, Profil und Port kommen aus der Konfiguration; die optionalen Argumente entsprechen den CLI-Flags und haben Vorrang vor allem anderen.

**Veraendert:** startet einen sichtbaren Browser-Prozess (kein Kill vorhandener Instanzen) und legt das Profilverzeichnis an, falls es noch nicht existiert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** dict mit Status, Konfiguration, ausgeführtem Kommando und Detailtext


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
