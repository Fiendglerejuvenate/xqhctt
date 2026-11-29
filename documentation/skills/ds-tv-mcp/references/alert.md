Alle Werkzeuge dieser Gruppe: [`tools/alert.md`](tools/alert.md)

## Alarme
`tv_alert_create_price_alert` gilt für das **aktuell offene Chart-Symbol** — der Dialog hat
keine Symbolsuche. Erst das Symbol setzen, dann den Alarm. Mail- und
App-Benachrichtigung werden aktiv abgeschaltet, `webhook` bleibt unberührt.
`tv_alert_list_definitions` liest zurück, `tv_alert_delete_one_by_id` löscht genau einen über seine
`alert_id`. Einen Sammel-Löschweg gibt es bewusst nicht.

**Das Alarm-Panel kann veralten.** Es zeigt dann Alarme, die der Server nicht
mehr führt. Anlegen und Löschen prüfen ihren Erfolg deshalb am Server.
`alert_not_on_server` beim Löschen heißt: der Alarm ist schon weg, nur das
Panel hängt — Seite neu laden. Aus demselben Grund kann TradingView ein Anlegen
am Alarm-Limit ablehnen, obwohl der Server Platz hätte; auch dann erst neu laden.
`tv_alert_list_definitions` liest das Panel und kann in diesem Zustand zu viel
melden.

Je Alarm liefert `tv_alert_list_definitions` ohne Angabe nur `alert_id`,
`symbol`, `active`, `name`, `condition` — Auflösung, Alarmart, Stop-Grund,
Nachricht, Schwellenwert und die vier Benachrichtigungsschalter kommen erst
mit `fields`.

**Definitionen und Auslösungen sind zweierlei.** `tv_alert_list_triggered_events`
liest das Protokoll: was **tatsächlich ausgelöst** hat, mit echtem Zeitstempel
(Unix-Sekunden und ISO), Symbol und Meldungstext. Die Einträge tragen **keine**
`alert_id` — welcher Alarm ausgelöst hat, lässt sich aus diesen Daten nicht
zuordnen; behaupte es nicht. Sind im Panel Filter gesetzt oder ist die Liste noch
nicht vollständig nachgeladen, sagt eine Warnung, dass sie unvollständig ist;
`fully_loaded` steht dazu im Standard-Set. Ein leeres Protokoll ist `ok:true`.

Je Ereignis liefert es ohne Angabe `event_id`, `fired_at`, `fired_at_iso`,
`symbol`, `name`, `message`; `fire_time_display` (redundant zu
`fired_at_iso`), `ticker` (redundant zu `symbol`) und `webhook_status` kommen
erst mit `fields`, `filters` (die gesetzten Panel-Filter) ist Diagnose.
