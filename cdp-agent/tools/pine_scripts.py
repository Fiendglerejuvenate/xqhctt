# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_pine_get_script_source`, `pine_list_scripts`,
`pine_get_editor_name`.

Laufen ueber die interne `pine-facade`-API, per In-Page-`fetch()` IM
Browser-Tab (`await_promise=True`, echte Session-Cookies) -- NICHT der bei
`pine_check` ausgeschlossene Weg ("eigener HTTP-Client aus dem Python-
Prozess"). Dieselbe Route nutzt TradingViews eigener Editor fuer "Skript
oeffnen"; `layout_list`/`layout_switch` folgen demselben Muster fuer Layouts.

`tv_pine_get_script_source` ist ein reines LESE-Tool: es holt den Quelltext
eines gespeicherten Skripts aus der Cloud und gibt ihn zurueck (oder schreibt
ihn nach `out_file`). Es oeffnet den Pine-Editor NICHT, schreibt nichts hinein
und aendert die Bindung der Editor-Session nicht. Wer ein Skript zum
BEARBEITEN in den Editor holen will, nimmt `tv_pine_open_script_in_editor` --
nur dieser Weg bindet die Session an das Skript.

Es matcht NUR exakt (Editor-Name oder Code-Name, case-insensitive) -- bewusst
kein Teilstring-Fallback wie im JS-Vorgaenger: ein unscharfer Treffer wuerde
den Quelltext des falschen Skripts liefern, ohne dass der Aufrufer es merkt.
Welcher der beiden Namen den Treffer erzeugt hat, steht als `matched_by` im
Ergebnis.

Gemessen (23.07.2026): ein zuvor mit LF gespeichertes Skript kommt ueber
diesen Weg mit CRLF-Zeilenenden zurueck -- eine Normalisierung der
TradingView-Cloud, kein Fehler dieses Tools. Wer zeichengleich vergleichen
will, normalisiert `\r\n` -> `\n` selbst.

`pine_create_editor_template` (Titelmenue "Neu erstellen") lebt in `tools/pine_new.py` -- eigenes
Modul wegen des Umfangs der UI-Mechanik, hier nur re-exportiert, damit
bestehende Aufrufer `pine_scripts.pine_create_editor_template` unveraendert nutzen koennen.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from . import pine_common
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import DIAGNOSTIC, FIELDS_PARAM_NAME, KEYWORD_ALL, Field, FieldSpec
from .pine_new import pine_create_editor_template  # noqa: F401 -- Re-Export fuer bestehende Aufrufer
from .registry import Param, SmokeCall, tool

LIST_SCRIPTS_EXPRESSION = load_js("pine_scripts_list")

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Feldauswahl. `source`
# ist der ZWECK dieses Tools und gehoert deshalb ins Standard-Set -- anders als
# solange es den Text nebenbei in den Editor schrieb und von dort ueber
# tv_pine_get_editor_source erreichbar war.
# `out_file`/`length` stehen nur in der Antwort, wenn `out_file` gesetzt war;
# `apply_selection()` ueberspringt Felder, die gar nicht in `data` liegen.
# `matched_by` beschreibt, WIE der
# Treffer zustande kam (ueber editor_name oder code_name), nicht das Skript
# selbst -- es ist ein eigenes Diagnosefeld, und sein Fehlen
# veraendert nicht die Deutung von editor_name/code_name/script_id. Stand
# davor faelschlich `standard=True` (ungeprueft uebernommen,
# ohne die Gegenprobe anzuwenden).
GET_SCRIPT_SOURCE_FIELDS = FieldSpec(
    fields=(
        Field("editor_name", standard=True),
        Field("code_name", standard=True),
        Field("matched_by", kind=DIAGNOSTIC),
        Field("script_id", standard=True),
        Field("source", standard=True),
        Field("out_file", standard=True),
        Field("length", standard=True),
    ),
)


def _source_explicitly_requested(requested) -> bool:
    """Hat der Aufrufer `source` ausdruecklich verlangt?

    Bei gesetztem `out_file` steht der Quelltext bereits in der Datei -- er
    faellt dann aus dem Standard-Set, damit nicht zehntausende Zeichen ein
    zweites Mal durch die Antwort laufen. Ueber `['+source']`, `['source']`
    oder `['alles']` bleibt er trotzdem anforderbar; nur diese ausdrueckliche
    Nennung prueft diese Funktion. Die Feldauswahl selbst bleibt in
    `field_selection.py` -- hier steht nur die Frage, ob das Tool `source`
    ueberhaupt in `data` legt.
    """
    if isinstance(requested, str):
        requested = [requested]
    if not isinstance(requested, (list, tuple)):
        return False
    for entry in requested:
        name = str(entry).strip()
        if name == KEYWORD_ALL:
            return True
        if name.lstrip("+").strip() == "source":
            return True
    return False


# `code_name`/`version` nur auf Anforderung: beide verlaengern die Antwort
# deutlich, und `code_name` ist bei den meisten Skripten ohnehin identisch
# mit `editor_name`.
LIST_SCRIPTS_FIELDS = FieldSpec(
    fields=(
        Field("id", standard=True, in_list="scripts"),
        Field("editor_name", standard=True, in_list="scripts"),
        Field("code_name", in_list="scripts"),
        Field("version", in_list="scripts"),
        Field("modified", standard=True, in_list="scripts"),
        Field("count", standard=True),
    ),
)


@tool(
    name="tv_pine_get_script_source",
    description=(
        "Liest den QUELLTEXT eines gespeicherten Pine-Skripts per exaktem "
        "EDITOR-NAMEN (dem Bibliothekseintrag) ODER CODE-NAMEN (dem Titel aus "
        "dem indicator()/strategy()-Aufruf), Groß-/Kleinschreibung egal -- "
        "über die interne pine-facade-API, unter 1s. Reines Lesen: es FASST "
        "DEN PINE-EDITOR NICHT AN -- es öffnet ihn nicht, ersetzt seinen "
        "Inhalt nicht und ändert die Bindung der Editor-Session nicht. Wer "
        "ein Skript zum BEARBEITEN in den Editor holen will, nimmt "
        "tv_pine_open_script_in_editor (das bindet die Session, sodass ein "
        "späteres tv_pine_save genau dieses Skript aktualisiert). Welcher der "
        "beiden Namen den Treffer erzeugt hat, steht als matched_by im "
        "Ergebnis; die Namen des getroffenen Skripts kommen getrennt als "
        "editor_name und code_name zurück. NUR exakter Treffer, kein "
        "Teilstring-Fallback: im Zweifel scheitert das Tool, statt den "
        "Quelltext des falschen Skripts zu liefern. Zum Auflisten: "
        "tv_pine_list_scripts. Liefert ohne weitere Angabe editor_name, "
        "code_name, script_id und source; matched_by (über welchen der "
        "beiden Namen der Treffer zustande kam) kommt nur auf Anforderung "
        "(fields, z. B. ['+diagnose']). Ist out_file gesetzt, wird der "
        "Quelltext UTF-8-kodiert in diese Datei geschrieben; source fällt "
        "dann aus dem Standard-Set (bei großen Skripten zehntausende "
        "Zeichen) und ist über ['+source'] weiterhin abrufbar, dafür kommen "
        "out_file und length (Zeichenzahl) mit."
        " GRENZE: Es sieht nur die EIGENE Bibliothek. Ein fremdes "
        "Chart-Skript (pineId beginnt mit PUB;) findet es NICHT -- weder "
        "dieses Tool noch tv_pine_open_script_in_editor; dort kommt "
        "script_not_found. Den Quelltext eines solchen Skripts liest "
        "tv_pine_open_chart_indicator_source über die Entity-ID aus "
        "tv_chart_get_state."
    ),
    side_effects=(
        "keine -- fasst weder den Pine-Editor noch die Cloud an; öffnet den "
        "Editor NICHT, ersetzt seinen Inhalt NICHT und ändert den "
        "Bindungszustand der Editor-Session NICHT (reiner Lesezugriff über "
        "die interne API). Einzige Wirkung außerhalb der Antwort: die Datei "
        "unter out_file, falls angegeben"
    ),
    smoke=SmokeCall(params={"name": "ZZZ_NICHT_VORHANDEN_XYZ_123"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt editor_name, code_name, matched_by "
        "('editor_name' oder 'code_name' -- über welchen der beiden der "
        "Treffer zustande kam), script_id und source -- bei gesetztem "
        "out_file zusätzlich out_file (der geschriebene Pfad) und length "
        "(Zeichenzahl des Quelltextes). Standard-Set: editor_name, code_name, "
        "script_id, source; mit out_file statt source die Felder out_file und "
        "length. Diagnose: matched_by. Scheitert das Schreiben: ok:false mit "
        "status out_file_write_failed"
    ),
    params=(
        Param(
            "name",
            str,
            required=True,
            description=(
                "Exakter Editor-Name ODER Code-Name des Skripts "
                "(case-insensitive); welcher gegriffen hat, sagt matched_by"
            ),
        ),
        Param(
            "out_file",
            str,
            description=(
                "Optional: absoluter Pfad, in den der Quelltext UTF-8-kodiert "
                "geschrieben wird (der Prozess läuft Windows-nativ, also z. "
                "B. D:\\pfad\\skript.pine -- kein /tmp, kein relativer "
                "Pfad). Gesetzt fällt source aus dem Standard-Set und bleibt "
                "über fields=['+source'] abrufbar"
            ),
        ),
        *_BROWSER_PARAMS,
    ),
    fields=GET_SCRIPT_SOURCE_FIELDS,
)
async def pine_get_script_source(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()

    out_file = overrides.get("out_file")
    if out_file is not None and (not isinstance(out_file, str) or not out_file.strip()):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "out_file muss ein nicht-leerer str sein (absoluter Pfad)"},
        )
    out_file = out_file.strip() if isinstance(out_file, str) else None

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    # Kein `chart_lock()` und kein `ensure_editor_open()`: reiner Lesezugriff
    # ueber die facade-API, genau wie `pine_list_scripts` unten -- das Tool
    # beruehrt den gemeinsamen Chart-Zustand nicht.
    expression = render_js("pine_script_source", NAME=safe_string(name))
    result = await client.evaluate(expression, await_promise=True)
    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason", "read_failed"),
            data={"requested": name, "detail": result.get("error", "")},
        )

    source = result.get("source", "")

    # Getrennte Namensfelder statt eines mehrdeutigen `name`
    # -- s. Kopfkommentar von `cdp/js/pine_script_source.js`.
    data = {
        "editor_name": result.get("editor_name"),
        "code_name": result.get("code_name"),
        "matched_by": result.get("matched_by"),
        "script_id": result.get("script_id"),
        "source": source,
    }

    if out_file is not None:
        try:
            # newline="" -- der Quelltext kommt aus der Cloud bereits mit
            # CRLF zurueck (gemessen 23.07.2026); ohne diese Angabe machte
            # Windows daraus "\r\r\n".
            with open(out_file, "w", encoding="utf-8", newline="") as handle:
                handle.write(source)
        except OSError as exc:
            return build_result(
                False,
                "out_file_write_failed",
                data={"requested": name, "out_file": out_file, "detail": str(exc)},
            )
        data["out_file"] = out_file
        data["length"] = len(source)
        if not _source_explicitly_requested(overrides.get(FIELDS_PARAM_NAME)):
            del data["source"]

    return build_result(True, "ok", data=data)


@tool(
    name="tv_pine_list_scripts",
    description=(
        "Listet gespeicherte Pine-Skripte (id, editor_name, code_name, "
        "version, modified) über die interne pine-facade-API. Braucht den "
        "Editor nicht geoeffnet. EDITOR-NAME ist der Eintrag in TradingViews "
        "Bibliothek und im Öffnen-Dialog (tv_pine_get_editor_name liest ihn "
        "für das gerade geoeffnete Skript), CODE-NAME der Titel aus dem "
        "indicator()/strategy()-Aufruf, den der Chart in der Legende zeigt "
        "(tv_pine_get_code_name). Beide dürfen auseinanderlaufen, "
        "TradingView erlaubt das ausdrücklich; liefert TradingView keinen "
        "Editor-Namen, steht dort null statt eines Rückfalls auf den "
        "Code-Namen. Liefert je Skript ohne weitere Angabe id, editor_name "
        "und modified, dazu count; code_name und version kommen nur auf "
        "Anforderung (fields, z. B. ['+code_name']) -- gemessen 20.08.2026: "
        "14.768 Zeichen bei 66 Skripten."
    ),
    side_effects="keine (reiner Lesezugriff über die interne API)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt scripts (Liste mit id, editor_name, "
        "code_name, version, modified) und count. Standard-Set je Skript: "
        "id, editor_name, modified -- dazu count. Nur auf Anforderung: "
        "code_name, version"
    ),
    params=_BROWSER_PARAMS,
    fields=LIST_SCRIPTS_FIELDS,
)
async def pine_list_scripts(overrides: Optional[dict] = None, *, config=None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    result = await client.evaluate(LIST_SCRIPTS_EXPRESSION, await_promise=True)
    if not result.get("ok"):
        return build_result(False, result.get("reason", "list_failed"), data={"detail": result.get("error", "")})

    scripts = result.get("scripts", [])
    return build_result(True, "ok", data={"scripts": scripts, "count": len(scripts)})


@tool(
    name="tv_pine_get_editor_name",
    description=(
        "Liest den EDITOR-NAMEN des gerade im Pine-Editor geoeffneten "
        "Skripts -- so heißt es in TradingViews Bibliothek und im "
        "Öffnen-Dialog, und genau dieses Skript würde ein tv_pine_save "
        "ohne weiteres Zutun aktualisieren. Der Editor-Name ist NICHT "
        "zwingend derselbe wie der Code-Name (der Titel im "
        "indicator()/strategy()-Aufruf, den der Chart in der Legende zeigt) "
        "-- beide dürfen auseinanderlaufen, TradingView erlaubt das "
        "ausdrücklich; den Code-Namen liefert tv_pine_get_code_name. "
        "Ist die Session ungebunden (nie gespeichert, oder nach "
        "tv_pine_create_editor_template), ist das kein Fehler: ok:true mit "
        "status 'unbound' und editor_name null -- ein tv_pine_save legt dann "
        "ein NEUES Skript an. Den lokalisierten Anzeigetext, den TradingView "
        "in diesem Zustand führt (deutsch: 'Unbenanntes Skript'), trägt "
        "dann unbound_placeholder. Der ist reiner Anzeigetext und KEIN "
        "Skriptname: als 'name' an tv_pine_save weitergereicht legte er ein "
        "Skript namens 'Unbenanntes Skript' an. Ob eine Session gebunden ist, "
        "entscheidet ausschließlich bound/status -- NIE ein Textvergleich: "
        "der Platzhalter ist lokalisiert, und ein echtes Skript darf "
        "tatsächlich 'Unbenanntes Skript' heißen. Öffnet den Editor bei "
        "Bedarf, weil der Bindungszustand nur bei geoeffnetem Editor lesbar "
        "ist. Für den ganzen Bestand: tv_pine_list_scripts."
    ),
    side_effects=(
        "öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); liest "
        "ausschließlich, verändert weder Editor-Inhalt noch Bindung noch "
        "Cloud"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt bound, editor_name (Eintrag in der "
        "Bibliothek, null wenn ungebunden), unbound_placeholder (nur wenn "
        "ungebunden: TradingViews lokalisierter Anzeigetext, kein Skriptname) "
        "und script_id; status unterscheidet ok (gebunden) von unbound "
        "(ungebunden)"
    ),
    params=_BROWSER_PARAMS,
)
async def pine_get_editor_name(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        # Dieselbe Lesung, die `pine_save.py` VOR jedem Ctrl+S auswertet --
        # die stabile Variante, damit ein Hydration-Race auf frisch
        # aufgebauten Tabs nicht faelschlich "ungebunden" meldet
        # (s. `pine_common.get_binding_state_stable()`).
        binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
        if not binding.get("ok"):
            return build_result(
                False,
                "binding_state_check_failed",
                data={"detail": binding.get("reason", "")},
                side_effects=["pine_editor_geoeffnet"],
            )

        bound = binding.get("bound") is True
        script_name = binding.get("script_name")
        # Bei UNGEBUNDENER Session fuehrt TradingView in
        # `script.scriptName` den lokalisierten Platzhalter ("Unbenanntes
        # Skript", gemessen 02.08.2026) -- es gibt dann keinen
        # Bibliothekseintrag, also auch keinen Editor-Namen. Vorher stand
        # dieser Platzhalter unter `editor_name`, obwohl die Beschreibung des
        # Tools fuer `unbound` ausdruecklich `null` zusagt.
        #
        # Der Wert geht nicht verloren, er heisst nur ehrlich: `unbound_placeholder`
        # ist reiner Anzeigetext. Er taugt NICHT als Skriptname fuer ein
        # nachfolgendes tv_pine_save -- das legte sonst ein Skript namens
        # "Unbenanntes Skript" an.
        #
        # Unterschieden wird ueber `bound`/`status`, NIE ueber den Text: der
        # Platzhalter ist lokalisiert, und "Unbenanntes Skript" ist zugleich
        # ein zulaessiger echter Skriptname -- ein Skript darf tatsaechlich so
        # heissen. Ein Textvergleich waere hier also doppelt falsch.
        return build_result(
            True,
            "ok" if bound else "unbound",
            data={
                "bound": bound,
                "editor_name": script_name if bound else None,
                "unbound_placeholder": None if bound else script_name,
                "script_id": binding.get("script_id"),
            },
            side_effects=["pine_editor_geoeffnet"],
        )
