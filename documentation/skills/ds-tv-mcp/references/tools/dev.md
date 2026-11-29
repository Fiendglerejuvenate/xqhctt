# Tool-Referenz: dev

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


Enthalten: **1 Tools** (`tv_dev_*`).

### `tv_dev_add_todo`

CLI: `tv_dev_add_todo`

Hängt eine Auffälligkeit an die Aufgabenliste dieses Projekts an: was beim Arbeiten mit den Werkzeugen nicht geht, wofür ein Werkzeug fehlt, oder was ein vorhandenes zusätzlich können müsste. Über `art` unterscheiden -- stoerung (Vorgabe), fehlt, erweiterung; die Art steht in der Überschrift des Eintrags. Auch während eines laufenden Auftrags eintragen, ohne dafür zu unterbrechen: die Meldung ist der Zweck des Werkzeugs. Das Datum setzt es selbst. GRENZE: es hängt nur an. Es sortiert nicht ein, erkennt keine Doppelung und ersetzt keinen vorhandenen Eintrag -- das Dokument wird von Hand redigiert. Bei art=fehlt vorher in der Werkzeug-Übersicht des Skills (references/tool-index.md) nachsehen, ob es das Werkzeug nicht doch gibt. Die Zieldatei steht in der .env (TV_TODO_PATH); fehlt der Eintrag, meldet das Tool nicht_eingerichtet und schreibt nichts.

**Veraendert:** schreibt an das Ende der Aufgabenliste (`todo.md`) -- legt die Datei an, wenn sie fehlt

| Parameter | Typ | Pflicht | Vorgabe | Bedeutung |
|---|---|---|---|---|
| `titel` | str | ja | — | Eine Zeile, die das Problem benennt -- keine Überschriftenzeichen, die setzt das Werkzeug |
| `beschreibung` | str | ja | — | Fließtext: was versucht wurde, was stattdessen passierte, was gefehlt hat |
| `art` | str | nein | `'stoerung'` | 'stoerung' (Vorgabe -- etwas geht nicht wie erwartet), 'fehlt' (es gibt kein Werkzeug dafür) oder 'erweiterung' (ein vorhandenes müsste mehr können) |
| `herkunft` | str | nein | `None` | Projekt oder Zusammenhang, aus dem die Meldung kommt (z. B. 'bt_pro_app_v1') |

**Liefert:** dict mit `titel`, `art`, `datum` (ISO, vom Werkzeug gesetzt), `herkunft`, `ziel` (beschriebene Datei) und `angelegt` (ob die Datei neu entstand)


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
