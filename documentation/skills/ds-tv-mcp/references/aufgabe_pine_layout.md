Alle Werkzeuge dieser Gruppe: [`tools/pine.md`](tools/pine.md) und [`tools/layout.md`](tools/layout.md)

## Ein eigenes Layout je Strategie und Version

> Das Namensschema in diesem Abschnitt ist die Konvention des Autors. Wer den
> Skill übernimmt, setzt hier seine eigene ein — die Tools geben keines vor.

**Ein neues Skript bekommt sein eigenes Layout — aber du legst es nicht
ungefragt an, du fragst.**

Sobald der Nutzer eine neue Strategie oder einen neuen Indikator beginnt, ist
die erste Frage: *„Soll ich dafür ein Layout anlegen?"* Sagt er ja, legst du es
mit `tv_layout_new_and_activate` an, **benannt wie das Skript, mit dem Präfix
`yai_` davor**. Dann ist ohne Nachsehen klar, was darin liegt.

```
Strategie   <slug>_str_<n>        trend_volatility_bands_001_str_1
Indikator   <slug>_inc_<n>        trend_volatility_bands_001_inc_1
Layout      yai_<slug>_<n>        yai_trend_volatility_bands_001_1
```

Der Slug ist `<mechanik>-<baustein>-<nnn>`, in TradingView mit Unterstrichen.
Kein Kürzel `_dws`, kein `shorttitle`, die Nummer ohne `v`. Strategie und
Indikator zählen getrennt; **das Layout trägt die Nummer der Strategie** und
kein Typ-Segment, weil es nur eine tragen kann.

**Das Präfix gehört ans Layout, nicht ans Skript.** `yai_` sagt aus, dass dieses
Layout **von der KI angelegt** wurde — der Nutzer unterscheidet daran seine
eigenen Layouts von den im Auftrag entstandenen. Es ist kein Bestandteil des
Strategienamens: weder der Editor-Name noch der `strategy()`-Titel tragen es.

Maßgeblich ist die Namenskonvention des Nutzers — dieser Skill wiederholt das
Schema nur, er setzt es nicht. Seine Bau-Vorgaben für Strategien (Kapital,
Kosten, Bausteine) sind eine eigene Sache und regeln nicht die Namen.

Danach erst der Ablauf unten — das Skript entsteht **in** diesem Layout, nicht
in irgendeinem, das gerade offen war.

**Jede Iteration bekommt ihr eigenes Layout.** `yai_<slug>_1` und
`yai_<slug>_2` liegen nebeneinander, jede in ihrem eigenen — nur so lassen
sie sich vergleichen, und das ist der Sinn der Iteration.

**Was eine neue Version ist, entscheidet ausschließlich der Nutzer.** Das ist
die Regel, an der du dich sonst vergreifst:

- Er probiert drei, fünf, sieben Sachen an einem Stand aus — **das ist keine
  neue Version.** Es wird weiter an derselben gearbeitet, kein neues Skript,
  kein neues Layout.
- Erst wenn er sagt „mit diesem Stand arbeiten wir weiter" oder „macht daraus
  eine neue Version", entsteht eine — dann `tv_pine_create_copy_from_script`
  für das Skript und ein neues Layout dazu.

Leg **nie** von dir aus eine Version an, weil sich viel geändert hat oder ein
Ergebnis gut aussieht. Der Versionssprung ist seine Entscheidung, nicht dein
Aufräumen.

## Pine-Skript neu schreiben

**Gespeichert wird, BEVOR das Skript auf den Chart geht.**

```
tv_pine_lint_source_text_offline    (ohne Browser, ohne Nebenwirkung)
tv_pine_create_editor_template      (macht die Session ungebunden)
tv_pine_set_editor_source
tv_pine_save mit name               <- VOR dem Kompilieren
tv_pine_compile_and_add_to_chart
tv_pine_get_compile_errors
   bei Fehlern: set_editor_source → save → compile erneut
tv_ui_close_panel(panel="pine-editor")   <- wenn das Skript fertig ist
```

**Warum nicht andersherum.** Kompilierst du zuerst, liegt das Skript sichtbar auf
dem Chart, ist aber nie gespeichert. Genau dann gilt die Editor-Session als
**gebunden** (an den eigenen Entwurf) und trägt zugleich **ungespeicherte
Änderungen**. Die Reihenfolge oben vermeidet den Zustand — halte dich daran, sie
kostet nichts.

**Landest du trotzdem darin, gibt es zwei Auswege:**

- **Entwurf behalten** → `tv_pine_save` mit einem Namen. Steht hinter der
  Bindung kein gespeichertes Skript, legt es regulär neu an, statt mit
  `bound_to_different_script` abzubrechen.
- **Entwurf wegwerfen** → `tv_pine_create_editor_template`. Es beantwortet
  TradingViews Rückfrage mit „Nicht speichern" und gibt den verworfenen Text als
  `discarded_draft` zurück.

Beide messen an der Skriptliste, ob wirklich nur ein Entwurf dahinter steht.
**Der Überschreibschutz bleibt unangetastet:** hängt die Session an einem
*gespeicherten* Skript, brechen beide weiterhin ab — und ebenso, wenn sich die
Liste nicht lesen lässt. Nicht gemessen heißt nicht „ungefährlich".

Ein neuer Tab hilft in keinem Fall: die Bindung hängt am Konto, nicht am Reiter.

Zusätzlich entsteht bei der falschen Reihenfolge ein Skript namens
**`Unbenanntes Skript`** in der Bibliothek — TradingView führt `name`
(Editor-Kopf) und `title` getrennt, und Strg+S schreibt nur `title` fort. Was
in `title` steht, ist nicht verlässlich der Code-Name; die Tools schlagen ihn
deshalb über die Bibliothek nach.

**Der Name kommt aus dem Skript.** Übergib als `name` den **Code-Namen** aus dem
`strategy("…")`/`indicator("…")`-Aufruf. Dann fallen Editor-Name und Code-Name
von vornherein zusammen, es gibt keine zweite Namensquelle und nichts
abzugleichen. Beim Speichern einer ungebundenen Session öffnet TradingView den
Namensdialog und setzt beide Felder gleich (`status: saved_new`).

`tv_pine_lint_source_text_offline` prüft einen Quelltext **ohne** Browser und ohne
Nebenwirkung — deshalb steht es ganz vorn, noch bevor du den Editor anfasst. Es
fängt die groben Fälle ab, sodass selten ein nicht kompilierendes Skript
gespeichert wird. Passiert es doch, ist das folgenlos; eine gesperrte Session
blockiert dagegen den ganzen Vorgang.

**`tv_pine_save` wartet jetzt auf die Bestätigung, statt einmal zu früh
hinzusehen.** Bestätigt TradingView das Speichern nicht sofort, ist das
trotzdem ein Erfolg: `ok:true` mit `confirmed_after_seconds`, der rohen
Zeitreihe `observe_timeline` und einer Warnung, die die Dauer nennt.
`not_confirmed_saved` kommt nur noch, wenn die Bestätigung über das **ganze**
Fenster ausbleibt.

Wer ein `not_confirmed_saved` sieht, hat einen echten Befund vor sich, keinen
Messfehler.

**Beim Aktualisieren eines gebundenen Skripts entscheidet der Cloud-Stand, nicht
der Speichern-Knopf.** `tv_pine_save` liest Version und Änderungszeitpunkt des
Zielskripts **vor** dem Speichern und pollt danach, bis sie sich ändern. Grund:
Der Merker am Speichern-Knopf sagt nur, ob gerade ungespeicherte Änderungen
anliegen — er unterscheidet „gerade gespeichert" nicht von „war schon vorher
gespeichert".

Zwei Folgen für dich:

- **`saved_updated` heißt jetzt, dass sich in der Bibliothek Version oder
  Änderungszeitpunkt geändert haben** — nicht, dass eine Zählung gestiegen ist.
  Bleibt beides über das ganze Fenster stehen, lautet der Status
  `not_confirmed_saved_direct` und die Zeitreihe liegt bei — das ist dann ein
  echter Befund, kein Messfehler. Nebenpfad: erscheint entgegen der Erwartung
  doch ein Namensdialog, belegt das Tool den Erfolg am DOM-Merker statt an der
  Bibliothek.
- **`revision_check_failed` bedeutet: es wurde nichts gedrückt.** Zwei
  Auslöser: das gebundene Skript trägt keine `script_id`, oder die Skriptliste
  war nicht abrufbar. In beiden Fällen bricht das Tool **vor** dem Tastendruck
  ab, statt einen Erfolg zu melden, den es nicht belegen kann. `detail` nennt
  den Fall — bei unlesbarer Liste hilft ein erneuter Aufruf, bei fehlender
  `script_id` nicht: dann hängt die Session an keinem belastbaren Ziel.

**Große Quelltexte gehen über die CLI nur als Datei.** Windows begrenzt die
Kommandozeile auf rund 32.767 Zeichen; ein längeres Skript bricht mit
„Invalid argument" ab, **bevor irgendetwas passiert** — der Fehlertext nennt
die Ursache nicht und sieht aus wie ein kaputter Aufruf. `tv_pine_set_editor_source`
und `tv_pine_lint_source_text_offline` nehmen deshalb auf der CLI wahlweise
`--source-file <pfad>` statt `--source`; die Datei wird als UTF-8 gelesen.
Beide Formen zusammen sind ein Fehler. Über MCP gibt es die Grenze nicht — dort
bleibt `source` wie bisher.

`tv_pine_set_editor_source` liefert ohne Angabe nur `length`/`line_count` —
den gerade gesendeten Quelltext (`source`) liest ohnehin niemand zurück, der
ihn nicht kennt; erst mit `["+source"]`/`["alles"]` kommt er zurück.

`tv_pine_compile_and_add_to_chart` liefert ohne Angabe `clicked`,
`chart_effect`, `added_indicator_ids`, `updated_indicator_ids`, `has_errors`,
`error_count`, `warning_count`, `errors` — Fehler bleiben also immer sichtbar.
Der Volltext der Warnungen (`warnings`) und `detail` (Diagnose, nur im
Nebenpfad "Marker nach erfolgreichem Kompilieren unlesbar") kommen erst mit
`fields`.

`tv_pine_save` liefert ohne Angabe `name`, `saved`, `editor_name`, `code_name`
— das entscheidende Erfolgssignal `saved` ist also immer da. `observe_timeline`
(die rohe Zeitreihe der Bestätigungs-Pollung), `confirmed_after_seconds`,
`version` (die Cloud-Version, an der der direkte Pfad seinen Erfolg belegt) und
`title_button_text` sind Diagnose und kommen erst mit `["+diagnose"]`.

**Der Rat gilt für die übrige Gruppe weiter:** ein zu früher Blick ist von
„nicht eingetreten" nicht zu unterscheiden. Wo ein Tool dieser Gruppe einen
Zustand als nicht eingetreten meldet, ohne eine Zeitreihe mitzuliefern, lieber
**messen** statt glauben — `tv_pine_list_scripts` bzw.
`tv_system_get_object_inventory` zeigen den Bestand. Und nicht blind ein
zweites Mal schreiben.

**Wann der Editor zugeht — und wann nicht.** Die Regel in einem Satz: **er
schließt, wenn die Arbeit fertig ist, und bleibt offen, wenn der Nutzer etwas
nachsehen soll.**

| Lage | Editor |
|---|---|
| Skript fertig entwickelt, gespeichert, liegt auf dem Chart | **schließen** — `tv_ui_close_panel(panel="pine-editor")` |
| Editor-Name oder Code-Name geändert | **offen lassen** |
| Zwischendurch gespeichert, Arbeit geht weiter | **offen lassen** |

Warum schließen, wenn es fertig ist: Ein offener Editor ist **Zustand, nicht
Anblick.** Solange er steht, hängt die Session an einem Skript, und der nächste
Vorgang startet aus einer Lage, die niemand gesetzt hat.

Warum beim Umbenennen offen bleiben: Der Nutzer hat gerade einen Namen geändert
und soll am Bildschirm sehen, was jetzt dort steht. Ein zugeklappter Editor
nimmt ihm die Prüfung, die er sich mit der Änderung vorgenommen hat.

**Kein Tool macht das von selbst** (Ansage des Nutzers).
Weder `tv_pine_save` noch die Umbenenn-Tools schließen den Editor, denn keines
von ihnen kann wissen, ob es der letzte Speichervorgang war oder Runde drei von
sieben. Das entscheidest du im Ablauf, mit einem eigenen Aufruf.

**„Kompiliert" heißt nicht „läuft".** Ein sauber kompiliertes Skript kann beim
Rechnen trotzdem scheitern (Array-Zugriff außerhalb der Grenzen,
`runtime.error()`, ungültige `request.*`-Aufrufe) — die Compile-Marker sehen das
nicht, und `tv_pine_compile_and_add_to_chart` sagt dazu **nichts**. Sein
`ok: true` bedeutet „kompiliert und auf dem Chart", nicht „fehlerfrei".

Der Laufzeit-Zustand wird **nicht automatisch** mitgeprüft, weil ein
Laufzeitfehler erst entsteht, während TradingView über die Kerzen rechnet — wie
lange das dauert, hängt am Skript und ist vorher unbekannt. Eine Automatik
müsste raten, wann sie nachschaut, und ein zu früher Blick ist von „kein Fehler"
nicht zu unterscheiden.

`tv_pine_get_runtime_errors` deshalb **gezielt** aufrufen: wenn der Nutzer sagt,
das Skript funktioniere nicht, oder wenn am Indikator im Chart ein Fehlersymbol
steht. Auch dieses Ergebnis ist eine Momentaufnahme — `has_runtime_error: false`
heißt „jetzt kein Fehler eingetragen", nicht „fehlerfrei durchgelaufen".
Unmittelbar nach dem Kompilieren gefragt, kann es einen Fehler noch nicht sehen;
im Zweifel nach einem Moment erneut fragen.

Je Indikator liefert es ohne Angabe `indicator_id`, `description`, `visible`,
`has_runtime_error`, `code`, `message`, `line`, dazu `count`; `raw` (die
unverarbeitete Meldung) ist Diagnose und kommt erst mit `["+diagnose"]`.
## Ein bestehendes Skript ändern
`tv_pine_list_scripts` zeigt den Bestand mit `id`, `editor_name` und
Änderungszeit (`modified`) — ohne den Editor zu öffnen. `code_name` und
`version` kommen erst mit `fields` dazu (`code_name` ist häufig identisch mit
`editor_name`). Der richtige erste Griff, wenn der Nutzer ein Skript beim
Namen nennt und du wissen musst, ob es das so gibt.
`tv_pine_get_editor_source` liest, was gerade im Editor steht (öffnet ihn bei
Bedarf, ändert den Inhalt nicht).

**Nur lesen, ohne den Editor anzufassen:**

`tv_pine_get_script_source` holt den Quelltext eines gespeicherten Skripts
direkt aus der Cloud — unter 1 s, und es öffnet den Editor **nicht**, ersetzt
seinen Inhalt **nicht** und ändert die Bindung **nicht**. Der richtige Griff
zum Nachlesen, Vergleichen oder Sichern. Adressiert wird über den exakten
Editor-Namen **oder** den Code-Namen (Groß-/Kleinschreibung egal, nur exakter
Treffer).

Ohne Angabe liefert es `editor_name`, `code_name`, `script_id` und `source`;
`matched_by` (über welchen der beiden Namen der Treffer zustande kam) ist
Diagnose, erreichbar über `["+diagnose"]`. Mit `out_file` (absoluter Pfad,
der Prozess läuft Windows-nativ) landet der Quelltext UTF-8-kodiert in dieser
Datei — dann fällt `source` aus dem Standard-Set und `out_file`/`length` kommen
stattdessen mit; über `["+source"]` bekommst du ihn trotzdem. Der Weg für
große Skripte, die du nicht durch die Antwort schleifen willst.

Der Weg zum **Ändern** ist ein anderer, denn dafür braucht es die Bindung:
**`tv_pine_open_script_in_editor`** (dauert 5–8 s, geht über TradingViews
Öffnen-Dialog) → `tv_pine_set_editor_source` → `tv_pine_save`. Der Status
`saved_updated` bestätigt, dass das gebundene Skript aktualisiert wurde;
`saved_new` heißt, es ist ein neues entstanden.

`tv_pine_save` bricht ab, wenn die Session an ein Skript mit **anderem** Namen
gebunden ist — das ist Absicht und verhindert, dass fremde Arbeit überschrieben
wird. Nicht umgehen. Ausnahme: steht hinter der Bindung nur ein nie
gespeicherter Entwurf, legt es unter dem angegebenen Namen regulär neu an.

`tv_pine_save` **lässt den Editor offen** — mehrfaches Speichern während der
Arbeit kostet also kein erneutes Öffnen. Ist die Arbeit am Skript dagegen
abgeschlossen, machst du ihn ausdrücklich zu:
`tv_ui_close_panel(panel="pine-editor")`. Siehe die Tabelle oben, wann was
gilt — das ist eine Regel, keine Geschmacksfrage.

**Wenn der Editor klemmt: `unsaved_changes_in_editor`.** Trägt der Editor
ungespeicherte Änderungen an einem gebundenen Cloud-Skript, brechen
`tv_pine_open_script_in_editor` und `tv_pine_create_editor_template` ab —
richtig so, dort hängt echte Arbeit dran, und kein Werkzeug darf sie nebenbei
verwerfen oder speichern. **Sie prüfen dabei unterschiedlich streng:**
`tv_pine_create_editor_template` sieht in der Skriptliste nach, ob hinter der
Bindung überhaupt ein gespeichertes Skript steht, und verwirft, wenn dort nur
ein Entwurf hängt. `tv_pine_open_script_in_editor` macht diese Unterscheidung
nicht — es bricht bei gebundener Session mit ungespeicherten Änderungen immer
ab. Zwei Wege heraus:

- **Änderungen behalten** → `tv_pine_save`.
- **Änderungen wegwerfen** → den Cloud-Stand zurückschreiben:
  `tv_pine_get_script_source(name=…, out_file=…)` →
  `tv_pine_set_editor_source` mit dem Dateiinhalt (über MCP als `source`, auf
  der CLI als `--source-file <pfad>`). Damit steht wieder der gespeicherte Text
  im Editor, der Änderungs-Merker fällt weg, und die Tools greifen wieder.

**Frag den Nutzer, welchen der beiden er will** — die Änderungen sind seine.
Ist die Session dagegen **ungebunden** (ein Entwurf, kein Cloud-Skript in
Gefahr), verwerfen beide Tools ihn von selbst und geben den Text als
`discarded_draft` zurück; dort ist nichts zu entscheiden.

## Ein Skript hat zwei Namen

Das ist die Unterscheidung, die der Nutzer im Zweifel nicht kennt — **erkläre
sie, statt sie vorauszusetzen**:

- **Editor-Name** — so heißt das Skript in TradingViews **Bibliothek**, also im
  Öffnen-Dialog und in der Skriptliste. Das ist der Name, den ein `tv_pine_save`
  als Ziel meint.
- **Code-Name** — der Titel im `indicator("…")`/`strategy("…")`-Aufruf. Das ist
  der Name, den der **Chart in der Legende** zeigt.

Beide dürfen auseinanderlaufen; TradingView erlaubt das ausdrücklich, und wie
der Nutzer seine Skripte benennt, ist seine Sache. Vier Tools, je eines pro
Richtung:

| | lesen | ändern |
|---|---|---|
| **Editor-Name** (Bibliothek) | `tv_pine_get_editor_name` | `tv_pine_rename_editor_name` |
| **Code-Name** (Chart-Legende) | `tv_pine_get_code_name` | `tv_pine_rename_code_name` |

Was du dabei wissen musst:

- `tv_pine_get_editor_name` liefert `status: "unbound"`, wenn die Session an
  nichts hängt — dann legt ein Speichern ein **neues** Skript an.
- `tv_pine_rename_editor_name` schreibt **sofort** in die Cloud (es geht über
  TradingViews „Umbenennen…"), ein `tv_pine_save` ist dafür nicht nötig. Es
  stellt die Bindung selbst her, wenn die Session woanders hängt. Nicht über
  „Text laden und unter neuem Namen speichern" nachbauen — daraus entsteht ein
  **zweites** Skript.
- **Es prüft nicht, welcher Quelltext im Editor steht.** Das Ergebnisfeld
  `bound_script_code_name` kommt aus der Bibliothek und beschreibt das
  umbenannte **Skript** — es ist keine Bestätigung, dass der passende Text
  geladen ist. Wenn du vorher fremden Text in den Editor geschrieben hast,
  sieh mit `tv_pine_get_code_name` nach, bevor du speicherst.
- `tv_pine_rename_code_name` ändert nur den **Editor-Text**. Wirksam wird das
  erst mit `tv_pine_save`. Den Titel findet es in einfachen wie doppelten
  Anführungszeichen und auch als benannten Parameter `title=`; die
  Anführungszeichen-Art des Originals bleibt erhalten. **Nicht** gefunden wird
  er, wenn die Deklaration über mehrere Zeilen umgebrochen ist — dann
  `code_name_not_found` ohne Änderung, und es bleibt der Umweg über
  `tv_pine_get_editor_source` → Titelzeile ersetzen →
  `tv_pine_set_editor_source`.

**Nach jeder Änderung des Code-Namens fragst du nach**, ob der Editor-Name
mitziehen soll — der Nutzer hat gerade den Namen geändert, den der Chart zeigt,
während das Skript in der Bibliothek weiter unter dem alten steht. Sag ihm beide
Namen und lass ihn entscheiden; zieh nicht ungefragt nach, und schweig auch
nicht darüber.

**Der Editor bleibt nach einer Umbenennung offen** — in beide Richtungen. Der
Nutzer hat gerade einen Namen geändert und soll am Bildschirm sehen, was jetzt
dort steht; ein zugeklappter Editor nimmt ihm genau die Prüfung. Das ist der
Gegenfall zum fertig entwickelten Skript, das zugemacht wird (siehe die Tabelle
im Abschnitt „Pine-Skript neu schreiben").

**Eine Iteration anlegen:** `tv_pine_create_copy_from_script` mit `target`
(Editor-Name der Vorlage) und `new_name`. Das ist der Weg für den
Iterations-Workflow — `<slug>_str_1` bleibt unverändert stehen, gearbeitet wird
an `<slug>_str_2`. Baue das **nicht** aus „Text laden und unter neuem Namen
speichern" nach: das erzeugt zwar auch ein zweites Skript, aber über einen
ungebundenen Speicherpfad, während dieses Tool TradingViews eigenen
Kopier-Vorgang nimmt.

**Zur Kopie gehört ein eigenes Layout**, benannt wie sie — und der
Versionssprung ist **immer** die Entscheidung des Nutzers, nie deine. Beides
steht im Abschnitt „Ein eigenes Layout je Strategie und Version". Ein paar
Einstellungen durchzuprobieren ist noch keine neue Version.

Zwei Dinge, die du dem Nutzer danach sagen solltest:

- Der **Code-Name wird nicht mitkopiert-umbenannt** — die Kopie trägt in ihrem
  `indicator()`/`strategy()`-Aufruf denselben Titel wie das Original, der Chart
  zeigt also zweimal denselben Namen in der Legende. Frag, ob du ihn mit
  `tv_pine_rename_code_name` angleichen sollst (danach `tv_pine_save`).
- Die Editor-Session hängt danach an der **Kopie**. Ein `tv_pine_save` schreibt
  in sie, nicht ins Original — das ist gewollt, aber wer es nicht weiß, glaubt
  weiter an der Vorlage zu arbeiten.

**Ein Skript löschen:** `tv_pine_delete_script` mit `name` (dem Editor-Namen)
und `confirm=True`. Es ist **unumkehrbar** — TradingView hat keinen Papierkorb,
auch der Quelltext ist danach weg. Setz `confirm` nur, wenn der Nutzer genau
dieses Skript beim Namen genannt hat. Kommt der Name zweimal in der Bibliothek
vor, bricht das Tool ab; dann lässt du ihn entscheiden, statt eins zu wählen.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
