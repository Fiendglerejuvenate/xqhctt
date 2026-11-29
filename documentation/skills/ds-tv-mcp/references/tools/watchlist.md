# Tool-Referenz: watchlist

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


Enthalten: **8 Tools** (`tv_watchlist_*`).

## Inhalt

- `tv_watchlist_add`
- `tv_watchlist_delete_entire_list`
- `tv_watchlist_get_active_list_symbols`
- `tv_watchlist_list_all_lists`
- `tv_watchlist_new`
- `tv_watchlist_remove_all_symbols`
- `tv_watchlist_remove_symbols`
- `tv_watchlist_set_active_list`

### `tv_watchlist_add`

CLI: `tv_watchlist_add`

Fügt ein Symbol oder mehrere (JSON-Array) zu einer Beobachtungsliste hinzu, über tv_watchlist_get_active_list_symbols zurückgelesen verifiziert -- zählt den Endzustand je Symbol (added/already_contained/not_found/list_full), kein pauschaler Abbruch bei einem unbekannten Symbol dazwischen. ok ist true GENAU DANN, wenn jedes verlangte Symbol danach in der Liste steht (already_contained zählt als Erfolg -- das Ziel ist erreicht). Sonst ok:false mit dem Grund im Status: watchlist_full (Liste voll) oder symbols_not_found (Symbol gibt es nicht) -- bei beiden Ursachen zugleich incomplete, dann trennt data auf. Erneutes Aufrufen ist unschädlich: bereits enthaltene Symbole landen in already_contained. Ohne 'name' die aktive Liste, kein Wechsel. Mit 'name' wird die benannte Liste zuerst aktiviert und danach die vorher aktive Liste wiederhergestellt -- der tatsächliche Ablauf steht in side_effects des Ergebnisses. Wird die Zielliste während des Laufs voll (TradingViews Eintragslimit), landen das auslösende Symbol und alle noch nicht versuchten in list_full statt in not_found -- der Warndialog wird dabei erkannt und geschlossen, bevor das Tool zurückkehrt. Scheitert mit 'name' die Rückstellung der vorher aktiven Liste, meldet data.previous_list_restored das als False, zusätzlich eine Warnung -- die eigentliche Arbeit war davon unberührt.

**Veraendert:** fügt Symbol(e) zur Zielliste hinzu; mit 'name' zusätzlich: aktiviert die Zielliste und stellt danach die vorher aktive Liste wieder her

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `symbol` | str | ja | — | Ein Symbol, oder ein JSON-Array mehrerer Symbol-Strings als String, z. B. '["BINANCE:BTCUSDT","BINANCE:ETHUSDT"]' |
| `name` | str | nein | `None` | Zielliste -- ohne Angabe die aktive Liste |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt added, already_contained, not_found, list_full, before_count, after_count, list_name, und -- nur mit 'name' -- previous_list_restored

### `tv_watchlist_delete_entire_list`

CLI: `tv_watchlist_delete_entire_list`

Löscht eine Beobachtungsliste SAMT Inhalt -- über den echten Löschweg im 'Watchlisten'-Dialog (Zeilen-Aktion 'Entfernen'), NICHT über das Kopfzeilen-Menü (das leert nur, s. tv_watchlist_remove_all_symbols). Ohne 'name' die aktive Liste -- die Aktion trifft die Zeile über ihre ID, ohne sie zur aktiven zu machen, ein Aktivwechsel entfällt deshalb ganz. Nachgewiesen über das Inventar: die Liste steht danach nicht mehr darin, nicht nur leer. Greift nur mit confirm=True; ohne Bestätigung wird nichts angefasst. Die Rückgabe nennt die tatsächlich gelöschte Liste (name), nicht zwingend den angeforderten. Bleibt die Zeile nach der Bestätigung im Inventar, wird auf ihr Verschwinden gewartet (rund 33 s Deckel, Abbruch sobald sie weg ist) -- TradingView quittiert unter Last verzögert. Status 'delete_not_confirmed' heißt deshalb NICHT 'fehlgeschlagen', sondern 'ausgelöst und bestätigt, Wirkung nicht nachweisbar': dann das Inventar prüfen (tv_watchlist_list_all_lists), nicht erneut löschen.

**Veraendert:** löscht eine Beobachtungsliste unwiderruflich (nur mit confirm=True) -- kein Aktivwechsel nötig

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | nein | `None` | Zielliste -- ohne Angabe die aktive Liste |
| `confirm` | bool | nein | `False` | Muss explizit True sein, sonst wird nichts gelöscht |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt name, before_count, after_count -- bei verzögerter Bestätigung zusätzlich verify_timeline und verify_elapsed_total (rohe Zeitreihe), dann auch bei ok=True. Standard-Set: name, before_count, after_count -- das ist bei einem Löschtool der Wirkungsnachweis selbst, kein Beiwerk. Diagnosefelder (nur auf Anforderung): verify_timeline, verify_elapsed_total

### `tv_watchlist_get_active_list_symbols`

CLI: `tv_watchlist_get_active_list_symbols`

Liest alle Symbole einer Beobachtungsliste, voll qualifiziert (z. B. BINANCE:BTCUSDT) -- vollständig, nicht nur den virtualisiert gerenderten DOM-Ausschnitt. Abschnittstrenner der Liste stehen NICHT in symbols und zählen nicht in count; ihre Anzahl steht getrennt in sections (feldgleich mit tv_watchlist_list_all_lists). Ohne 'name' die aktive Liste, kein Wechsel. Mit 'name' wird die benannte Liste zuerst aktiviert und danach die vorher aktive Liste wiederhergestellt -- der tatsächliche Ablauf steht in side_effects des Ergebnisses. Eine leere Liste ist ok:true mit leerem Ergebnis. Nennt den Namen der gelesenen Liste (list_name). Liefert KEINE Preise/Änderungen (siehe tv_data_get_symbol_quote_by_chart_switch). Scheitert mit 'name' die Rückstellung der vorher aktiven Liste, meldet data.previous_list_restored das als False, zusätzlich eine Warnung -- das Lesen selbst war davon unberührt.

**Veraendert:** öffnet bei Bedarf das Watchlist-Panel -- kein Chart-Zustand betroffen; mit 'name' zusätzlich: aktiviert die Zielliste und stellt danach die vorher aktive Liste wieder her

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | nein | `None` | Zielliste -- ohne Angabe die aktive Liste |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt symbols (Liste voll qualifizierter Strings, ohne Abschnittstrenner), count, sections (Anzahl der Abschnitte), list_name, und -- nur mit 'name' -- previous_list_restored

### `tv_watchlist_list_all_lists`

CLI: `tv_watchlist_list_all_lists`

Listet alle Beobachtungslisten des Kontos -- Name, interne ID, Anzahl der Symbole und Abschnitte getrennt ausgewiesen (nicht die im Badge zusammengezählte Summe), welche Liste gerade aktiv ist. Der System-Eintrag 'Gelöschte Symbole' ist über is_system als solcher erkennbar, keine Nutzerliste. Liefert ohne weitere Angabe je Liste id, name, symbols (Anzahl), active und is_system, dazu count; sections (Anzahl) kommt nur auf Anforderung (fields, z. B. ['+sections']).

**Veraendert:** öffnet bei Bedarf das Watchlist-Panel -- rein lesend, kein Chart-Zustand betroffen

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt lists (Zeilen mit id/name/symbols/sections/active/is_system), count. Standard-Set je Liste: id, name, symbols, active, is_system, dazu count. Nur auf Anforderung je Liste: sections. Diagnosefelder hat dieses Tool keine

### `tv_watchlist_new`

CLI: `tv_watchlist_new`

Legt eine neue, leere Beobachtungsliste an -- über das Kopfzeilen-Menü ('Neue Liste erstellen'), über das Inventar ('Watchlisten'-Dialog) zurückgelesen. Ein bereits vergebener Name führt zu ok:false/name_already_exists statt zu einem stillen Duplikat.

**Veraendert:** legt eine neue Beobachtungsliste an und macht sie zur aktiven Liste

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | ja | — | Name der neuen Liste |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt name, list_id, symbol_count

### `tv_watchlist_remove_all_symbols`

CLI: `tv_watchlist_remove_all_symbols`

Entfernt ALLE Symbole einer Beobachtungsliste -- die Liste selbst bleibt bestehen (nachgewiesen über das Inventar). Ohne 'name' die aktive Liste, kein Wechsel. Mit 'name' wird die benannte Liste zuerst aktiviert und danach die vorher aktive Liste wiederhergestellt -- der tatsächliche Ablauf steht in side_effects des Ergebnisses. Greift nur mit confirm=True; ohne Bestätigung wird nichts angefasst. Die Rückgabe nennt die tatsächlich geleerte Liste (name), nicht zwingend den angeforderten. Scheitert mit 'name' die Rückstellung der vorher aktiven Liste, meldet data.previous_list_restored das als False, zusätzlich eine Warnung -- das Leeren selbst war davon unberührt.

**Veraendert:** entfernt alle Symbole einer Beobachtungsliste (nur mit confirm=True); mit 'name' zusätzlich: aktiviert die Zielliste und stellt danach die vorher aktive Liste wieder her

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | nein | `None` | Zielliste -- ohne Angabe die aktive Liste |
| `confirm` | bool | nein | `False` | Muss explizit True sein, sonst wird nichts geleert |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt name, before_count, after_count, still_in_inventory, und -- nur mit 'name' -- previous_list_restored

### `tv_watchlist_remove_symbols`

CLI: `tv_watchlist_remove_symbols`

Entfernt ein oder mehrere Symbole aus einer Beobachtungsliste, über tv_watchlist_get_active_list_symbols zurückgelesen verifiziert. Ohne 'name' die aktive Liste, kein Wechsel. Mit 'name' wird die benannte Liste zuerst aktiviert und danach die vorher aktive Liste wiederhergestellt -- der tatsächliche Ablauf steht in side_effects des Ergebnisses. Ein nicht enthaltenes Symbol ist ok:false mit Grund (bei genau einem angeforderten Symbol) bzw. taucht in data.not_contained auf (bei mehreren). Scheitert mit 'name' die Rückstellung der vorher aktiven Liste, meldet data.previous_list_restored das als False, zusätzlich eine Warnung -- die eigentliche Arbeit war davon unberührt.

**Veraendert:** entfernt Symbole aus der Zielliste; mit 'name' zusätzlich: aktiviert die Zielliste und stellt danach die vorher aktive Liste wieder her

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `symbol` | str | ja | — | Ein Symbol, oder ein JSON-Array mehrerer Symbole als String |
| `name` | str | nein | `None` | Zielliste -- ohne Angabe die aktive Liste |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt (je nach Anzahl) symbol/removed/not_contained, before_count, after_count, list_name, und -- nur mit 'name' -- previous_list_restored

### `tv_watchlist_set_active_list`

CLI: `tv_watchlist_set_active_list`

Macht eine benannte, BESTEHENDE Beobachtungsliste zur aktiven Liste -- DAUERHAFT: es stellt am Ende NICHTS zurück, anders als die vier 'name'-Tools der Gruppe, die kurz wechseln und zurückstellen (tv_watchlist_new legt dagegen eine NEUE Liste an und lässt sie aktiv, tv_watchlist_delete_entire_list wechselt gar nicht erst). Die vorher aktive Liste steht gemessen in data.previous_list. War die benannte Liste bereits aktiv, ist das ein gemessener No-op (data.switched: false), keine Erfolgsbehauptung. Eine unbekannte Liste ist ok:false/list_not_found, kein stiller Erfolg.

**Veraendert:** macht die benannte Beobachtungsliste dauerhaft zur aktiven Liste -- kein Zurückstellen

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `name` | str | ja | — | Zu aktivierende Liste |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt name, previous_list, switched


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
