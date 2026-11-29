# Tool-Referenz: alert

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


Enthalten: **4 Tools** (`tv_alert_*`).

### `tv_alert_create_price_alert`

CLI: `tv_alert_create_price_alert`

Legt einen Preis-Alarm auf dem aktuell offenen Chart-Symbol an ('crossing', 'greater_than', 'less_than'). Mail- und App-Push-Benachrichtigung werden IMMER aktiv abgeschaltet, unabhängig von Parametern -- keine externe Benachrichtigung geht nach außen. Ein abweichender symbol-Parameter ist ok:false NOCH VOR dem Alarm-Zugriff (der Dialog hat keine Symbolsuche, er ist an das Chart-Symbol gebunden). Erfolg wird an der Alarmliste des SERVERS zurückgelesen, nie über den Klick-Rücklaufwert; das Panel zählt nur, wenn die Serverliste nicht lesbar ist (dann mit Warnung). Veraltet das Panel, kann TradingView selbst das Anlegen am Alarm-Limit ablehnen, obwohl der Server Platz hätte -- ein Neuladen der Seite gleicht das an.

**Veraendert:** legt einen Preis-Alarm im Konto an -- Mail/App-Push immer abgeschaltet

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `condition` | str | ja | — | einer von crossing, greater_than, less_than |
| `threshold` | float | ja | — | Schwellenwert (echte Zahl) |
| `name` | str | ja | — | Alarmname (nicht-leer) |
| `message` | str | nein | `None` | Alarmnachricht (optional, sonst automatischer Text) |
| `symbol` | str | nein | `None` | voll qualifiziertes Wunschsymbol -- muss dem Chart-Symbol entsprechen |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt alert_id, condition, threshold, symbol, name

### `tv_alert_delete_one_by_id`

CLI: `tv_alert_delete_one_by_id`

Löscht GENAU EINEN Alarm über seine alert_id (`tv_alert_list_definitions`) -- eine Kennung, die es nicht gibt, ist ok:false mit Grund. Der Erfolg wird an der Alarmliste des SERVERS geprüft, nicht am Panel: das Panel kann veralten und Alarme zeigen, die der Server nicht mehr führt. Führt der Server den Alarm schon vorher nicht, wird nichts angeklickt (status alert_not_on_server; ein Neuladen der Seite gleicht das Panel an). Ist die Serverliste nicht lesbar, urteilt das Panel, mit Warnung. Löschen wirkt asynchron, wird deshalb in Runden abgewartet. Es gibt KEINEN Sammel-Löschweg ('alle löschen') -- weder als Parameter noch sonst: der einzige im Konto verfügbare Sammelweg (Menüpunkt 'Alle Inaktiven löschen') ist unwiderruflich und wurde bewusst nie angeklickt, auch nicht zum Messen. Ein Klickpfad dorthin wäre spekulativer Code auf einer irreversiblen Aktion -- das Fehlen des Sammelwegs ist deshalb Absicht, kein Lückenfall.

**Veraendert:** löscht EINEN Alarm im Konto unwiderruflich (kein Papierkorb bekannt); kein Sammel-Löschen

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `alert_id` | int | ja | — | Kennung des zu löschenden Alarms (aus tv_alert_list_definitions) |
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |

**Liefert:** Kontrakt-Ergebnis; data trägt alert_id, before_count, after_count

### `tv_alert_list_definitions`

CLI: `tv_alert_list_definitions`

Liest alle Alarme des Kontos über die React-Fiber-Collection des Alarm-Panels, nicht über den gerenderten DOM -- vollständig, unabhängig von einer Virtualisierung der Panel-Liste. Je Alarm verfügbar: Kennung, voll qualifiziertes Symbol, Auflösung, Alarmart, Zustand, Stop-Grund, Name, Nachricht, Bedingungsart und Schwellenwert (echter Float, kein lokalisierter Anzeigestring), sowie die Benachrichtigungsschalter einzeln. Ein Konto ohne Alarme ist ok:true mit leerer Liste. Liefert ohne weitere Angabe je Alarm Kennung, Symbol, Zustand, Name und Bedingungsart, dazu count; Auflösung, Alarmart, Stop-Grund, Nachricht, Schwellenwert und die vier Benachrichtigungsschalter kommen nur auf Anforderung (fields, z. B. ['+threshold']).

**Veraendert:** öffnet bei Bedarf das Alarm-Panel -- kein Chart-Zustand betroffen

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt alerts (Liste), count. Standard-Set je Alarm: alert_id, symbol, active, name, condition, dazu count. Nur auf Anforderung je Alarm: resolution, alert_type, stop_reason, message, threshold, notify_email, notify_mobile_push, notify_popup, notify_webhook. Diagnosefelder hat dieses Tool keine

### `tv_alert_list_triggered_events`

CLI: `tv_alert_list_triggered_events`

Liest das Alarmprotokoll -- die tatsächlich AUSGELÖSTEN Alarme mit Zeitpunkt, nicht ihre Definitionen (dafür tv_alert_list_definitions). Je Eintrag verfügbar: Ereignis-Kennung, Auslösezeitpunkt als Unix-Sekunden UND als ISO-Zeichenkette (echter Zeitwert, kein zurückgerechneter Anzeigestring) UND als Anzeigestring des Panels, voll qualifiziertes Symbol und Ticker, Name, Meldungstext und Webhook-Zustand. Gelesen wird die React-Fiber-Route des Protokoll-Reiters, nicht der gerenderte DOM. Ein leeres Protokoll ist ok:true mit leerer Liste. Sind im Panel Filter gesetzt oder ist die Liste noch nicht nachgeladen, sagt das eine Warnung -- die Liste ist dann unvollständig, unabhängig von 'fields'. Die Einträge tragen KEINE alert_id: eine Zuordnung zum auslösenden Alarm ist über diese Daten nicht möglich. Liefert ohne weitere Angabe je Eintrag event_id, fired_at, fired_at_iso, symbol, name und message, dazu count und fully_loaded; fire_time_display, ticker und webhook_status kommen je Eintrag nur auf Anforderung (fields, z. B. ['+ticker']), ebenso 'filters' (['+diagnose']).

**Veraendert:** öffnet bei Bedarf das Alarm-Panel und schaltet auf den Reiter 'Protokoll'; der vorher aktive Reiter wird danach wiederhergestellt -- kein Chart-Zustand betroffen, kein Alarm verändert

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `browser` | str | nein | `None` | Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad |
| `profile` | str | nein | `None` | Verzeichnis des Automationsprofils |
| `port` | str | nein | `None` | Debug-Port des Browsers |
| `fields` | list | nein | `None` | Feldauswahl der Rueckgabe: ohne Angabe das Standard-Set; '+feld' Standard-Set plus dieses Feld; '+diagnose' Standard-Set plus alle Diagnosefelder; eine Liste von Feldnamen genau diese Felder; 'alles' die vollstaendige Rueckgabe. Additive und explizite Angaben lassen sich nicht mischen. |

**Liefert:** Kontrakt-Ergebnis; data trägt events (Liste), count, filters, fully_loaded. Standard-Set je Eintrag: event_id, fired_at, fired_at_iso, symbol, name, message, dazu count, fully_loaded. Nur auf Anforderung je Eintrag: fire_time_display, ticker, webhook_status. Diagnosefeld: filters
