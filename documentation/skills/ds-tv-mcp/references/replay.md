Alle Werkzeuge dieser Gruppe: [`tools/replay.md`](tools/replay.md)

## Balkenwiedergabe

Die Wiedergabe versetzt den Chart an einen Zeitpunkt der Vergangenheit und lässt
die Kerzen von dort neu entstehen. Sie ist der Weg, ein Setup Bar für Bar
nachzuvollziehen — und der einzige, um Historie zu lesen, die weiter zurückreicht
als die 500 Bars von `tv_data_get_ohlcv`.

**Die eine Sache, die du wissen musst, bevor du sie anfasst:**

> Solange die Wiedergabe an einem Punkt der Vergangenheit steht, **endet die
> Bar-Reihe dort**. `tv_data_get_ohlcv`, `tv_data_get_indicator_values`,
> `tv_data_get_symbol_quote_by_chart_switch` und die Strategie-Tester-Tools
> liefern dann Vergangenheitswerte — **ohne dass am Aufruf oder am Ergebnis
> etwas anders aussieht**. An der Balkenzahl allein ist das nicht zu erkennen.

Wer das übersieht, misst einen fremden Zeitpunkt und meldet ihn als Gegenwart.

**Zwei Zustände, die du auseinanderhalten musst** — sie klingen gleich und
bedeuten Verschiedenes:

| Feld | Bedeutung |
|---|---|
| `at_past_point` | Die Bar-Reihe endet in der Vergangenheit. **Nur das** verfälscht die Datentools. |
| `mode_active` | Der Wiedergabe-Modus ist an, die Leiste ist offen. Sagt für sich genommen nichts über die Daten. |

Nach einem Sprung ans Ende gilt `mode_active: true` bei `at_past_point: false`:
die Wiedergabe läuft sichtbar, liefert aber wieder Gegenwartswerte.
`tv_chart_get_state` führt beides als `replay_active` und `replay_mode_active`,
dazu `replay_date`.

**Der Ablauf:**

- `tv_replay_start` mit `date` (ISO-8601, ohne Zeitzone gilt UTC) — schaltet den
  Modus selbst ein, kein Klick nötig. TradingView rastet auf den Balken ein, der
  **vor** dem Zeitpunkt endet; `requested_date` und `current_date` stehen beide
  im Ergebnis. Ohne `date` beginnt es am frühesten verfügbaren Punkt.
- `tv_replay_step_bars` mit `count` (Vorgabe 1, höchstens 500) geht weiter. Es
  wartet auf den neuen Balken, nicht nur auf die Bestätigung — die Bar-Reihe
  folgt dem Zeitpunkt rund 400 ms später (gemessen). Am Ende der Aufzeichnung
  bricht der Lauf ab und meldet die tatsächlich gegangenen Schritte
  (`ok:false` bei Teilerfolg).
- `tv_replay_get_status` ist die **erste Anlaufstelle**, wenn du wissen musst, ob
  die Datentools gerade Vergangenheit liefern. Rein lesend. Liefert ohne
  Angabe nur `available`, `mode_active`, `at_past_point`, `autoplay`,
  `current_date`, `current_resolution`, `symbol` — die zwölf übrigen Felder
  (u. a. `trading`, `resolutions`, `bar_count`, `saved_session_dialog`) sind
  Diagnose des laufenden Wiedergabe-Prozesses und kommen erst mit
  `["+diagnose"]` oder `["alles"]`. Läuft eine Handelssitzung, brauchst du
  also `+diagnose`, um an `trading` (Position/Gewinn/Anzahl Geschäfte) zu
  kommen.
- `tv_replay_jump_to_end` spult ans Ende und **bleibt im Modus** (siehe oben).
- `tv_replay_reset_to_start` geht auf den Startpunkt zurück, ohne dass du ihn
  mitgeben musst. Nach einem Seiten-Neuladen ist der Merker weg — dann meldet es
  `no_start_point`, statt zu raten.
- `tv_replay_set_autoplay` setzt einen **Zielzustand**, es schaltet nicht um:
  zweimal `running: true` lässt die Wiedergabe laufen. `speed` nimmt die
  Beschriftung (`10x`, `1x`, `0.1x`) oder die Verzögerung in Millisekunden —
  **klein = schnell**, 100 ms sind 10 Balken je Sekunde.
- **Ein laufendes Abspielen bewegt den Chart fortlaufend.** Jedes Datentool
  liest dann bei jedem Aufruf einen anderen Ausschnitt — ein Messwert, der
  daraus stammt, gilt für keinen bestimmten Zeitpunkt. Erst anhalten
  (`running: false`), dann lesen. Anhalten, Stoppen und der Sprung ans Ende
  gehen dabei jederzeit: sie warten anders als die übrigen Werkzeuge **nicht**
  darauf, dass die Bar-Reihe zur Ruhe kommt — bis zum 21.08.2026 taten sie das
  und waren dadurch bei laufendem Abspielen selbst nicht mehr erreichbar.
- `tv_replay_stop` beendet den Modus und stellt den Chart auf die Gegenwart
  zurück. Maßgeblich ist der **Modus**, nicht der Zeitpunkt: auch nach einem
  Sprung ans Ende beendet dieses Tool die Wiedergabe. War sie schon aus, kommt
  `ok` mit `status: "not_active"`.

**Räum hinter dir auf.** Ein liegengebliebener Wiedergabe-Zustand verfälscht
jede spätere Messung — auch die des Nutzers, der nichts davon weiß. Nach einer
Wiedergabe `tv_replay_stop`, und im Zweifel vorher `tv_replay_get_status`.

Steht beim Start der Dialog einer gespeicherten Wiedergabe-Sitzung im Weg, wählt
`tv_replay_start` „Neu starten" — **der gespeicherte Fortschritt geht damit
verloren**. Das ist Absicht (sonst würde der angeforderte Zeitpunkt still
überschrieben), aber sag es dem Nutzer.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
