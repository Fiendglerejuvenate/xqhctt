# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_dev_add_todo` -- das Werkzeug, das auf dieses Entwicklungsprojekt zeigt
statt auf den Chart.

Es entsteht aus dieser Lage: der Nutzer arbeitet mit dem Skill in einem
ANDEREN Projekt, stoesst dort auf etwas, das nicht geht, und braucht von dort
aus den Satz "nimm das in die Aufgabenliste auf". Die Frage "gibt es dafuer
schon ein Werkzeug?" beantwortet die erzeugte Werkzeug-Uebersicht im Skill
(`references/tool-index.md`, gebaut und geplant) -- das fruehere Suchwerkzeug
`tv_dev_find_tool` ist am 16.09.2026 entfallen.

**Die Zieldatei steht in der `.env`** (`TV_TODO_PATH`),
aufgeloest von `config.resolve_project_file()`. Es gibt keine Vorgabe: fehlt der
Eintrag, sagt das Werkzeug das und tut nichts. Eingetragen wird einmal, in der
`.env` neben dem Anwendungscode -- der Server laeuft immer aus diesem Projekt,
egal aus welcher Umgebung er gestartet wird, also gilt der Eintrag ueberall.

**Drei Arten von Meldung**, sie stehen in der Ueberschrift des Eintrags:
`stoerung` (etwas geht nicht wie erwartet -- der Fall, fuer den die Liste da
ist), `fehlt` (es gibt kein Werkzeug dafuer) und `erweiterung` (ein vorhandenes
Werkzeug muesste mehr koennen). Der Unterschied entscheidet, was daraus wird --
ein Fehlerticket, ein neues Werkzeug oder ein Zubau --, deshalb steht er vorn
und nicht irgendwo im Fliesstext.

**Grenze von `tv_dev_add_todo`:** es haengt an, mehr nicht. Es sortiert nicht
ein, deduziert nicht und ersetzt keinen bestehenden Eintrag. `todo.md` ist ein
von Hand redigiertes Dokument; die Struktur darin geht das Werkzeug nichts an.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from config import ConfigError, resolve_project_file

from .contract import build_result
from .registry import Param, SmokeCall, tool

# Meldungsarten und ihre Ueberschrift im Dokument. Vorgabe ist `stoerung` --
# das ist der haeufigste Fall und der, fuer den die Liste angelegt wurde.
ARTEN = {
    "stoerung": "Störung",
    "fehlt": "Fehlendes Werkzeug",
    "erweiterung": "Erweiterung",
}
VORGABE_ART = "stoerung"

@tool(
    name="tv_dev_add_todo",
    description=(
        "Hängt eine Auffälligkeit an die Aufgabenliste dieses Projekts an: was beim "
        "Arbeiten mit den Werkzeugen nicht geht, wofür ein Werkzeug fehlt, oder was ein "
        "vorhandenes zusätzlich können müsste. Über `art` unterscheiden -- stoerung "
        "(Vorgabe), fehlt, erweiterung; die Art steht in der Überschrift des Eintrags. "
        "Auch während eines laufenden Auftrags eintragen, ohne dafür zu unterbrechen: "
        "die Meldung ist der Zweck des Werkzeugs. Das Datum setzt es selbst. "
        "GRENZE: es hängt nur an. Es sortiert nicht ein, erkennt keine Doppelung und "
        "ersetzt keinen vorhandenen Eintrag -- das Dokument wird von Hand redigiert. "
        "Bei art=fehlt vorher in der Werkzeug-Übersicht des Skills (references/tool-index.md) nachsehen, ob es das Werkzeug nicht doch gibt. Die Zieldatei steht in der .env (TV_TODO_PATH); fehlt der Eintrag, meldet das Tool nicht_eingerichtet und schreibt nichts."
    ),
    side_effects="schreibt an das Ende der Aufgabenliste (`todo.md`) -- legt die Datei an, wenn sie fehlt",
    returns=(
        "dict mit `titel`, `art`, `datum` (ISO, vom Werkzeug gesetzt), `herkunft`, "
        "`ziel` (beschriebene Datei) und `angelegt` (ob die Datei neu entstand)"
    ),
    params=(
        Param(
            "titel",
            str,
            required=True,
            description="Eine Zeile, die das Problem benennt -- keine Überschriftenzeichen, die setzt das Werkzeug",
        ),
        Param(
            "beschreibung",
            str,
            required=True,
            description="Fließtext: was versucht wurde, was stattdessen passierte, was gefehlt hat",
        ),
        Param(
            "art",
            str,
            default="stoerung",
            description=(
                "'stoerung' (Vorgabe -- etwas geht nicht wie erwartet), 'fehlt' (es gibt kein "
                "Werkzeug dafür) oder 'erweiterung' (ein vorhandenes müsste mehr können)"
            ),
        ),
        Param(
            "herkunft",
            str,
            description="Projekt oder Zusammenhang, aus dem die Meldung kommt (z. B. 'bt_pro_app_v1')",
        ),
    ),
    smoke=SmokeCall(
        params={
            "titel": "Rauchtest-Eintrag",
            "beschreibung": "Erzeugt vom Live-Konformitätslauf. Kann gelöscht werden.",
            "art": "stoerung",
            "herkunft": "smoke",
        }
    ),
)
async def dev_add_todo(overrides: Optional[dict] = None, *, config=None) -> dict:
    """Haengt einen Eintrag an das Ende der Aufgabenliste an."""
    overrides = overrides or {}
    titel = overrides.get("titel")
    if not isinstance(titel, str) or not titel.strip():
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "titel ist Pflicht (nicht-leerer str)"},
        )
    beschreibung = overrides.get("beschreibung")
    if not isinstance(beschreibung, str) or not beschreibung.strip():
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "beschreibung ist Pflicht (nicht-leerer str)"},
        )

    art = overrides.get("art", VORGABE_ART)
    if art is None:
        art = VORGABE_ART
    if art not in ARTEN:
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": f"art ist optional, erlaubt sind {', '.join(sorted(ARTEN))}"},
        )

    herkunft = overrides.get("herkunft")
    if herkunft is not None and not isinstance(herkunft, str):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "herkunft ist optional, muss aber ein str sein"},
        )

    kopfzeile = titel.strip()
    text = beschreibung.strip()

    try:
        pfad = resolve_project_file("todo")
    except ConfigError as fehler:
        return build_result(False, "nicht_eingerichtet", data={"grund": str(fehler)})

    heute = date.today().isoformat()

    zeilen = [f"## {heute} — [{ARTEN[art]}] {kopfzeile}", "", text, ""]
    if herkunft and herkunft.strip():
        zeilen.append(f"*Gemeldet aus: {herkunft.strip()}*")
        zeilen.append("")
    eintrag = "\n".join(zeilen)

    try:
        # `newline=""` haelt die Zeilenenden bei LF. Ohne das uebersetzt Python
        # im Textmodus auf der Windows-Seite jedes `\n` in `\r\n` -- die
        # Zieldatei ist aber LF, und angehaengte CRLF-Zeilen machen daraus ein
        # Dokument mit zwei Sorten Zeilenenden (gemessen 18.08.2026).
        neu_angelegt = not pfad.is_file()
        if neu_angelegt:
            pfad.parent.mkdir(parents=True, exist_ok=True)
            with pfad.open("w", encoding="utf-8", newline="") as datei:
                datei.write(eintrag)
        else:
            vorhanden = pfad.read_text(encoding="utf-8")
            trenner = "" if vorhanden.endswith("\n\n") else ("\n" if vorhanden.endswith("\n") else "\n\n")
            with pfad.open("a", encoding="utf-8", newline="") as datei:
                datei.write(trenner + eintrag)
    except OSError as fehler:
        return build_result(
            False,
            "schreiben_fehlgeschlagen",
            data={"grund": str(fehler), "ziel": str(pfad)},
        )

    return build_result(
        True,
        "eingetragen",
        data={
            "titel": kopfzeile,
            "art": art,
            "datum": heute,
            "herkunft": (herkunft or "").strip(),
            "ziel": str(pfad),
            "angelegt": neu_angelegt,
        },
        side_effects=[f"todo_ergaenzt:{pfad.name}"],
    )
