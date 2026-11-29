# Tool-Referenz: symbol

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


Enthalten: **1 Tools** (`tv_symbol_*`).

### `tv_symbol_search`

CLI: `tv_symbol_search`

Sucht Symbole per Stichwort über TradingViews interne Suche (z. B. 'AAPL', 'crude oil', 'ES'). 'type_filter' schränkt optional auf einen Symboltyp ein (z. B. 'stock', 'futures', 'crypto', 'forex'). Liefert bis zu 15 Treffer; ein leeres Ergebnis (count:0) bedeutet kein Treffer, kein Fehler. Liefert ohne weitere Angabe je Treffer symbol, description, exchange, dazu query, type_filter, count und symbols_remaining; type und full_name kommen je Treffer nur auf Anforderung (fields, z. B. ['+full_name']).

**Veraendert:** keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `query` | str | ja | — | Suchbegriff, z. B. 'AAPL' oder 'crude oil' |
| `type_filter` | str | nein | `None` | Optionaler Symboltyp, z. B. 'stock', 'futures', 'crypto' |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt query, type_filter, results (symbol/description/exchange/type/full_name), count, symbols_remaining. Standard-Set: query, type_filter, count, symbols_remaining, dazu je Treffer symbol/description/exchange. Nur auf Anforderung je Treffer: type, full_name. Diagnosefelder hat dieses Tool keine


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
