Alle Werkzeuge dieser Gruppe: [`tools/ui.md`](tools/ui.md)

## Panels auf- und zumachen
`tv_ui_open_panel` und `tv_ui_close_panel` bedienen fünf Panels: `pine-editor`,
`watchlist`, `alerts`, `strategy-tester`, `trading`. Beide messen den
tatsächlichen Zustand zurück, statt Erfolg zu behaupten — war das Panel schon
offen bzw. schon zu, ist es ein gemeldeter No-op. `tv_ui_close_panel(panel="trading")`
sagt bei gemessen offenem Handelspanel ehrlich `trading_panel_close_not_built` ab,
statt so zu tun, als wäre nichts zu tun gewesen.

Die Fachtools öffnen, was sie brauchen, von selbst (die Backtest-Tools den
Strategy Tester, die Alarm-Tools das Alarm-Panel). Diese beiden sind für den
Fall, dass der Nutzer ausdrücklich etwas sehen — oder wieder loswerden — will.

**Nur nachsehen: `tv_ui_get_panel_state`.** Das lesende Gegenstück — es meldet
für alle fünf Panels, ob sie offen sind, ohne irgendetwas zu verändern. Ohne
dieses Tool müsstest du ein schreibendes aufrufen, nur um den Zustand zu
erfahren. Zwei Zusatzangaben: `active_page` sagt, welche Seite die rechte Leiste
zeigt, und beim Strategy Tester sagt `available`, ob überhaupt ein Report auf dem
Chart liegt — ohne einen gibt es nichts zu öffnen.

**Fällt ein Messweg aus, ist das Ergebnis `ok:false`** und das betroffene Panel
steht unter `unmeasured`. Eine Teilmessung wird nicht als Erfolg gemeldet: lies
`unmeasured`, statt die fehlende Angabe als „zu" zu deuten.
## Die Oberfläche direkt anklicken

Zwei Werkzeuge für das, was kein Fachtool abdeckt. **Beide sind der letzte
Griff**, nicht der erste: gibt es ein Fachtool für den Vorgang, nimm das — es
prüft seine Wirkung, diese beiden nicht.

- **`tv_ui_click_element`** klickt ein Bedienelement über einen CSS-Selektor.
  **Adressiere über `data-name`** (`[data-name="base"]`), nie über sichtbaren
  Text — TradingViews `data-name`-System ist sprachunabhängig, textbasierte
  Selektoren brechen auf deutscher Oberfläche.
  `method="mouse"` (Vorgabe) setzt einen echten Mausklick auf die Elementmitte
  und misst **vorher**, dass dort auch wirklich dieses Element liegt: ist es
  verdeckt (`element_covered`) oder aus dem Sichtbereich gescrollt
  (`element_out_of_viewport`), sagt das Tool ab, statt einen Klick ins Blaue zu
  melden. `method="dom"` löst stattdessen ein synthetisches `element.click()` aus
   — erreicht auch verdeckte Elemente, wird aber von manchen TradingView-Knöpfen
  nachweislich ignoriert. Liefert ohne Angabe `selector`, `method`, `target`
  und bei `method="mouse"` zusätzlich `x`/`y` (Nachweis der getroffenen
  Stelle); `rect`/`viewport` (die Messung vor dem Klick) sind Diagnose und
  kommen erst mit `["+diagnose"]`. Eine Fehlerantwort (`element_covered` &
  Co.) kommt immer vollständig, `covered_by`/`detail` eingeschlossen.
- **`tv_ui_click_at_position`** klickt auf eine Koordinate (`x`/`y` in
  CSS-Pixeln, Ursprung links oben). Der **einzige Weg auf die Chartfläche
  selbst** — die ist ein Canvas und hat keine anklickbaren Elemente. Für alles
  mit einem Element dahinter ist `tv_ui_click_element` der stabilere Weg: er
  bricht nicht, wenn sich das Layout verschiebt.

**Die Grenze, die für beide gilt: sie messen nicht, ob die Anwendung reagiert
hat.** Gemeldet wird, dass der Klick an der gemessenen Stelle abgesetzt wurde —
nicht, dass er gewirkt hat. **Die Wirkung mit einem lesenden Tool nachprüfen**,
sonst meldest du einen Erfolg, den du nicht kennst.

Und sei dir im Klaren, was du auslöst: die Folge hängt am getroffenen Element und
ist vom Tool **nicht eingegrenzt** — sie kann bis zu Symbol-, Timeframe- oder
Kontoänderungen reichen. Beide nehmen deshalb das Chart-Lock.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
