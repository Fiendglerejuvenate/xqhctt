# Tool-Referenz: multichart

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


Enthalten: **3 Tools** (`tv_multichart_*`).

### `tv_multichart_list_charts`

CLI: `tv_multichart_list_charts`

Listet alle Panes des aktuellen Rasters mit Symbol und Aktiv-Status. Ground Truth ist die tatsächlich sichtbare Pane-Anzahl (DOM), nicht eine interne, ggf. veraltete Zählung.

**Veraendert:** keine (reiner Lesezugriff)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt panes (chart_index/symbol/active), pane_count

### `tv_multichart_set_active_chart`

CLI: `tv_multichart_set_active_chart`

Fokussiert eine Pane per 0-basiertem Index -- per echtem Mausklick (CDP-Input-Domain) auf die Pane-Fläche, da die interne API keinen Ziel-Index entgegennimmt (gemessen). Verifiziert per multichart_list_charts, dass die Ziel-Pane danach aktiv ist.

**Veraendert:** fokussiert eine Pane (aktiviert sie, deaktiviert die übrigen im Raster)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `chart_index` | int | ja | — | 0-basierter Pane-Index (aus multichart_list_charts) |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt chart_index, pane_count, symbol, already_active

### `tv_multichart_set_grid`

CLI: `tv_multichart_set_grid`

Ändert das Pane-Raster (z. B. 'single', '2h', '2v', '3h', '3v' -- gemessen gültige Codes; weitere Codes werden unverändert an TradingView weitergereicht und dort validiert). Verifiziert die resultierende Pane-Anzahl über multichart_list_charts, nicht über den schreibenden Aufruf selbst.

**Veraendert:** ändert das Pane-Raster des gemeinsamen Chart-Zustands

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `layout` | str | ja | — | Rastername/-code, z. B. 'single', '2h', '2v', '3h', '3v' |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt layout, code, pane_count, panes, wait


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
