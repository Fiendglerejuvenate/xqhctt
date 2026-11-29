---
name: ds-tv-mcp
description: TradingView über die tv-Tools steuern — Charts, Indikatoren, Pine-Skripte, Backtests, Balkenwiedergabe, Alarme, Beobachtungslisten, Zeichnungen und Bildschirmfotos der Chartseite. Aufrufen, sobald eine Aufgabe einen Chart, ein Symbol, einen Indikator, ein Pine-Skript, einen Backtest, eine Wiedergabe vergangener Kerzen, einen Alarm oder eine Watchlist betrifft — auch beiläufig formuliert ("zeig mir BTC auf 4h", "schreib mir eine Strategie", "was sagt der Backtest", "spiel den Chart ab dem 5. Januar ab", "setz einen Alarm bei 70k", "mach mal ein Bild vom Chart", "wie sieht das gerade aus"). Nicht aufrufen für allgemeine Marktfragen ohne Chart-Bezug. Auch für die Frage, ob es für etwas schon ein Werkzeug gibt, und für das Aufnehmen einer Auffälligkeit in die Aufgabenliste der Suite.
---

# TradingView steuern

Die `tv_*`-Tools bedienen eine **laufende TradingView-Seite** in einem sichtbaren
Browserfenster — kein API-Client, kein Scraper. Was das Tool tut, sieht der
Nutzer live auf seinem Bildschirm, und er kann jederzeit selbst eingreifen.

Daraus folgt alles Weitere: du arbeitest auf **fremdem Eigentum**. Die Layouts,
Skripte, Alarme und Listen gehören dem Nutzer und sind echt, nicht Testkulisse.

Die vollständige Toolliste mit allen Parametern und Nebenwirkungen steht in
den Tool-Dateien unter [`references/tools/`](references/tools/) — welche zu
welcher Aufgabe gehört, nennt die Domänenliste weiter unten; dort nachsehen,
statt Parameter zu raten.

**Zu den Namen:** hier und in der Referenz stehen die Tools unter ihrem eigenen
Namen (`tv_chart_get_state`). Erreichst du sie über einen MCP-Server, trägt der
echte Toolname zusätzlich dessen Präfix — bei einem Server namens `tv` also
`mcp__tv__tv_chart_get_state`. Findest du ein Tool unter dem nackten Namen
nicht, ist das der Grund; über die CLI heißt es dagegen genau so, wie es hier
steht. Über die CLI gilt der Variablensatz der `.env`; ist dort `TV_TARGET`
gesetzt, braucht produktive Arbeit `--tv-target prod`.

## Immer zuerst: `tv_system_ensure_chart_session_ready`

Ein Aufruf, der den benutzbaren Zustand herstellt: prüft den Debug-Port, startet
den Browser wenn nötig, stellt eine Chartseite her und wartet auf die
TradingView-API. Ohne ihn läuft der erste echte Aufruf gegen einen Browser, der
nicht steht.

Vier Antworten, die du unterscheiden musst:

- **`ok: true`** — los geht's.
- **`status: "login_required"`** — das Profil ist abgemeldet. **Das kann kein
  Tool übernehmen.** Den Nutzer bitten, sich im offenen Fenster anzumelden, dann
  erneut aufrufen. Nicht umgehen, nicht wiederholen.
- **`status: "not_ready"`** — der Browser steht, die Chart-API nicht. Die Seite
  war im Zeitfenster nicht fertig; noch einmal aufrufen, statt einen echten
  Aufruf dagegen zu fahren.
- **eine `warnings`-Zeile zur Chart-URL** — es ist eine andere Seite offen als
  konfiguriert. Eine offene Chartseite wird nie ersetzt. Die Warnung nennt nur
  nackte Slugs; **welches Layout das ist, sagt dir `tv_chart_get_state`** (siehe
  gleich).

Danach ist `tv_chart_get_state` der Einstieg in jede Analyse: Symbol, Timeframe,
Chart-Typ und alle Indikatoren mit Entity-ID und `visible`-Flag.

**Und `layout` — lies es, bevor du irgendetwas veränderst.** Das Feld nennt das
gerade geladene Layout mit `id`, `name` und `url`, feldgleich mit
`tv_layout_list`. Es ist die einzige Antwort auf „arbeite ich auf dem Layout, das
der Nutzer meint" — der Chart selbst verrät es sonst nirgends, und **jedes
schreibende Tool meldet fröhlich `ok: true`, während es das falsche Layout des
Nutzers umbaut.**

Passt es nicht, brauchst du **zwei** Schritte: `tv_layout_list` liefert alle
gespeicherten Layouts (`id`/`name`/`url`) — dort das gemeinte heraussuchen —, und
`tv_layout_switch` wechselt dorthin. `tv_chart_get_state` allein reicht dafür
nicht: es nennt nur das *geladene* Layout, nicht die Auswahl.

`layout: null` heißt: der Chart hängt an keinem gespeicherten Layout. Dann gibt
es nichts zu verwechseln — aber auch nichts, wohin gespeichert würde.

Zwei Werkzeuge daneben, die du selten brauchst: `tv_system_get_health` sagt rein
passiv, ob Browser, Debug-Port und TradingView-API stehen — es startet nichts und
ist der richtige Griff, wenn du nur nachsehen willst, ohne etwas herzustellen.
`tv_system_launch_browser` startet den Browser allein, ohne Chartseite und ohne
auf die API zu warten. Für den Normalfall bleibt `tv_system_ensure_chart_session_ready`
der eine Aufruf.

## Der Ergebnis-Kontrakt

Jedes Tool liefert dieselben Felder:

| Feld | Bedeutung |
|---|---|
| `ok` | Ziel erreicht — oder nicht |
| `status` | maschinenlesbarer Grund (`login_required`, `no_depth_data`, `ambiguous_study`, …) |
| `data` | die Fachdaten |
| `warnings` | Auffälligkeiten, die den Erfolg nicht verhindern |
| `side_effects` | **was tatsächlich verändert wurde** |

**Ein Scheitern ist ein Ergebnis, keine Ausnahme.** `ok:false` mit `status` ist
die normale Art, dir etwas mitzuteilen — lies den `status`, statt es erneut zu
versuchen.

**`side_effects` gehörst du dem Nutzer weiter.** Wenn ein Lesetool eine
ausgeblendete Strategie eingeblendet oder ein Panel geöffnet hat, steht es dort.
Sag es ihm; er sieht die Veränderung auf seinem Bildschirm.

## Die Feldauswahl `fields`

Manche Tools liefern nicht mehr alles, was sie wissen — sondern ein
**Standard-Set**. Was darüber hinausgeht, holst du dir über `fields`:

| `fields` | Ergebnis |
|---|---|
| weglassen | das Standard-Set |
| `["+modified"]` | Standard-Set **plus** dieses Feld |
| `["+diagnose"]` | Standard-Set plus alle Diagnosefelder des Tools |
| `["id", "url"]` | genau diese Felder |
| `["alles"]` | wirklich alles, Diagnose eingeschlossen |

**Additiv und explizit lassen sich nicht mischen.** `["+modified", "name"]` ist
`ok:false` mit `status: fields_mixed_form` — entscheide dich für eine der beiden
Formen. `"alles"` steht ebenfalls allein.

**Ein unbekannter Feldname ist `ok:false`** (`status: unknown_field`). Die
Antwort nennt in `data.known_fields`, was das Tool hergibt; der Chart wird dabei
nicht angefasst.

**Diagnosefelder** beschreiben den Vorgang, nicht den Gegenstand: Wartezeiten,
Poll-Verläufe, was das Tool tun musste, um lesen zu können. Hat ein Tool keine,
liefert `+diagnose` das Standard-Set und sagt es in `warnings` — das ist kein
Fehlschlag.

**Eine Fehlerantwort kennt keine Feldauswahl.** `ok:false` kommt immer
vollständig, mit `detail` und allem übrigen.

**Fehlt dir im Standard-Set ein Feld, das dort hingehört, melde es** —
`tv_dev_add_todo(art="erweiterung", …)` mit Toolname und Feldname, und **nenn den
Eintrag im Chat**. Den Aufruf still ein zweites Mal mit `+feld` zu fahren, kostet
den nächsten Nutzer denselben Umweg noch einmal.

## Regeln, an denen sonst falsche Diagnosen entstehen

**Bei „geht das überhaupt" oder „wo ist das" ist `tv_ui_capture_screenshot` die
erste Handlung, nicht die letzte.** Mehrere sondierende Aufrufe, die alle ins
Leere laufen, beweisen nicht, dass etwas fehlt — sie können genauso gut
bedeuten, dass die Antwort auf der sichtbaren Seite liegt und nicht in der
API. Ein Bild (ganze Seite oder ein Ausschnitt über `selector`) klärt das in
einem Zug, statt aus mehreren fehlgeschlagenen Aufrufen einen falschen Schluss
zu ziehen.

**Ein ausgeblendeter Indikator liefert leer — das ist kein Fehler.** `visible:
false` in `tv_chart_get_state` heißt: die Datentools geben `values: null`
zurück. Vorher einblenden mit `tv_indicator_chart_set_visibility` oder es dem
Nutzer sagen. Niemals als Defekt melden.

**Läuft die Balkenwiedergabe, lesen alle Datentools die Vergangenheit.** Steht
die Wiedergabe auf einem Punkt der Vergangenheit, endet die Bar-Reihe dort —
`tv_data_get_ohlcv`, `tv_data_get_indicator_values` und die
Strategie-Tester-Tools liefern dann Vergangenheitswerte, **ohne dass am Aufruf
etwas anders aussieht**. `tv_chart_get_state` meldet es als `replay_active` mit
`replay_date`. Passt ein Ergebnis nicht zu dem, was der Nutzer beschreibt, sieh
zuerst hier nach — Einzelheiten in `references/replay.md`.

**Pine-Warnungen sind keine Fehler.** `tv_pine_get_compile_errors` filtert bereits nach
`severity`: maßgeblich ist `has_errors`. In `warnings` steht regelmäßig die
Veraltet-Warnung zu Pine v5 — **jedes** fehlerfreie v5-Skript trägt sie. Meldest
du sie als Fehler, jagst du den Nutzer hinter einem Phantom her.

**Der Quelltext eines fremden Chart-Skripts hat einen eigenen Weg.**
`tv_pine_get_script_source` und `tv_pine_open_script_in_editor` sehen nur die
eigene Bibliothek; ein fremdes Chart-Skript (`pineId` beginnt mit `PUB;`)
findet keines von beiden. Liegt es im Chart, liest
`tv_pine_open_chart_indicator_source` seinen Quelltext über die Entity-ID aus
`tv_chart_get_state` — über das Quellcode-Icon der Legendenzeile. Zwei
Vorbehalte dazu: Bei einem eingebauten Indikator und bei einem **geschützt**
veröffentlichten Skript gibt es dieses Icon nicht (`ok:false`,
`source_button_not_available`); dann ist der Quelltext nicht zu haben, und ein
zweiter Versuch lohnt nicht. Und der Aufruf **bindet die Editor-Session an das
gelesene Skript und ersetzt den Editor-Inhalt**: ein ungespeicherter Entwurf
einer ungebundenen Session geht dabei verloren und kommt als `discarded_draft`
zurück, bei einem gebundenen Skript bricht das Tool vorher ab
(`unsaved_changes_in_editor`). Willst du danach an einem eigenen Skript
weiterarbeiten, binde die Session erst wieder, bevor du speicherst.

**Es gibt einen Chart, nicht zwei.** Alle Zugriffe laufen serialisiert. Rufe
Tools, die Symbol oder Timeframe wechseln, **nacheinander** auf, nie parallel —
sonst arbeiten sie gegeneinander. Ist das Schloss belegt, kommt `status:
"chart_locked"` zurück; dann wartest du, statt es zu erzwingen.

**Zahlen kommen aus den Rohobjekten, nicht aus der Anzeige.** Alle Datentools
liefern echte Floats, unabhängig von der Sprache der Oberfläche. Die einzige
Ausnahme ist `tv_data_get_market_depth`: dort gibt es keine Objekt-API, die Felder heißen
`*_display` und enthalten gerenderte Anzeigestrings (`"62.609,80"`). **Nicht
damit rechnen.** Es liefert ohne Angabe `bids`/`asks`; `open_attempted`
(Diagnose — ob das Orderbuch-Panel extra geöffnet werden musste) kommt erst
mit `["+diagnose"]`.

**Entity-IDs gelten nur für die laufende Sitzung.** Die IDs aus
`tv_chart_get_state` oder `tv_draw_list_drawings` sind keine dauerhaften Bezeichner —
nach einem Tab-Neuaufbau oder Layout-Wechsel frisch holen.

**Nichts speichert von selbst — mit einer gemessenen Ausnahme.** Was bleiben
soll, muss ausdrücklich gespeichert werden — Zeichnungen und Chart-Zustand über
`tv_layout_save`, Skripte über `tv_pine_save`. Eine Zeichnung ohne Speichern
überlebt keinen Tab-Neuaufbau.

**Die Ausnahme ist `tv_pine_compile_and_add_to_chart`.** Ist die Editor-Session
an ein gespeichertes Skript gebunden, schreibt TradingViews eigener „Dem Chart
hinzufügen"-Knopf den Editor-Inhalt dabei in die Cloud und **überschreibt den
gespeicherten Stand** — auch einen fehlerhaften (gemessen 21.08.2026). Das ist
Plattformverhalten und nicht abstellbar; das Tool misst es und sagt es in
`cloud_saved` plus einer Warnung. Wer nur ausprobieren will, ohne den
gespeicherten Stand zu verlieren, kompiliert aus einer **ungebundenen** Session
(`tv_pine_create_editor_template`) oder legt vorher eine Kopie an.

Daraus folgt für `tv_pine_save`: `status: already_saved` heißt „dein Stand liegt
in der Cloud, es gab nichts zu tun" — meist, weil das Kompilieren ihn schon
mitgenommen hat. Das ist ein Erfolg, kein Fehlschlag; nicht erneut speichern.

**Und das Speichern gehört zum Auftrag, nicht in eine Rückfrage danach.**
Hat der Nutzer eine Änderung verlangt — an einer Study-Einstellung, am Symbol,
am Zeitrahmen, an einer Zeichnung oder am Skript —, dann sicherst du sie, ohne
zu fragen. Eine geänderte Strategie ohne gespeichertes Layout ist nur halb
angekommen: die Einstellung liegt im offenen Chart und ist beim nächsten
Neuladen weg. Ändert sich das Skript, ist **beides** fällig, `tv_pine_save`
**und** `tv_layout_save` des Layouts, auf dem die Strategie liegt (Ansage des
Nutzers).

Gespeichert wird in das Layout, an dem der Chart hängt — vorher
`tv_chart_get_state` lesen und den `identifier` mitgeben, damit nicht ein
fremdes Layout beschrieben wird.

**Die Grenze bleibt beim Anlegen.** Ein *neues* Cloud-Objekt — Layout, Kopie,
Skript — wird weiterhin vorgelegt statt angelegt: löschen lässt es sich über die
Tools nicht. Umbenennen geht inzwischen (`tv_layout_rename`,
`tv_pine_rename_editor_name`), das Anlegen bleibt trotzdem deine Ansage. Das
Sichern einer beauftragten Änderung ist kein solcher Fall.

**Destruktive Tools verlangen `confirm=True`.** `tv_draw_remove_all_drawings`,
`tv_watchlist_remove_all_symbols`, `tv_watchlist_delete_entire_list`,
`tv_pine_delete_script`. Ohne die Bestätigung passiert
nichts. Setze sie nur, wenn der Nutzer genau das verlangt hat — es gibt keinen
Papierkorb.

## Die häufigen Wege

- **Pine-Skript erstellen oder ändern, dazu ein Layout** → `references/aufgabe_pine_layout.md`
- **Indikator hinzufügen und auslesen** → `references/indicator.md`
- **Chart ansehen (Symbol, Timeframe, Kerzen)** → `references/chart.md`
- **Balkenwiedergabe** → `references/replay.md`

## Domänen

Je Zeile die Gruppe, ihre Ablauf-Datei (falls vorhanden) und ihre Tool-Datei —
beide Verweise gehen direkt von hier aus, ohne Umweg über die jeweils andere.

- Alarme → `references/alert.md` (Ablauf) + `references/tools/alert.md` (alle Tools)
- Chart → `references/chart.md` (Ablauf) + `references/tools/chart.md` (alle Tools)
- Daten (Pine-Zeichnungen, Backtest) → `references/data.md` (Ablauf) + `references/tools/data.md` (alle Tools)
- Entwicklung → `references/tools/dev.md` (alle Tools)
- Werkzeug-Übersicht, gebaut und geplant → `references/tool-index.md`
- Zeichnen → `references/draw.md` (Ablauf) + `references/tools/draw.md` (alle Tools)
- Indikatoren → `references/indicator.md` (Ablauf) + `references/tools/indicator.md` (alle Tools)
- Layouts und Tabs → `references/layout.md` (Ablauf) + `references/tools/layout.md` (alle Tools)
- Mehrere Chart-Felder → `references/multichart.md` (Ablauf) + `references/tools/multichart.md` (alle Tools)
- Pine-Skripte → `references/aufgabe_pine_layout.md` (Ablauf) + `references/tools/pine.md` (alle Tools)
- Balkenwiedergabe → `references/replay.md` (Ablauf) + `references/tools/replay.md` (alle Tools)
- Symbolsuche → `references/tools/symbol.md` (alle Tools)
- Kontostand → `references/system.md` (Ablauf) + `references/tools/system.md` (alle Tools)
- Tabs → `references/tools/tab.md` (alle Tools)
- Oberfläche und Panels → `references/ui.md` (Ablauf) + `references/tools/ui.md` (alle Tools)
- Beobachtungslisten → `references/watchlist.md` (Ablauf) + `references/tools/watchlist.md` (alle Tools)

## Wenn kein Befehl passt

Steht in der Ablauf-Datei kein passender Befehl: erst in `references/tool-index.md`
nachsehen — sie führt jedes Werkzeug mit Gruppe, Status und Zweck, auch die
geplanten —, dann bei Treffer die passende Tool-Datei aus `references/tools/` holen.
Bringt beides nichts, nachfragen statt improvisieren.

## Wenn ein Werkzeug fehlt oder klemmt

Läuft dir beim Arbeiten etwas auf — etwas geht nicht wie erwartet, ein Werkzeug
fehlt, oder ein vorhandenes müsste mehr können —, dann trag es ein. **Auch
mitten in einem laufenden Auftrag, ohne dafür zu unterbrechen und ohne zu
fragen.** Die Meldung ist der Zweck des Werkzeugs; eine Auffälligkeit, die nur
in deiner Antwort steht, ist morgen weg.

`tv_dev_add_todo(titel=…, beschreibung=…, art=…, herkunft=…)`

| `art` | wofür |
|---|---|
| `stoerung` (Vorgabe) | geht nicht wie erwartet |
| `fehlt` | es gibt kein Werkzeug dafür |
| `erweiterung` | ein vorhandenes müsste mehr können |

`herkunft` ist das Projekt, in dem du arbeitest — ohne das ist später nicht
feststellbar, wo es gefehlt hat. Das Datum setzt das Werkzeug.

**Bei `art="fehlt"` erst nachsehen:** `references/tool-index.md` führt auch die
*geplanten* Tools — „geplant" ist eine andere Antwort als „gibt es nicht". Such
dort nach mehr als einem Wort, bevor du einen Mangel daraus machst.

**Am Ende deiner Arbeit nennst du jeden Eintrag, den du gemacht hast** — Titel
und Art, in einer Zeile je Eintrag. Der Nutzer sieht die Liste sonst
erst, wenn er von sich aus hineinschaut.

Das Werkzeug hängt nur an: es sortiert nicht ein, erkennt keine Doppelung und
ersetzt nichts. Das Redigieren bleibt Handarbeit.

## Was du nicht tust

- **Nichts ungefragt anlegen.** Ein neues Layout, eine Kopie, ein neues Skript
  entsteht auf seine Ansage, nicht auf deine Einschätzung. **Eine beauftragte
  Änderung dagegen speicherst du** — siehe „Nichts speichert von selbst" oben.
- **Nicht auf einem Layout arbeiten, das der Nutzer nicht genannt hat.** Im
  Zweifel `tv_layout_list` zeigen und fragen.
- **Keinen Erfolg melden, den du nicht zurückgelesen hast.** Die Tools
  verifizieren selbst und sagen es im Ergebnis — gib das weiter, statt es zu
  glätten.
- **Nicht parallel auf den Chart zugreifen.**
- **`ok:false` nicht als Panne behandeln.** Der `status` ist die Antwort. Lies
  ihn, erkläre ihn dem Nutzer und handle danach.


---

📡 Signals: [free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
