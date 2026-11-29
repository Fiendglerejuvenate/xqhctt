# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`pine_get_editor_source`, `pine_set_editor_source`, `pine_get_code_name`,
`pine_rename_code_name`.

Beide oeffnen den Editor bei Bedarf (`pine_common.ensure_editor_open`) und
nehmen das Chart-Lock -- der Pine-Editor ist gemeinsame Chart-UI wie der
Indikator-Dialog (identisches Muster zu `indicator_add.py`).

`pine_set_editor_source` verifiziert die Rueecklesung SELBST (nicht nur der
Aufrufer per separatem `pine_get_editor_source`-Call): `pine_common.set_source()`
liest den Editor im selben JS-Baustein zurueck, das Tool vergleicht
zeichengleich und meldet `ok:false`, falls Monaco den Wert abweichend
uebernommen hat -- Kriterium dieser Tool-Gruppe (Umlaute/Sonderzeichen).
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from . import pine_code_name, pine_common
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import Field, FieldSpec
from .registry import Param, SmokeCall, SmokeSkip, tool

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Feldauswahl. `source`
# ist die gerade GESENDETE Ruecklesung -- der Aufrufer kennt den Wert bereits,
# er dient nur der Verifikation, die das Tool intern selbst schon vornimmt.
# Gemessen 20.08.2026: 127.080 Zeichen ueber 17 Aufrufe, der groesste Posten
# der Gruppe.
SET_EDITOR_SOURCE_FIELDS = FieldSpec(
    fields=(
        Field("source"),
        Field("length", standard=True),
        Field("line_count", standard=True),
    ),
)


@tool(
    name="tv_pine_get_editor_source",
    description=(
        "Liest den aktuellen Code aus dem Pine-Editor. Öffnet den Editor bei "
        "Bedarf (unverändert, falls schon offen). Der Quelltext kann groß "
        "werden (Altprojekt maass 200 KB+)."
    ),
    side_effects=(
        "öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); "
        "verändert den Editor-Inhalt nicht"
    ),
    smoke=SmokeCall(params={}),
    returns="Kontrakt-Ergebnis; data trägt source, length, line_count",
    params=_BROWSER_PARAMS,
)
async def pine_get_editor_source(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})
        result = await pine_common.get_source(client)
        if not result.get("ok"):
            return build_result(False, result.get("reason", "source_unavailable"), data={"detail": result.get("error", "")})
        return build_result(
            True,
            "ok",
            data={"source": result["source"], "length": result["length"], "line_count": result["line_count"]},
            side_effects=["pine_editor_geoeffnet"],
        )


@tool(
    name="tv_pine_set_editor_source",
    description=(
        "Schreibt Code in den Pine-Editor (überschreibt den kompletten "
        "Editor-Inhalt) und verifiziert INTERN Zeichengleichheit gegen die "
        "sofortige Rücklesung -- inklusive Umlauten/Sonderzeichen. Speichert "
        "NICHTS in der Cloud (dafür: pine_save). Öffnet den Editor bei "
        "Bedarf. Liefert ohne weitere Angabe length und line_count; die "
        "Rücklesung selbst (source) -- derselbe Text, den der Aufrufer "
        "gerade gesendet hat -- kommt nur auf Anforderung (fields, z. B. "
        "['+source']). Gemessen 20.08.2026: 127.080 Zeichen über 17 "
        "Aufrufe."
    ),
    side_effects=(
        "ersetzt den Inhalt des geoeffneten Pine-Editors; öffnet ihn ggf. "
        "zuvor (gemeinsame Chart-UI); berührt keine TradingView-Cloud"
    ),
    smoke=SmokeCall(params={"source": '//@version=6\nindicator("smoke")\nplot(close)'}),
    returns=(
        "Kontrakt-Ergebnis; data trägt source, length, line_count. "
        "Standard-Set: length, line_count. Nur auf Anforderung: source "
        "(die Rücklesung des gesendeten Textes)"
    ),
    params=(
        Param(
            "source",
            str,
            required=True,
            from_file=True,
            description="Pine-Quelltext, der den Editor-Inhalt ersetzt",
        ),
        *_BROWSER_PARAMS,
    ),
    fields=SET_EDITOR_SOURCE_FIELDS,
)
async def pine_set_editor_source(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    source = overrides.get("source")
    if not isinstance(source, str):
        return build_result(False, "invalid_parameter", data={"detail": "source ist Pflicht (str)"})

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})
        result = await pine_common.set_source(client, source)
        if not result.get("ok"):
            return build_result(False, result.get("reason", "set_source_failed"), data={"detail": result.get("error", "")})

        readback = result.get("source", "")
        if readback != source:
            return build_result(
                False,
                "readback_mismatch",
                data={"requested_length": len(source), "readback_length": len(readback)},
                warnings=["Editor-Inhalt weicht nach dem Schreiben vom gesendeten Quelltext ab."],
            )

        return build_result(
            True,
            "ok",
            data={"source": readback, "length": len(readback), "line_count": readback.count("\n") + 1},
            side_effects=["pine_editor_inhalt_ersetzt"],
        )


@tool(
    name="tv_pine_get_code_name",
    description=(
        "Liest den CODE-NAMEN aus dem Editor-Text: den Titel im "
        "indicator()/strategy()/library()-Aufruf. Das ist der Name, den der "
        "Chart in der Legende zeigt. Er ist NICHT zwingend der Editor-Name "
        "(so heißt das Skript in TradingViews Bibliothek und im "
        "Öffnen-Dialog) -- beide dürfen auseinanderlaufen, TradingView "
        "erlaubt das ausdrücklich; den Editor-Namen liefert "
        "tv_pine_get_editor_name. Gelesen wird der AKTUELLE Editor-Text, auch "
        "ungespeichert. Die Deklaration wird gesucht, nicht an einer "
        "Zeilennummer erwartet -- ein Lizenzkopf davor stört nicht. Der "
        "Titel wird in jeder Schreibweise gefunden, die Pine erlaubt: in "
        "einfachen wie doppelten Anführungszeichen und als benannter "
        "Parameter title=. GRENZE: Er muss auf EINER Zeile beginnen und "
        "enden -- eine über mehrere Zeilen umgebrochene Deklaration wird "
        "nicht gefunden. Dann ist das kein Absturz: ok:false mit status "
        "'code_name_not_found'."
    ),
    side_effects=(
        "öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); liest "
        "ausschließlich, verändert den Editor-Inhalt nicht"
    ),
    smoke=SmokeCall(params={}),
    returns="Kontrakt-Ergebnis; data trägt code_name und line (1-basierte Zeile der Deklaration)",
    params=_BROWSER_PARAMS,
)
async def pine_get_code_name(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        result = await pine_common.get_source(client)
        if not result.get("ok"):
            return build_result(
                False, result.get("reason", "source_unavailable"), data={"detail": result.get("error", "")}
            )

        source = result.get("source", "")
        code_name = pine_code_name.read_code_name(source)
        if code_name is None:
            return build_result(
                False,
                "code_name_not_found",
                data={"line_count": result.get("line_count")},
                warnings=[
                    "Der Editor-Text traegt keine indicator()/strategy()/library()-Deklaration, "
                    "deren String-Titel auf EINER Zeile beginnt und endet. Einfache wie doppelte "
                    "Anfuehrungszeichen und title= als benannter Parameter werden gefunden -- ein "
                    "ueber mehrere Zeilen umgebrochener Titel nicht. "
                    "tv_pine_get_code_name hat nichts veraendert."
                ],
                side_effects=["pine_editor_geoeffnet"],
            )

        return build_result(
            True,
            "ok",
            data={"code_name": code_name, "line": pine_code_name.declaration_line(source)},
            side_effects=["pine_editor_geoeffnet"],
        )


@tool(
    name="tv_pine_rename_code_name",
    description=(
        "Setzt den CODE-NAMEN im Editor-Text: den Titel im "
        "indicator()/strategy()/library()-Aufruf, also den Namen, den der "
        "Chart in der Legende zeigt. Ersetzt AUSSCHLIESSLICH diesen Titel -- "
        "alle übrigen Zeilen und der Rest der Deklarationszeile (weitere "
        "Parameter, Zeilenende) bleiben zeichengleich stehen. Die Deklaration "
        "wird gesucht, nicht an einer Zeilennummer erwartet -- ein "
        "Lizenzkopf davor stört nicht; die Anführungszeichen-Art des "
        "Originals (' oder \") bleibt erhalten, und der Titel wird auch als "
        "benannter Parameter title= gefunden. GRENZE: Er muss auf EINER "
        "Zeile beginnen und enden -- bei einer über mehrere Zeilen "
        "umgebrochenen Deklaration bricht das Tool mit "
        "'code_name_not_found' ab und ändert nichts. "
        "SPEICHERT NICHT: die Änderung steht "
        "im Editor und wird erst mit tv_pine_save in der Cloud wirksam. "
        "Ändert NICHT den Editor-Namen (den Bibliothekseintrag) -- dafür "
        "gibt es tv_pine_rename_editor_name."
    ),
    side_effects=(
        "ersetzt den Titel in der Deklarationszeile des geoeffneten "
        "Pine-Editors; öffnet den Editor ggf. zuvor (gemeinsame Chart-UI) "
        "und lässt ihn offen; berührt keine TradingView-Cloud"
    ),
    smoke=SmokeSkip(
        reason=(
            "würde den Titel im geöffneten Editor-Text ersetzen -- "
            "ein generischer Konformitätslauf darf das nicht nebenbei tun"
        )
    ),
    returns="Kontrakt-Ergebnis; data trägt previous_code_name, code_name und line",
    params=(
        Param("new_name", str, required=True, description="Neuer Code-Name (Titel im indicator()/strategy()-Aufruf)"),
        *_BROWSER_PARAMS,
    ),
)
async def pine_rename_code_name(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    new_name = overrides.get("new_name")
    if not isinstance(new_name, str) or not new_name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "new_name ist Pflicht (nicht-leerer str)"})
    new_name = new_name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        current = await pine_common.get_source(client)
        if not current.get("ok"):
            return build_result(
                False, current.get("reason", "source_unavailable"), data={"detail": current.get("error", "")}
            )

        source = current.get("source", "")
        previous = pine_code_name.read_code_name(source)
        new_source = pine_code_name.replace_code_name(source, new_name)
        if new_source is None:
            return build_result(
                False,
                "code_name_not_found",
                data={"new_name": new_name},
                warnings=[
                    "Der Editor-Text traegt keine indicator()/strategy()/library()-Deklaration, "
                    "deren String-Titel auf EINER Zeile beginnt und endet. Einfache wie doppelte "
                    "Anfuehrungszeichen und title= als benannter Parameter werden gefunden -- ein "
                    "ueber mehrere Zeilen umgebrochener Titel nicht. "
                    "tv_pine_rename_code_name hat NICHTS geaendert."
                ],
                side_effects=["pine_editor_geoeffnet"],
            )

        written = await pine_common.set_source(client, new_source)
        if not written.get("ok"):
            return build_result(
                False, written.get("reason", "set_source_failed"), data={"detail": written.get("error", "")}
            )

        # Zurueckgelesen wird der Name aus dem, was tatsaechlich im Editor
        # steht -- nicht der uebergebene Wert (Kriterium dieser Gruppe:
        # keinen Zustand melden, der nicht gemessen wurde).
        applied = pine_code_name.read_code_name(written.get("source", ""))
        if applied != new_name:
            return build_result(
                False,
                "code_name_not_applied",
                data={"expected": new_name, "measured": applied},
                side_effects=["pine_editor_inhalt_ersetzt"],
            )

        return build_result(
            True,
            "ok",
            data={
                "previous_code_name": previous,
                "code_name": applied,
                "line": pine_code_name.declaration_line(written.get("source", "")),
            },
            warnings=[
                "Nur im Editor geaendert -- in der Cloud wirksam erst mit tv_pine_save. "
                "Der Editor-Name (Bibliothekseintrag) bleibt unveraendert; soll er "
                "mitziehen, tv_pine_rename_editor_name aufrufen."
            ],
            side_effects=["pine_editor_inhalt_ersetzt"],
        )
