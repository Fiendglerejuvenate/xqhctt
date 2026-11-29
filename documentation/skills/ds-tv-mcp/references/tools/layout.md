# Tool-Referenz: layout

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


Enthalten: **5 Tools** (`tv_layout_*`).

## Inhalt

- `tv_layout_list`
- `tv_layout_new_and_activate`
- `tv_layout_rename`
- `tv_layout_save`
- `tv_layout_switch`

### `tv_layout_list`

CLI: `tv_layout_list`

Listet gespeicherte TradingView-Layouts -- über die interne API (TradingViewApi.getSavedCharts()), kein DOM-Scraping. Liefert ohne weitere Angabe je Layout nur id, name und url-Slug, dazu count; resolution, favorite und modified kommen nur auf Anforderung (fields, z. B. ['+modified'] oder ['alles']). Das Symbol eines Layouts steht bewusst NICHT drin: TradingViews Summary-Feld trägt den Zustand vom Anlegen und wird beim Speichern nicht fortgeschrieben (gemessen 18.08.2026 über fünf Layouts: viermal leer, einmal ein anderes als das geladene). Welches Symbol ein Layout zeigt, sagt erst chart_get_state nach layout_switch.

**Veraendert:** keine (reiner Lesezugriff über die interne API)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt layouts (Liste) und count. Standard-Set je Layout: id, name, url -- dazu count. Nur auf Anforderung: resolution, favorite, modified. Diagnosefelder hat dieses Tool keine

### `tv_layout_new_and_activate`

CLI: `tv_layout_new_and_activate`

Legt ein neues, leeres, benanntes Layout an -- nur über den UI-Pfad möglich (kein API-Save-Weg gefunden): öffnet den 'Layout erstellen'-Dialog, tippt den Namen, bestätigt. TradingView öffnet das neue Layout dabei MANCHMAL in einem neuen Tab (kein verlässliches Erfolgskriterium, gemessen) -- der Erfolg wird stattdessen über layout_list nachgewiesen: kam seit dem Absenden ein Layout mit dem angeforderten Namen dazu, gilt das Anlegen als erfolgreich, unabhängig vom Tab. Öffnet TradingView doch einen neuen Tab, wechselt das aktive CDP-Ziel automatisch dorthin. Der Chart hängt danach am NEUEN Layout: kam kein Tab, wird es im laufenden Tab geladen (derselbe interne Weg wie tv_layout_switch) -- vorher blieb der Chart in diesem Fall am alten Layout hängen, während das Tool Erfolg meldete, und ein anschließender Schreibzugriff traf das falsche Layout. 'activated' im Ergebnis sagt gemessen, ob das gelungen ist; scheitert nur das Laden, bleibt es beim Erfolg für das Anlegen (das Layout steht in der Cloud) und eine Warnung nennt den offenen Rest.

**Veraendert:** legt ein neues, irreversibles Layout in der TradingView-Cloud an (kein Löschweg) und macht es zum geladenen Layout des Charts -- öffnet dabei manchmal zusätzlich einen neuen Browser-Tab und wechselt dann das aktive CDP-Ziel auf diesen Tab; sonst wird im laufenden Tab dorthin gewechselt (der bisherige Chart-Zustand ist damit nicht mehr geladen -- Ungespeichertes vorher sichern)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | ja | — | Name des neuen Layouts |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt name, slug, layout_id, new_tab_opened, activated sowie -- nur wenn ein neues Tab aufging -- target_id und url; wait und symbol, sobald das neue Layout geladen ist

### `tv_layout_rename`

CLI: `tv_layout_rename`

Benennt das Cloud-Layout um, an das der Chart GERADE gebunden ist -- über TradingViews Menüpunkt 'Umbenennen...', der über die Signatur seines Icons gefunden wird (sprachunabhängig, kein Anzeigetext). Optionaler 'identifier' (Name/Slug/ID aus layout_list) bestätigt das erwartete Ziel: hängt der Chart an einem ANDEREN Layout, bricht der Aufruf ab, bevor ein Menü geoeffnet wird (status: bound_to_different_layout). Trägt das Layout den gewünschten Namen bereits, passiert nichts (status: name_unchanged). Der Erfolg wird am lokalen Bindungszustand belegt (metaInfo.name); layout_list wird zusätzlich gelesen und als 'list_confirmed' gemeldet, ohne dass der Erfolg daran hängt -- die Liste spiegelt einen frischen Schreibvorgang gemessen nicht immer sofort. Benennt IMMER das geladene Layout: ein anderes wird nicht erreicht, dafür vorher layout_switch.

**Veraendert:** ändert den Namen des aktuell gebundenen Cloud-Layouts sofort und ohne weiteres Speichern (kein Undo für den vorherigen Namen); öffnet dafür kurzzeitig das Layout-Menü und den Umbenenn-Dialog und schließt beide wieder

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `new_name` | str | ja | — | Der neue Layoutname |
| `identifier` | str | nein | `None` | Erwarteter Ziel-Slug/-Name/-ID (aus layout_list) -- weicht die aktuelle Bindung ab, wird nichts umbenannt |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt layout (id/slug), previous_name, new_name und list_confirmed (bool oder null, wenn die Liste nicht gelesen werden konnte)

### `tv_layout_save`

CLI: `tv_layout_save`

Speichert den aktuellen Chart-Zustand (Symbol, Auflösung, Studies, Zeichnungen) in das Layout, an das der Chart GERADE gebunden ist -- über die interne API (_saveChartService.saveExistentChart()), kein Tastendruck. Optionaler 'identifier' (Name/Slug/ID aus layout_list) bestätigt das erwartete Ziel: hängt der Chart an einem ANDEREN Layout, bricht der Aufruf VOR jedem Schreibzugriff ab (status: bound_to_different_layout). Der Erfolg wird am lokalen Bindungs-zustand belegt (has_changes wechselt auf false, gemeldete uid passt zum Ziel) -- layout_list zeigt einen stillen Save gemessen NICHT sofort an und taugt hier nicht als Nachweis.

**Veraendert:** überschreibt den Inhalt des aktuell gebundenen Cloud-Layouts mit dem Live-Chart-Zustand -- irreversibel (kein Undo für den vorherigen Stand); bricht ohne jeden Schreibzugriff ab, wenn ein angegebener 'identifier' nicht zum gebundenen Layout passt

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `identifier` | str | nein | `None` | Erwarteter Ziel-Slug/-Name/-ID (aus layout_list) -- weicht die aktuelle Bindung ab, wird nichts gespeichert |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt layout (id/name/slug), symbol, resolution, verified (bool, ob der lokale Bindungszustand die Speicherung bestätigt)

### `tv_layout_switch`

CLI: `tv_layout_switch`

Lädt ein gespeichertes Layout per Name, URL-Slug oder ID -- über die interne API (TradingViewApi.loadChartFromServer()). Bleibt im selben Tab (kein neues CDP-Ziel, anders als layout_new_and_activate). Verifiziert per chart_get_state nach dem Wechsel.

**Veraendert:** wechselt Symbol/Auflösung/Studies des gemeinsamen Chart-Zustands auf das Ziel-Layout

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `identifier` | str | ja | — | Layoutname, URL-Slug oder ID (aus layout_list) -- EXAKTER Vergleich, kein Teilstring: 'Strategie' trifft nie 'Strategie_2' |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt layout (id/name/url/resolution), symbol und resolution (beide aus dem gemessenen Chart-Zustand nach dem Wechsel), wait


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
