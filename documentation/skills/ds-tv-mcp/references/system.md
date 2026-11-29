Alle Werkzeuge dieser Gruppe: [`tools/system.md`](tools/system.md)

## Kontostand
`tv_system_get_object_inventory` liest in einem Aufruf alles mit Namen und IDs: Pine-Skripte,
Listen, Alarme, Zeichnungen, Chart-Zustand. Der richtige Weg, um vor und nach
einer Arbeitssitzung zu belegen, dass nichts verlorengegangen ist.

Ohne Angabe liefert es die fünf Bereiche vollständig (mit Namen/IDs) sowie
`compared`, `checked`, `deviations`, `clean`. `pine_editor_binding` und
`duration_seconds` sind Diagnose und kommen erst mit `["+diagnose"]` —
brauchst du den Bindungszustand (siehe unten), musst du danach fragen.

Mit `["+diagnose"]` kommt zusätzlich `pine_editor_binding` — woran die
Pine-Editor-Session gerade hängt. Das ist der Zustand, der sonst niemandem
auffällt: hängt sie an einem Entwurf, schlägt praktisch jede Pine-Arbeit fehl,
und `tv_pine_list_scripts` zeigt ihn nicht (die Liste führt nur gespeicherte
Skripte). Zwei Dinge dazu:

- **`checked: false` heißt „nicht geprüft", nicht „ungebunden".** Der
  Bindungszeiger ist nur bei geöffnetem Pine-Editor lesbar, und der Kontostand
  klappt ihn nicht auf. Lies das nicht als Entwarnung — willst du es wissen,
  öffne den Editor (`tv_ui_open_panel` mit `panel="pine-editor"`) und frag noch
  einmal.
- **Zum Identifizieren `script_id` oder `script_name` nehmen, nicht
  `script_title`** — letzteres ist nach einem `tv_pine_create_copy_from_script`
  leer, obwohl die Session gebunden ist.

Mit `expected_bound` lässt sich der Sollwert prüfen — etwa vor einem längeren
Lauf, wenn die Session frei sein soll.
