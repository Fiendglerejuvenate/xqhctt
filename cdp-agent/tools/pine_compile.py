# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`pine_compile_and_add_to_chart`, `pine_get_compile_errors`.

**Kernmine dieser Tool-Gruppe.** Beide teilen sich `_summarize_markers()`:
Monaco-`MarkerSeverity` ist 1=Hint, 2=Info, 4=Warning, 8=Error (gemessen
23.07.2026: ein unbekannter Bezeichner liefert severity 8). Wird nicht
gefiltert, meldet jedes Pine-v5-Skript "Fehler", weil TradingView jedes
v5-Skript mit einem Warn-Marker versieht -- der Vorgaenger zaehlte
alle Marker undifferenziert und hatte deshalb `has_errors` immer `true` bei
v5. `has_errors` zaehlt deshalb ausschliesslich `severity >= 8`.

**Umgebungs-Befund, korrigiert (23.07.2026, live gegen `de.tradingview.com`):**
Eine fruehere Messrunde in dieser Sitzung fand fuer mehrere klassische
"veraltet"-Konstrukte (reines `//@version=5`, `request.security(...,
lookahead=barmerge.lookahead_on)`, `input(14)`) KEINEN Marker unterhalb
severity 8 und schloss daraus vorschnell, die Warnung existiere auf diesem
TradingView-Stand nicht mehr. Das war falsch. Gezielt nachgemessen mit
`plot(close, transp=50)` (`//@version=5`) liefert `pine_compile_and_add_to_chart`/
`pine_get_compile_errors` ueber den echten Werkzeug-Pfad (`pine_set_editor_source` ->
`pine_compile_and_add_to_chart` -> `pine_get_compile_errors`) ZWEI severity-4-Marker, darunter
woertlich "Die Pine Script-Version 5 ist veraltet. Verwenden Sie bitte die
aktuelle Version 6." -- bei `has_errors: false`. Die Kernmine ist damit mit
einem ECHTEN severity-4-Marker live bewiesen (`warning_count: 2,
has_errors: false` in einem Aufruf), nicht nur ueber den Fehlerpfad
(severity 8) und ein markerfreies Skript.

Die Marker erschienen dabei in einem Editor-Zustand, in dem die Session
bereits an ein gespeichertes Cloud-Skript gebunden war und TradingViews
eigener "Ungespeicherte Aenderungen"-Dialog das tatsaechliche Hinzufuegen
zum Chart blockierte (s. unten) -- der Marker/Lint-Durchlauf selbst laeuft
also unabhaengig davon, ob das Hinzufuegen zum Chart am Ende gelingt.
Offen (nicht mit Sicherheit gemessen): ob derselbe Marker auch bei einem
erfolgreichen Hinzufuegen zu einer UNGEBUNDENEN, frischen Session sichtbar
bliebe, oder ob ein erfolgreicher Abschluss die Markerliste zuruecksetzt --
fuer die Kernmine (Filter trennt severity<8 von severity>=8 korrekt) ist das
ohne Belang, der Marker selbst UND der Filter sind beide live belegt.

Der Filter selbst bleibt in jedem Fall korrekt und noetig (Monaco-Vertrag,
nicht TradingView-Verhalten). Belegt wird die Kernmine zweifach: Mock-Test
mit konstruierten severity-4/8-Markern (beweist den Filter isoliert) +
Live-Test mit dem echten `transp`-Warnmarker (beweist den echten Lesepfad
inklusive eines echten severity<8-Falls) + Live-Test mit einem echten
Compile-Fehler (severity 8, `has_errors:true`).

**Zweiter Befund, korrigiert einen frueheren Fehlschluss dieser Sitzung
("vermutlich serverseitige Drosselung"):** Ein Klick auf "Dem Chart
hinzufuegen" ohne sichtbare Wirkung (`clicked:true`, aber keine neue/
aktualisierte Studie) lag NICHT an einer Drosselung, sondern an TradingViews
eigenem "Ungespeicherte Aenderungen"-Dialog (`[data-name="confirm-dialog"]`,
per Screenshot entdeckt, hier reproduziert): ist die
Editor-Session an ein bereits gespeichertes Cloud-Skript gebunden (s.
`pine_save.py`) UND der Inhalt seither geaendert, zeigt der Klick zuerst
diesen Dialog -- der hervorgehobene VORGABE-Knopf ist "Speichern" und wuerde
das gebundene Cloud-Skript ueberschreiben. `pine_compile_and_add_to_chart` beantwortet diesen
Dialog AUSSCHLIESSLICH mit "Abbrechen" (s. `_handle_unsaved_dialog()` unten)
und meldet `ok:false` -- niemals "Speichern". Live reproduziert (23.07.2026):
Klick auf den Button in einer bewusst bound+dirty gehaltenen Session zeigt
den Dialog zuverlaessig; `chart.getAllStudies().length` bleibt dabei
unveraendert (10), bestaetigt per unabhaengigem `chart_get_state`-Aufruf vor
und nach dem Abbrechen.

**Laufzeitfehler gehoeren nicht hierher.** Dieses
Modul prueft NICHT, ob das kompilierte Skript zur Laufzeit scheitert, und darf
das auch nicht nachtraeglich wieder tun. Grund: ein Laufzeitfehler entsteht
erst, waehrend TradingView das Skript ueber die Kerzen rechnet, und dafuer gibt
es kein verlaessliches Fertig-Signal. Wie lange ein Skript rechnet, haengt am
Skript (Schleifen, `request.security`, Historienlaenge) und ist vorher
unbekannt. Jede hier gesetzte Wartezeit waere geraten, und ein zu kurzes
Fenster ist von "kein Fehler vorhanden" nicht zu unterscheiden -- die Abfrage
haette dann still `warnings: []` geliefert und damit genau die Aussage
getroffen, die sie nicht belegen kann. Ein einmaliger Blick ohne Warten hat
dasselbe Problem: er findet den Fehler manchmal, und sein Schweigen liest sich
trotzdem wie ein Freibrief. Der Laufzeit-Zustand wird deshalb ausschliesslich
ueber das eigenstaendige `pine_get_runtime_errors` abgefragt -- vom Aufrufer,
zu einem Zeitpunkt, den er selbst waehlt (dort gilt derselbe Vorbehalt, s.
`pine_runtime_errors.py`). Vorgeschichte: bis 02.08.2026 hing hier ein
`_check_runtime_error_warning()`, dessen Warnung im Live-Lauf ausblieb.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from . import pine_common
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
# Einbahnstrasse: `pine_save` kennt `pine_compile` nicht, deshalb kein
# Zirkel. Der Wirkungsnachweis ueber die Cloud-Bibliothek ist dort bereits
# gebaut und gemessen -- ein zweiter Nachbau hier waere eine zweite
# Wahrheit ueber dieselbe Frage.
from .pine_save import _read_revision
from .registry import Param, SmokeCall, tool

# Monaco MarkerSeverity (gemessen 23.07.2026, s. Moduldocstring).
MARKER_SEVERITY_ERROR = 8

# Gemessen (26.07.2026 auf einem Testlayout): Handlungshinweis fuer
# den deaktivierten Compile-Knopf. Zwei Ursachen fuehren zu demselben Zustand;
# nur die zweite ist ein Fehlschlag, den der Aufrufer nicht erwartet.
_DISABLED_BUTTON_HINT = (
    "Der Knopf ist deaktiviert. Gemessen sind zwei Ursachen: entweder hat "
    "sich der Quelltext seit dem letzten Compile nicht geaendert -- dann gibt es nichts "
    "hinzuzufuegen --, oder die letzte Quelltextaenderung fiel in das Fenster von 1,5-2,3 s "
    "nach einem vorangegangenen Compile-Klick, in dem der Knopf gar nicht im DOM haengt; "
    "TradingView verbucht sie dann nicht, und der Knopf bleibt dauerhaft deaktiviert (60 s "
    "durchgehend gemessen, er erholt sich nicht von selbst). Abhilfe im zweiten Fall: den "
    "Quelltext ueber pine_set_editor_source erneut schreiben -- ein zeichengleicher Inhalt genuegt "
    "und gibt den Knopf sofort frei, der Editor traegt danach unveraendert den gewuenschten "
    "Quelltext. ZUERST den ersten Fall ausschliessen: liegt das Skript mit dem gewuenschten "
    "Stand bereits auf dem Chart (tv_chart_get_state), ist nichts zu tun und der Knopf ist zu "
    "Recht aus -- das erneute Schreiben gibt ihn dann NICHT frei (21.08.2026 zweimal gemessen), "
    "weil es nichts hinzuzufuegen gibt."
)

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

# GEMESSEN (21.08.2026, Testlayout/Test-Strategie): nach dem Compile-Klick
# steht die neue Cloud-Revision in der pine-facade-Liste erst nach 2,02 s.
# Ein einzelner Blick danach meldete deshalb "nicht gespeichert", waehrend der
# Cloud-Quelltext die Aenderung kurz darauf sehr wohl trug -- also genau die
# falsche Verneinung, die dieser Messpunkt verhindern soll. Der Deckel liegt
# beim Mehrfachen des gemessenen Wertes; erkannt wird sofort abgebrochen, im
# Normalfall (gebundene Session, Speichervorgang findet statt) kostet der Poll
# also rund zwei Sekunden.
CLOUD_REVISION_POLL_ATTEMPTS = 15
CLOUD_REVISION_POLL_INTERVAL = 0.4


async def _poll_cloud_revision(client, script_id, revision_before, sleeper) -> tuple[Optional[dict], Optional[bool]]:
    """Wartet, bis sich die Cloud-Revision des gebundenen Skripts aendert.

    Liefert `(revision_danach, cloud_saved)`. `cloud_saved` ist `True`, sobald
    eine Aenderung sichtbar wird, `False` nach dem vollen Fenster ohne
    Aenderung, und `None`, wenn die Bibliothek gar nicht lesbar war -- die drei
    Faelle sind ausdruecklich nicht dasselbe (vgl. `_read_revision`).
    """
    revision_after = revision_before
    read_ok = False
    for attempt in range(CLOUD_REVISION_POLL_ATTEMPTS):
        read_ok, current = await _read_revision(client, script_id)
        if read_ok and current != revision_before:
            return current, True
        if attempt + 1 < CLOUD_REVISION_POLL_ATTEMPTS:
            await sleeper(CLOUD_REVISION_POLL_INTERVAL)
    return revision_after, False if read_ok else None

# Feldauswahl.
# `errors` bleibt Standard-Set -- ob eine echte Fehlermeldung vorliegt, ist
# der Kern der Aussage dieses Tools. `warnings` (der Volltext der
# Warn-Marker) kommt nur auf Anforderung, `has_errors`/`error_count`/
# `warning_count` sagen bereits ohne ihn, ob und wie viele es gibt.
# `detail` (Diagnose, beim Nebenpfad "kompiliert, aber Marker unlesbar")
# wurde nachtraeglich ergaenzt: die gleichlautende menschenlesbare Meldung
# steht bereits in `warnings` auf der Kontrakt-Ebene und bleibt davon
# unberuehrt, `detail` selbst ist reiner Rohtext des Lesefehlers dahinter.
COMPILE_FIELDS = FieldSpec(
    fields=(
        Field("clicked", standard=True),
        Field("chart_effect", standard=True),
        Field("added_indicator_ids", standard=True),
        Field("updated_indicator_ids", standard=True),
        Field("has_errors", standard=True),
        Field("error_count", standard=True),
        Field("warning_count", standard=True),
        Field("errors", standard=True),
        # Gehoert ins Standard-Set, nicht in die
        # Diagnose. Es beschreibt keine Messung, sondern eine NEBENWIRKUNG auf
        # den Cloud-Bestand des Nutzers -- true heisst, sein gespeicherter Stand
        # wurde ueberschrieben. Das darf nicht erst auf Nachfrage sichtbar
        # werden. null heisst "nicht feststellbar" (ungebundene Session oder
        # Bibliothek nicht lesbar), nicht "nein".
        Field("cloud_saved", standard=True),
        Field("warnings"),
        Field("detail", kind=DIAGNOSTIC),
    ),
)


def _summarize_markers(markers: list) -> dict:
    """Trennt Monaco-Marker nach `severity` -- >= 8 zaehlt als Fehler, alles
    darunter (Warning/Info/Hint) NICHT. Die Kernmine dieser Tool-Gruppe."""
    all_markers = markers or []
    errors = [m for m in all_markers if m.get("severity", 0) >= MARKER_SEVERITY_ERROR]
    warnings = [m for m in all_markers if m.get("severity", 0) < MARKER_SEVERITY_ERROR]
    return {
        "has_errors": len(errors) > 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


@tool(
    name="tv_pine_get_compile_errors",
    description=(
        "Liest die Compile-Diagnosen des zuletzt kompilierten Pine-Skripts aus "
        "den Monaco-Markern und filtert nach severity: nur severity>=8 (Error) "
        "zählt in 'has_errors'/'errors' -- severity<8 (Warning/Info/Hint, z. B. "
        "eine Pine-v5-Veraltet-Warnung) landet in 'warnings', nicht in "
        "'has_errors'. Kompiliert selbst NICHT neu -- vorher pine_compile_and_add_to_chart "
        "aufrufen, sonst zeigt dies den Stand des letzten Kompilier-Laufs."
    ),
    side_effects="öffnet ggf. den Pine-Editor-Dialog (gemeinsame Chart-UI); verändert nichts",
    smoke=SmokeCall(params={}),
    returns="Kontrakt-Ergebnis; data trägt has_errors, error_count, warning_count, errors, warnings",
    params=_BROWSER_PARAMS,
)
async def pine_get_compile_errors(overrides: Optional[dict] = None, *, config=None, sleep=None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})
        result = await pine_common.get_markers(client)
        if not result.get("ok"):
            return build_result(False, result.get("reason", "markers_unavailable"), data={"detail": result.get("error", "")})

        return build_result(True, "ok", data=_summarize_markers(result.get("markers")), side_effects=["pine_editor_geoeffnet"])


def _diff_chart_effect(before: dict, after: dict) -> tuple[str, list, list]:
    """Vergleicht die Studien-Liste vor/nach dem Klick (Nachforderung:
    'die tatsaechlich eingetretene Wirkung gehoert ins Ergebnis'). Liefert
    `(chart_effect, added_indicator_ids, updated_indicator_ids)`.

    Gemessen ueber `chart_get_state`s `id`/`name`-Paare: `name` entspricht
    `metaInfo().description`, die sich beim Kompilieren AENDERT, wenn eine
    bestehende Studie in-place aktualisiert wird (z. B. neuer `indicator()`-
    Titel) -- eine unveraenderte `name` bei unveraenderter ID-Menge heisst,
    dass diese Studie vom Klick nicht beruehrt wurde. Kann "aktualisiert"
    nur erkennen, wenn sich der Anzeigename dabei mit aendert; eine
    Aktualisierung mit IDENTISCHEM Titel ist von einem echten No-op nicht
    unterscheidbar (ehrliche Grenze, keine Vermutung)."""
    before_map = {s["id"]: s.get("name") for s in before.get("studies", [])} if before.get("ok") else {}
    after_map = {s["id"]: s.get("name") for s in after.get("studies", [])} if after.get("ok") else {}

    added = [sid for sid in after_map if sid not in before_map]
    updated = [sid for sid in after_map if sid in before_map and after_map[sid] != before_map[sid]]

    if added:
        return "study_added", added, updated
    if updated:
        return "study_updated", added, updated
    return "no_change_detected", added, updated


async def _handle_unsaved_dialog(client) -> Optional[dict]:
    """Prueft auf TradingViews 'Ungespeicherte Aenderungen'-Dialog (s.
    Moduldocstring) und schliesst ihn AUSSCHLIESSLICH ueber 'Abbrechen',
    falls er da ist. Liefert ein fertiges `ok:false`-Ergebnis, wenn der
    Dialog behandelt wurde (oder die Pruefung/das Schliessen scheiterte),
    sonst `None` -- der Aufrufer faehrt dann normal fort."""
    dialog_state = await pine_common.is_unsaved_changes_dialog_open(client)
    if not dialog_state.get("ok"):
        return build_result(
            False, "unsaved_dialog_check_failed", data={"clicked": True, "detail": dialog_state.get("error", "")}
        )
    if not dialog_state.get("present"):
        return None

    cancel = await pine_common.cancel_unsaved_changes_dialog(client)
    cancelled = bool(cancel.get("ok")) and cancel.get("closed") in ("clicked", "already")
    return build_result(
        False,
        "unsaved_changes_block_add_to_chart",
        data={"clicked": True, "dialog_cancelled": cancelled},
        warnings=[
            "TradingView zeigte den 'Ungespeicherte Aenderungen speichern?'-Dialog vor dem "
            "Hinzufuegen zum Chart -- die Editor-Session ist an ein bereits gespeichertes "
            "Cloud-Skript gebunden und wurde seither geaendert. Der Dialog wurde ueber "
            "'Abbrechen' geschlossen, NIEMALS ueber 'Speichern' (das wuerde das gebundene "
            "Skript ueberschreiben). Zum Kompilieren als neues Skript: vorher pine_create_editor_template und "
            "eine eigene Speicherung ueber pine_save unter neuem Namen."
        ],
    )


@tool(
    name="tv_pine_compile_and_add_to_chart",
    description=(
        "Kompiliert das Skript im Pine-Editor (Klick auf 'Dem Chart hinzufügen', "
        "data-qa-id-Selektor -- lokalisierungsunabhängig) und legt es damit auf "
        "den Chart. Kein Smart-Erkennungs-Fallback: wird der Button nicht "
        "gefunden, ist er deaktiviert oder ausgeblendet, meldet das Tool "
        "ok:false und klickt NICHTS anderes (Kernmine: der Vorgänger fiel hier "
        "auf den lokalisierten 'Speichern'-Button durch und überschrieb ein "
        "Nutzerskript). Zeigt TradingView stattdessen den 'Ungespeicherte "
        "Änderungen'-Dialog (Editor-Session an ein gespeichertes Skript "
        "gebunden), wird AUSSCHLIESSLICH 'Abbrechen' geklickt, nie 'Speichern' "
        "-- ok:false, nichts wird überschrieben. Meldet die tatsächliche "
        "Wirkung auf den Chart (chart_effect: study_added/study_updated/"
        "no_change_detected, per Vorher-Nachher-Vergleich) und die Compile-"
        "Marker (severity-gefiltert, s. pine_get_compile_errors). Sagt NICHTS "
        "darüber, ob das Skript danach auch rechnet: ein sauber kompiliertes "
        "Skript kann zur LAUFZEIT scheitern, und dieser Fehler entsteht erst "
        "während TradingView über die Kerzen rechnet -- wie lange das "
        "dauert, hängt am Skript und ist vorher unbekannt. ok:true heißt "
        "hier also 'kompiliert und auf dem Chart', NICHT 'läuft "
        "fehlerfrei'. Compile-FEHLER sind dagegen ok:false (status "
        "compile_failed): das Skript kommt dann gar nicht erst auf den Chart. "
        "Warnungen (severity < 8, etwa die Pine-v5-Veraltet-Warnung) zählen "
        "dabei NICHT als Fehler. Meldet der Nutzer, dass das Skript nicht "
        "funktioniert, oder steht am Indikator im Chart ein Fehlersymbol: "
        "tv_pine_get_runtime_errors gezielt aufrufen. "
        "NEBENWIRKUNG AUF DIE CLOUD: ist die Editor-Session an ein "
        "gespeichertes Skript gebunden, schreibt TradingViews eigener "
        "'Dem Chart hinzufügen'-Knopf den Editor-Inhalt zusätzlich in die "
        "Cloud und überschreibt damit den gespeicherten Stand (gemessen "
        "21.08.2026: vier Aufrufe, Version 11.0 -> 15.0). Das ist "
        "Plattformverhalten und nicht abstellbar -- das Tool misst es und "
        "meldet es in 'cloud_saved' plus einer Warnung. Wer den gespeicherten "
        "Stand behalten will, kompiliert aus einer UNGEBUNDENEN Session "
        "(tv_pine_create_editor_template) oder legt vorher eine Kopie an. "
        "Liefert ohne weitere Angabe clicked, chart_effect, "
        "added_indicator_ids, updated_indicator_ids, has_errors, "
        "error_count, warning_count, errors und cloud_saved; der Volltext "
        "der Warn-Marker (warnings) kommt nur auf Anforderung (fields, "
        "z. B. ['+warnings'])."
    ),
    side_effects=(
        "legt das Skript ggf. als neue Studie auf dem gemeinsamen Chart-"
        "Zustand an oder aktualisiert eine bestehende -- siehe "
        "'chart_effect' im Ergebnis für die tatsächlich eingetretene "
        "Wirkung; SPEICHERT bei gebundener Editor-Session außerdem den "
        "Editor-Inhalt in die TradingView-Cloud und überschreibt damit den "
        "dort gespeicherten Stand (TradingViews eigenes Verhalten beim "
        "'Dem Chart hinzufügen'-Knopf, gemessen und in 'cloud_saved' "
        "gemeldet); öffnet ggf. den Pine-Editor-Dialog"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt clicked (in JEDEM Rückgabepfad "
        "gesetzt), chart_effect, added_indicator_ids, "
        "updated_indicator_ids, has_errors, error_count, warning_count, errors, "
        "cloud_saved, warnings, detail -- die übrigen Felder nur, soweit der "
        "jeweilige Pfad sie ermitteln konnte. Standard-Set: clicked, "
        "chart_effect, added_indicator_ids, updated_indicator_ids, "
        "has_errors, error_count, warning_count, errors, cloud_saved "
        "(true/false/null -- null heißt nicht feststellbar, nicht 'nein'). "
        "Nur auf Anforderung: warnings. "
        "Diagnosefeld: detail (Rohtext, nur im Nebenpfad 'Marker nach "
        "erfolgreichem Kompilieren unlesbar' -- die menschenlesbare Meldung "
        "dazu steht unabhängig von der Feldauswahl bereits im Kontrakt-"
        "Feld warnings)"
    ),
    params=_BROWSER_PARAMS,
    fields=COMPILE_FIELDS,
)
async def pine_compile_and_add_to_chart(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep=None,
) -> dict:
    sleeper = sleep or asyncio.sleep

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        # `clicked` ist in JEDEM Rueckgabepfad zugesichert
        # -- ein Aufrufer muss ohne Statusfall-Unterscheidung ablesen koennen, ob
        # geklickt wurde; die unsichere Richtung (Feld fehlt) ist die teurere,
        # weil sie beim Leser als KeyError statt als klare Aussage ankommt. Das
        # Fehlschlag-Dict kommt frisch aus `resolve_chart_client` (dort je Aufruf
        # ueber `build_result` gebaut), ist also kein geteilter Zustand.
        failure["data"]["clicked"] = False
        return failure

    async with chart_lock():
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(
                False,
                "editor_not_available",
                data={"clicked": False, "detail": "Pine-Editor liess sich nicht oeffnen"},
            )

        before_state = await read_chart_state(client)

        # Cloud-Revision VOR dem Klick lesen. Gemessen
        # schreibt TradingViews 'Dem Chart hinzufuegen' den Editor-Inhalt bei
        # GEBUNDENER Session zusaetzlich in die Cloud -- ueber vier Aufrufe
        # stieg die Version von 11.0 auf 15.0, und ein danach gelesener
        # Cloud-Quelltext trug eine Aenderung, die nur im Editor stand. Dieses
        # Tool loest das aus, ohne es zu wollen und ohne es bisher zu melden:
        # wer testweise kompilierte, ueberschrieb seinen gespeicherten Stand.
        # Verhindern laesst sich das nicht (der Klick ist der einzige gemessene
        # Kompilierweg) -- also wird es gemessen und benannt, statt es zu
        # verschweigen.
        binding = await pine_common.get_binding_state(client)
        bound_script_id = binding.get("script_id") if binding.get("bound") else None
        revision_read_before, revision_before = await _read_revision(client, bound_script_id)

        # Wartender Klick statt sofortigem Aufgeben --
        # der Knopf ist nach einem vorangegangenen Compile gemessene 1.63-2.27 s
        # gar nicht im DOM. Vorher kehrte `pine_compile_and_add_to_chart` in diesem Fenster ohne
        # jede Wartezeit mit `compile_button_unavailable` zurueck, und ein direkt
        # danach laufendes `pine_get_compile_errors` las die noch leere Markerliste als
        # `has_errors:false`. Begruendung und Messwerte: `click_compile_stable()`.
        click = await pine_common.click_compile_stable(client, sleep=sleep)
        if not click.get("ok"):
            # Im Ausnahmefall sagt `attempted` aus dem JS,
            # ob `btn.click()` schon betreten war -- dann wird konservativ
            # `clicked:true` gemeldet. Ein falsches `clicked:false` waere die
            # teurere Richtung: es behauptet, es sei nichts ausgeloest worden.
            return build_result(
                False,
                "compile_click_exception",
                data={"clicked": bool(click.get("attempted")), "detail": click.get("error", "")},
            )
        if not click.get("clicked"):
            reason = click.get("reason", "unknown")
            warnings = ["'Dem Chart hinzufuegen' nicht klickbar -- es wurde NICHTS geklickt."]
            # Der deaktivierte Knopf bekommt den
            # gemessenen Handlungshinweis statt einer blossen Absage. KEINE
            # automatische Erholung an dieser Stelle -- `disabled` heisst hier
            # zweierlei (Quelltext unveraendert vs. Aenderung im Abkopplungs-
            # fenster verschluckt), und `pine_compile_and_add_to_chart` kann die beiden nicht
            # unterscheiden. Ein selbsttaetiges Zurueckschreiben des Quelltextes
            # wuerde deshalb auch den ehrlichen Fall "es gibt nichts
            # hinzuzufuegen" aufheben und eine zweite Studie auf den Chart
            # legen, die niemand angefordert hat.
            if reason == "button_disabled":
                warnings.append(_DISABLED_BUTTON_HINT)
            return build_result(
                False,
                "compile_button_unavailable",
                data={"clicked": False, "reason": reason},
                warnings=warnings,
            )

        # Gemessen (23.07.2026): der Server-Roundtrip (Kompilieren + ggf.
        # Studie anlegen) braucht spuerbar laenger als ein DOM-Update --
        # 3s reichten im Live-Testlauf durchgehend.
        await sleeper(3.0)

        # Kernmine (gemessen 23.07.2026, s. Moduldocstring): TradingViews
        # 'Ungespeicherte Aenderungen'-Dialog wird NIEMALS mit 'Speichern'
        # beantwortet -- geprueft VOR dem Chart-Vorher-Nachher-Vergleich,
        # damit ein blockiertes Hinzufuegen nicht faelschlich als
        # 'no_change_detected' durchgeht, sondern als eigener, explizit
        # benannter Fall.
        blocked_result = await _handle_unsaved_dialog(client)
        if blocked_result is not None:
            return blocked_result

        markers_result = await pine_common.get_markers(client)
        after_state = await read_chart_state(client)
        chart_effect, added_ids, updated_ids = _diff_chart_effect(before_state, after_state)

        # KEINE Laufzeitfehler-Pruefung mehr an dieser Stelle (s.
        # Moduldocstring, Abschnitt "Laufzeitfehler gehoeren nicht hierher").
        if not markers_result.get("ok"):
            warnings = ["Kompiliert, aber Marker konnten danach nicht gelesen werden."]
            return build_result(
                True,
                "compiled_markers_unavailable",
                data={"clicked": True, "chart_effect": chart_effect, "detail": markers_result.get("error", "")},
                side_effects=["pine_editor_kompiliert"],
                warnings=warnings,
            )

        summary = _summarize_markers(markers_result.get("markers"))
        side_effects = ["pine_editor_kompiliert"]
        if chart_effect == "study_added":
            side_effects.append("studie_hinzugefuegt")
        elif chart_effect == "study_updated":
            side_effects.append("studie_aktualisiert")

        warnings: list[str] = []
        cloud_saved = None
        if revision_read_before:
            revision_after, cloud_saved = await _poll_cloud_revision(
                client, bound_script_id, revision_before, sleeper
            )
            if cloud_saved:
                    side_effects.append("pine_skript_in_cloud_gespeichert")
                    warnings.append(
                        "TradingView hat den Editor-Inhalt beim Kompilieren zusaetzlich in "
                        "die Cloud geschrieben -- das gebundene Skript "
                        f"{binding.get('script_name')!r} traegt jetzt Version "
                        f"{(revision_after or {}).get('version')} statt "
                        f"{(revision_before or {}).get('version')}. Das ist TradingViews "
                        "Verhalten beim 'Dem Chart hinzufuegen'-Knopf, nicht ein eigener "
                        "Speicheraufruf dieses Tools -- es wird gemessen und gemeldet, weil "
                        "der vorher gespeicherte Stand damit ueberschrieben ist."
                    )

        # `ok` folgt jetzt dem Ergebnis, nicht dem
        # Klick. Bei Compile-Fehlern kommt das Skript NICHT auf den Chart
        # (gemessen: has_errors true, chart_effect no_change_detected) -- ein
        # `ok:true` widersprach damit der eigenen Zusage "kompiliert und auf
        # dem Chart" und der Hausregel, dass ok die vollstaendig eingetretene
        # Aktion meint. Die Marker stehen unveraendert in `errors`; nur der
        # Erfolgsschalter sagt jetzt die Wahrheit.
        has_errors = bool(summary.get("has_errors"))
        if has_errors:
            warnings.insert(
                0,
                "Das Skript hat Compile-Fehler und wurde deshalb NICHT auf den Chart gelegt "
                "-- die Fehler stehen in data.errors (severity 8). Warnungen (severity < 8) "
                "zaehlen hier nicht mit, eine Pine-v5-Veraltet-Warnung ist kein Fehler.",
            )

        return build_result(
            not has_errors,
            "compile_failed" if has_errors else "ok",
            data={
                "clicked": True,
                "chart_effect": chart_effect,
                "added_indicator_ids": added_ids,
                "updated_indicator_ids": updated_ids,
                "cloud_saved": cloud_saved,
                **summary,
            },
            side_effects=side_effects,
            warnings=warnings,
        )
