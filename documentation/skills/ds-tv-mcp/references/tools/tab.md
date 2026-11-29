# Tool-Referenz: tab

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


Enthalten: **4 Tools** (`tv_tab_*`).

### `tv_tab_close`

CLI: `tv_tab_close`

Schließt den aktuellen Tab (oder einen anderen per 0-basiertem Index aus tabs, oder einen beliebigen Tab per target_id -- nur so sind die Nicht-Chart-Tabs aus other_tabs erreichbar). Schließt NIEMALS den letzten verbliebenen Chart-Tab -- der Zugriffsweg dieses Projekts hängt an einer offenen Chart-Seite -- und meldet das ausdrücklich statt stillschweigend nichts zu tun. Ist ein bestimmter Reiter gemeint, adressiere ihn über target_id: der tab_index stammt aus der CDP-Zielliste, nicht aus der Reiterleiste, und verschiebt sich nach tv_tab_open_new_and_activate -- ein veralteter Index trifft hier unwiderruflich den falschen Reiter.

**Veraendert:** schließt einen Browser-Tab (nie den letzten verbliebenen Chart-Tab)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `tab_index` | int | nein | `None` | 0-basierter Index eines Chart-Tabs aus tv_tab_list (Vorgabe: der aktuell aktive Tab) -- verschiebt sich nach tv_tab_open_new_and_activate; für einen bestimmten Reiter target_id verwenden |
| `target_id` | str | nein | `None` | Der verlässliche Weg zu einem bestimmten Reiter: die Target-ID bezeichnet immer denselben Tab, während sich tab_index verschieben kann. Aus tabs oder other_tabs -- nur so sind die Nicht-Chart-Tabs erreichbar. Alternative zu tab_index |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt closed_tab_index, closed_target_id, closed_url, tabs, count, other_tabs, other_count

### `tv_tab_list`

CLI: `tv_tab_list`

Listet den offenen Tab-Bestand in zwei Mengen: Chart-Tabs (tabs/count, mit tab_index, Target-ID, URL, Titel, Aktiv-Status) und alle übrigen Seiten-Tabs (other_tabs/other_count, ohne tab_index -- über ihre Target-ID ansprechbar). Kein stiller Filter: was offen ist, steht in der Ausgabe. Der tab_index zählt die CDP-Zielliste ab, nicht die Reiterleiste des Browsers: zuletzt geöffnete oder aktivierte Reiter stehen vorn. Ein neuer Reiter (tv_tab_open_new_and_activate) bekommt deshalb Index 0 und schiebt alle übrigen nach hinten -- der Index gilt nur bis zur nächsten Bestandsänderung, ein bestimmter Reiter wird über seine target_id angesprochen. Liefert ohne weitere Angabe tabs und count sowie other_count; other_tabs (die fremden Browser-Tabs mit Titel und URL) kommt nur auf Anforderung (fields, z. B. ['+other_tabs'] oder ['alles']).

**Veraendert:** keine (reiner Lesezugriff)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt tabs (tab_index/id/url/title/active), count, other_tabs (id/url/title), other_count. Standard-Set: tabs, count, other_count. Nur auf Anforderung: other_tabs. Diagnosefelder hat dieses Tool keine

### `tv_tab_open_new_and_activate`

CLI: `tv_tab_open_new_and_activate`

Öffnet einen neuen Chart-Tab (Vorgabe: dieselbe URL wie der aktuell aktive Tab) und wechselt das aktive CDP-Ziel automatisch dorthin -- Folgeaufrufe (chart_set_symbol & Co.) arbeiten danach im NEUEN Tab, nicht mehr stumm im alten (die Ziel-Frage dieser Tool-Gruppe). Verschiebt den Adressraum: der neue Reiter steht danach an Index 0 der CDP-Zielliste und schiebt alle übrigen tab_index-Werte um eins nach hinten -- zuvor abgelesene Indizes zeigen danach auf einen anderen Reiter, also vor jeder weiteren Index-Nutzung tv_tab_list neu lesen.

**Veraendert:** öffnet einen neuen Browser-Tab und wechselt das aktive CDP-Ziel darauf

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `url` | str | nein | `None` | Ziel-URL (Vorgabe: URL des aktuell aktiven Chart-Tabs); muss mit http(s):// beginnen |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt target_id, url, tabs, count

### `tv_tab_set_active_for_tools`

CLI: `tv_tab_set_active_for_tools`

Wechselt das aktive CDP-Ziel auf den Tab am gegebenen 0-basierten Index (Reihenfolge wie tab_list) -- rein bei diesem Prozess gemerkt, keine Browser-Aktion. Verifiziert per Liveness-Ping, dass das neue Ziel tatsächlich antwortet. Der Index stammt aus der CDP-Zielliste, nicht aus der Reiterleiste des Browsers, und verschiebt sich nach tv_tab_open_new_and_activate -- vor dem Wechsel frisch aus tv_tab_list lesen.

**Veraendert:** wechselt das aktive CDP-Ziel für alle Folgeaufrufe (keine TradingView-Änderung)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `tab_index` | int | ja | — | 0-basierter Tab-Index (aus tab_list) |
| `browser` | str | nein | `None` | Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt tab_index, target_id, url, responsive, tabs


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
