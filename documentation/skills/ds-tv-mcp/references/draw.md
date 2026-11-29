Alle Werkzeuge dieser Gruppe: [`tools/draw.md`](tools/draw.md)

## Zeichnen
Erst `tv_draw_list_available_tools`. Ohne Angabe liefert es nur die sechs
Gruppennamen mit ihrer Anzahl (Linien/Kanäle/Pitchforks, Gann und Fibonacci,
Muster, Prognose und Messung, Geometrische Formen, Anmerkungen) — nicht die
87 Werkzeuge. Erst mit `group=<Gruppenname>` stehen `type`-Wert und geforderte
Punktzahl je Werkzeug der Gruppe da; `group=alles` liefert die vollständige
Tabelle auf einmal. Eine unbekannte Gruppe meldet `ok:false` mit den sechs
gültigen Namen. **Nicht raten:** ein unbekannter `type` oder eine falsche
Punktzahl scheitert vor dem Chart-Zugriff. Zeiten sind Unix-Sekunden, brauchbare
Werte liefert `tv_chart_get_visible_range`.

Gezeichnet wird mit `tv_draw_create_drawing`: `type` aus der Werkzeugliste,
`points` als JSON-Array von `{price, time}` in genau der dort genannten Anzahl,
`text` nur bei `type=text` — dort Pflicht und geprüft, sonst optional und
ungeprüft. Prüfen mit
`tv_draw_list_drawings`, Einzelheiten und Punkte einer bestehenden Zeichnung mit
`tv_draw_get_properties` (`drawing_id`), entfernen mit `tv_draw_remove_drawings`
(eine `drawing_id` oder ein JSON-Array mehrerer).

**Die Zeit muss auf dem Chart liegen.** Ein Zeitpunkt außerhalb der geladenen
Bar-Reihe lässt sich nicht zeichnen — TradingView würde ihn still auf deren Rand
ziehen, und aus zwei weit auseinanderliegenden Punkten würden zwei
deckungsgleiche. Das Tool misst das nach und meldet `points_out_of_range`, statt
eine Zeichnung an einer nicht angeforderten Stelle stehen zu lassen; sie wird
wieder entfernt. Brauchbare Werte nennt `tv_chart_get_visible_range`; liegt der
gewünschte Zeitraum weiter zurück, holt ihn `tv_chart_set_visible_range` erst
heran (das lädt Historie nach). Das Einrasten auf den nächsten Balken ist davon
unberührt und normal.

`tv_draw_list_drawings` liefert ohne Angabe je Zeichnung nur `id` und `type` —
die Koordinaten (`points`) kommen erst mit `["+points"]`/`["alles"]`. Willst
du die Punkte EINER bestimmten Zeichnung, ist `tv_draw_get_properties` ohnehin
der gezieltere Weg.


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
