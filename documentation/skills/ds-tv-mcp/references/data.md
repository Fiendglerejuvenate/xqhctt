Alle Werkzeuge dieser Gruppe: [`tools/data.md`](tools/data.md)

## Was ein Pine-Skript auf den Chart zeichnet
Ein Indikator gibt oft mehr aus als seine Plot-Serie. Vier Lesetools holen die
gezeichneten Objekte über die Objekt-API — echte Floats, locale-frei, kein
Anzeigetext:

- `tv_data_get_pine_lines` — horizontale Preis-Levels aus `line.new()`
- `tv_data_get_pine_boxes` — Preiszonen aus `box.new()` als `{high, low}`
- `tv_data_get_pine_labels` — Text-Label aus `label.new()` mit Preis
  (`max_labels` kappt, Vorgabe 50)
- `tv_data_get_pine_tables` — Tabelleninhalte aus `table.new()`/`table.cell()`

Alle vier nehmen optional `indicator_id`; ohne Angabe liefern sie **alle**
Studies mit Grafiken als Liste `indicators`, kein Fehlschlag. Eine nicht
auffindbare ID ergibt `study_not_found`. Und wie überall:
eine ausgeblendete Study liefert **leere Listen, keinen Fehler**.

Ihr Standard-Set ist bereits schlank: `visible` bleibt bei allen vieren immer
dabei (sonst ist eine leere Liste nicht von einem Fehler zu unterscheiden).
Nur bei `tv_data_get_pine_labels` fehlt ohne Angabe `showing` (redundant zur
Länge von `labels`) — erst mit `fields`.
## Backtest lesen
`tv_data_get_strategy_results` (Kennzahlen), `tv_data_get_strategy_trades` (max. 20, mit
`truncated`/`total_trades`), `tv_data_get_strategy_equity_curve` (aus den Trades rekonstruiert
— eine bar-diskrete Equity-Zeitreihe gibt es in der API nicht, die `note` im
Ergebnis sagt das).

Alle drei **blenden eine ausgeblendete Strategie ein und öffnen das
Strategy-Tester-Panel**. Das steht in `side_effects` und der Nutzer sieht es —
sag es ihm.

**Alle drei liefern ohne Angabe deutlich weniger als früher** (gemessen:
`tv_data_get_strategy_results` allein 46.213 Zeichen je Aufruf, 79 % davon
Orders und Margin-Verlauf):

- `tv_data_get_strategy_results` — Standard: `indicator_id`, `description`,
  `currency`, `performance`. Erst mit `fields`: `filled_orders`,
  `margin_usage`, die beiden `buy_hold`-Serien, `first_trade_index`.
- `tv_data_get_strategy_trades` — Standard: `indicator_id`, `total_trades`,
  `truncated`, `trades` (als Ganzes — keine Feldauswahl innerhalb eines
  einzelnen Trades).
- `tv_data_get_strategy_equity_curve` — Standard: `indicator_id`,
  `equity_curve`, `point_count`. `note` (Herkunftshinweis zur Kurve) erst mit
  `fields`, `unhidden_strategies`/`panel_opened` (Diagnose) mit
  `["+diagnose"]`.

Bei allen drei bleiben `unhidden_strategies`/`panel_opened` bei tatsächlichem
Eintreten trotzdem immer in `side_effects` — das Abwählen über `fields`
verschluckt die Nebenwirkung selbst nicht, nur ihre Detailfelder in `data`.


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
