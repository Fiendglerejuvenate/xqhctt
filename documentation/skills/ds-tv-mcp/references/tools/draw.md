# Tool-Referenz: draw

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


Enthalten: **6 Tools** (`tv_draw_*`).

## Inhalt

- `tv_draw_create_drawing`
- `tv_draw_get_properties`
- `tv_draw_list_available_tools`
- `tv_draw_list_drawings`
- `tv_draw_remove_all_drawings`
- `tv_draw_remove_drawings`

### `tv_draw_create_drawing`

CLI: `tv_draw_create_drawing`

Zeichnet ein Werkzeug aus der Werkzeugliste (siehe tv_draw_list_available_tools) auf den aktiven Chart. type ist der API-Name aus der Werkzeugliste (z. B. trend_line, head_and_shoulders), points ein JSON-Array von {price, time} mit genau der dort genannten Punktzahl ('beliebig' bei freihändigen Werkzeugen). Zeit als Unix-Sekunden, brauchbare Werte liefert tv_chart_get_visible_range. Ein unbekannter type oder eine falsche Punktzahl erreichen den Chart gar nicht erst (ok:false, verwertbarer Grund). Verifiziert per tv_draw_list_drawings vor/nach dem Anlegen. Eine angelegte Zeichnung überlebt keinen Tab-Neuaufbau und keinen Layout-Wechsel, solange sie nicht per tv_layout_save gesichert wurde.

**Veraendert:** legt eine Zeichnung auf dem gemeinsamen Chart-Zustand an

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `type` | str | ja | — | API-Name aus der Werkzeugliste, z. B. trend_line |
| `points` | str | ja | — | JSON-Array von {price, time} als String, z. B. '[{"price":59000,"time":1753000000},{"price":63000,"time":1753100000}]' |
| `text` | str | nein | `None` | Textinhalt (Pflicht bei type=text) |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt shape, before_count, after_count

### `tv_draw_get_properties`

CLI: `tv_draw_get_properties`

Liest Eigenschaften und Punkte einer Zeichnung per Zeichnungs-ID (aus tv_draw_list_drawings). Eine nicht vorhandene ID meldet ok:false mit Grund, kein leerer Erfolg.

**Veraendert:** keine -- rein lesend

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `drawing_id` | str | ja | — | Zeichnungs-ID (aus tv_draw_list_drawings) |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt id, properties, points

### `tv_draw_list_available_tools`

CLI: `tv_draw_list_available_tools`

Liefert die Werkzeugliste für tv_draw_create_drawing, gruppiert wie im TradingView-Zeichen-Menü. Ohne group nur die sechs Gruppennamen mit ihrer Anzahl (group, count) -- nicht die 87 Einträge. Mit group=<Gruppenname> deren Werkzeuge: Gruppe, Anzeigename, type (der Wert, den tv_draw_create_drawing als type erwartet) und Punkte ('beliebig' bei freihändigen Werkzeugen wie polyline). group='alles' liefert unverändert die vollständige Tabelle (87 Einträge). Eine unbekannte Gruppe meldet ok:false und nennt die sechs gültigen Namen. Dieselbe Quelle, gegen die tv_draw_create_drawing seinen type prüft -- keine zweite Liste, kein Raten des richtigen Namens.

**Veraendert:** keine -- liest nur die eingebaute Werkzeugliste, kein Chart-Zugriff

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `group` | str | nein | `None` | Gruppenname (siehe die Gruppenliste ohne Angabe) oder 'alles' für die vollständige Tabelle. Ohne Angabe: nur die sechs Gruppennamen mit ihrer Anzahl. |

**Liefert:** Kontrakt-Ergebnis; ohne group: data.groups ist eine Liste von {group, count}. Mit group (einschließlich 'alles'): data.tools ist eine Liste von {group, label, type, points}, data.count deren Anzahl.

### `tv_draw_list_drawings`

CLI: `tv_draw_list_drawings`

Listet alle Zeichnungen des aktiven Charts -- je Eintrag Zeichnungs-ID und Typ. Ein Chart ohne Zeichnungen liefert eine leere Liste, kein Fehler. Liefert ohne weitere Angabe je Zeichnung id und type; die Punkte (points) kommen nur auf Anforderung (fields, z. B. ['+points'] oder ['alles']) -- für eine bestimmte Zeichnung liefert tv_draw_get_properties sie ohnehin gezielt.

**Veraendert:** keine -- rein lesend

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data.shapes ist eine Liste von {id, type, points}. Standard-Set je Zeichnung: id, type. Nur auf Anforderung: points. Diagnosefelder hat dieses Tool keine

### `tv_draw_remove_all_drawings`

CLI: `tv_draw_remove_all_drawings`

Entfernt ALLE Zeichnungen des aktiven Charts -- nur mit confirm=True. Fehlt confirm, passiert nichts, das Ergebnis benennt den fehlenden Parameter. Kein Papierkorb: auf einem Layout des Nutzers ist das irreversibel.

**Veraendert:** entfernt alle Zeichnungen auf dem gemeinsamen Chart-Zustand (nur mit confirm=True)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `confirm` | bool | nein | `False` | Muss explizit True sein, sonst wird nichts gelöscht |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt removed_count, before_count, after_count

### `tv_draw_remove_drawings`

CLI: `tv_draw_remove_drawings`

Entfernt eine oder mehrere Zeichnungen per Zeichnungs-ID (aus tv_draw_list_drawings) -- drawing_id nimmt eine einzelne ID oder ein JSON-Array mehrerer. Bei genau einer ID meldet eine unbekannte ID ok:false (shape_not_found) und entfernt nichts anderes; bei mehreren kommen Entferntes und nicht Gefundenes getrennt zurück (data.removed/not_found), eine unbekannte ID darunter entfernt ebenfalls nichts anderes. Verifiziert per tv_draw_list_drawings vor/nach dem Entfernen.

**Veraendert:** entfernt eine oder mehrere Zeichnungen auf dem gemeinsamen Chart-Zustand

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `drawing_id` | str | ja | — | Eine Zeichnungs-ID, oder ein JSON-Array mehrerer Zeichnungs-IDs als String |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt bei einer ID drawing_id/before_count/after_count, bei mehreren removed/not_found/not_removed/before_count/after_count


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
