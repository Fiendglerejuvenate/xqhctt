"""`tv_pine_open_chart_indicator_source`: den Quelltext eines Indikators, der
im Chart liegt, ueber seine Entity-ID lesen -- auch bei fremden,
veroeffentlichten Skripten.

**Warum es dieses Tool braucht (gemessen 22.08.2026):**
`tv_pine_get_script_source` und `tv_pine_open_script_in_editor` adressieren
beide nur die EIGENE Bibliothek und melden bei einem fremden Chart-Skript
(`pineId` beginnt mit `PUB;`) `script_not_found`.
`tv_indicator_chart_get_inputs` liefert statt des Codes einen
verschluesselten Blob und die generischen Schluessel `in_0`...`in_N`. Die
Oberflaeche kann es dagegen: bei quelloffen veroeffentlichten Skripten sitzt
in der Legendenzeile ein `{}`-Icon, dessen Klick den Pine-Editor
schreibgeschuetzt mit dem Quelltext oeffnet.

**Der Anker** liegt in `pine_legend_anchor.py`, die Messung in
`cdp/js/legend_source_button_probe.js` -- beide tragen die Begruendung im
Kopf. Kurz: Zeile ueber `data-entity-id`, Icon ueber
`data-qa-id="legend-pine-action"`, Vektorpfad-Signatur, Trefferprobe per
`elementFromPoint()`. Der Papierkorb sitzt 28 px daneben; trifft eine der
vier Messungen nicht zu, sagt das Tool ab, statt zu klicken.

**Der Hover ist Teil des Ankers, nicht Beiwerk.** Ohne Maus ueber der Zeile
liegt auf den Knoepfen `pointer-events: none` -- ein Klick auf ihre gemessene
Lage landet auf der Chart-Leinwand. Deshalb faehrt das Tool zuerst den Titel
der Zeile an (dort ist die Zeile auch ohne Hover treffbar), misst erneut,
faehrt dann auf das Icon und misst ein drittes Mal. Erst danach klickt es.

**Was der Vorgang mit der Editor-Session macht (gemessen 22.08.2026, beide
Faelle live):**

- **Gebundene Session mit ungespeicherten Aenderungen** -> TradingViews
  `warning-dialog` ("Das Script speichern, bevor Sie ein neues oeffnen?")
  erscheint und blockiert; sein Vorgabe-Knopf wuerde das gebundene
  Cloud-Skript ueberschreiben. Dieses Tool beantwortet ihn NIE -- es prueft
  den Zustand VOR dem ersten Klick und bricht ab (Muster von
  `tv_pine_open_script_in_editor`).
- **Ungebundene Session mit Entwurf** -> der Entwurf wird OHNE Rueckfrage
  verworfen, es erscheint kein Dialog (gemessen: 181 Zeichen Entwurf, nach
  dem Klick sofort 8.563 Zeichen Fremdquelltext). Kein Cloud-Skript kann
  dabei Schaden nehmen; der Text wird vorher gelesen und kommt als
  `discarded_draft` zurueck.
- **Danach** ist die Editor-Session an das geoeffnete Skript GEBUNDEN
  (`scriptIdPart` = `pine_id` des Indikators) und bei einem fremden Skript
  schreibgeschuetzt (`read_only: true`). Beides wird nachgelesen, nicht
  behauptet.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from . import pine_common, pine_draft_guard, pine_legend_anchor
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeCall, tool

READ_ONLY_EXPRESSION = render_js("pine_editor_read_only", FIND_MONACO=pine_common.FIND_MONACO)

# Gemessen 22.08.2026: nach dem Anfahren des Zeilentitels ist das Icon binnen
# 0.4s treffbar. 0.2s/10 = 2.0s Deckel, das Fuenffache.
HOVER_POLL_INTERVAL = 0.2
HOVER_POLL_ATTEMPTS = 10
# Gemessen 22.08.2026: der Editor stand zweimal zwischen 0.5s und 1.0s nach
# dem Klick mit dem Fremdquelltext da (Cloud-Roundtrip). 0.3s/30 = 9.0s
# Deckel, rund das Neunfache des groessten Messwerts -- dieselbe Bauart wie
# die Poller in `pine_save.py`/`alert_delete.py`.
OPEN_POLL_INTERVAL = 0.3
OPEN_POLL_ATTEMPTS = 30

_Sleep = Optional[Callable[[float], Awaitable[None]]]


async def _measure(client, indicator_id: str) -> dict:
    """Eine Messung der Legendenzeile -- reiner Lesezugriff."""
    return await client.evaluate(render_js("legend_source_button_probe", ENTITY_ID=safe_string(indicator_id)))


@tool(
    name="tv_pine_open_chart_indicator_source",
    description=(
        "Liest den QUELLTEXT eines Indikators, der bereits im Chart liegt, "
        "über seine ENTITY-ID aus tv_chart_get_state -- der einzige Weg zum "
        "Quelltext eines FREMDEN, quelloffen veröffentlichten Skripts "
        "(pineId beginnt mit PUB;). tv_pine_get_script_source und "
        "tv_pine_open_script_in_editor sehen nur die eigene Bibliothek und "
        "melden dort script_not_found. Geht über TradingViews Oberfläche: "
        "Quellcode-Icon der Legendenzeile anklicken, Pine-Editor öffnet "
        "sich, Quelltext auslesen. GRENZE: Bei einem eingebauten Indikator "
        "(z. B. Volume) und bei einem GESCHUETZT veröffentlichten Skript "
        "gibt es kein Quellcode-Icon -- dann ok:false mit status "
        "source_button_not_available, ohne Klick. GRENZE: Trägt der Editor "
        "ungespeicherte Änderungen an einem GEBUNDENEN Cloud-Skript, bricht "
        "das Tool ab (unsaved_changes_in_editor), statt TradingViews "
        "Speichern-Rückfrage zu beantworten. Ein Entwurf in einer "
        "UNGEBUNDENEN Session wird dagegen verworfen -- TradingView fragt "
        "dabei nicht -- und kommt als discarded_draft zurück. NACH dem "
        "Aufruf ist die Editor-Session an das geoeffnete Skript gebunden und "
        "bei einem fremden Skript schreibgeschützt (read_only). Der Anker "
        "wird VOR dem Klick dreifach gemessen (Zeile, Icon-Signatur, "
        "Trefferprobe an der Klickstelle); trifft eine Messung nicht zu, "
        "sagt das Tool ab -- 28 px daneben sitzt 'Entfernen'."
    ),
    side_effects=(
        "öffnet den Pine-Editor und BINDET die Editor-Session an das Skript "
        "des Indikators; der bisherige Editor-Inhalt wird ersetzt (ein "
        "ungespeicherter Entwurf einer ungebundenen Session geht dabei "
        "verloren und kommt als discarded_draft zurück). Bewegt den "
        "Mauszeiger über die Legendenzeile und klickt dort EINEN Knopf. "
        "Berührt den Chart-Zustand nicht: kein Indikator wird entfernt, "
        "hinzugefügt oder umgestellt; schreibt nichts in die "
        "TradingView-Cloud"
    ),
    smoke=SmokeCall(params={"indicator_id": "ZZZ_NICHT_VORHANDEN_XYZ"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicator_id, indicator_name, pine_id, "
        "source, length, line_count, read_only, bound_script_name und "
        "discarded_draft. Absagen ohne Klick: indicator_not_in_legend, "
        "source_button_not_available, source_icon_signature_mismatch, "
        "click_target_mismatch, click_target_overlaps_neighbour, "
        "click_target_not_reachable, unsaved_changes_in_editor"
    ),
    params=(
        Param(
            "indicator_id",
            str,
            required=True,
            description="ID des Indikators aus tv_chart_get_state (z. B. 'WSag5V')",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def pine_open_chart_indicator_source(
    overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None
) -> dict:
    overrides = overrides or {}
    indicator_id = overrides.get("indicator_id")
    if not isinstance(indicator_id, str) or not indicator_id.strip():
        return build_result(False, "invalid_parameter", data={"detail": "indicator_id ist Pflicht (nicht-leerer str)"})
    indicator_id = indicator_id.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    sleeper = sleep or asyncio.sleep

    async with chart_lock():
        # Der Bindungs- und Entwurfszustand ist NUR bei geoeffnetem Editor
        # lesbar -- deshalb steht das Oeffnen vor der Pruefung, nicht danach.
        if not await pine_common.ensure_editor_open(client, sleep=sleep):
            return build_result(False, "editor_not_available", data={"detail": "Pine-Editor liess sich nicht oeffnen"})

        abbruch, discarded_draft = await pine_draft_guard.check(client, sleep=sleep)
        if abbruch is not None:
            return abbruch

        probe = await _measure(client, indicator_id)
        status, detail = pine_legend_anchor.evaluate_probe(probe, indicator_id)

        # Vor dem Hover ist die Trefferprobe erwartungsgemaess negativ
        # (pointer-events: none). Nur diese eine Absage wird durch das
        # Anfahren des Zeilentitels aufgeloest -- alle anderen bleiben.
        if status == "click_target_mismatch":
            hover = pine_legend_anchor.title_hover_point(probe)
            if hover is None:
                return build_result(
                    False,
                    "click_target_not_reachable",
                    data={"indicator_id": indicator_id, "detail": "Die Legendenzeile traegt keinen messbaren Titel."},
                )
            await keyboard.move_mouse_to(client, hover[0], hover[1])
            for _attempt in range(HOVER_POLL_ATTEMPTS):
                await sleeper(HOVER_POLL_INTERVAL)
                probe = await _measure(client, indicator_id)
                status, detail = pine_legend_anchor.evaluate_probe(probe, indicator_id)
                if status != "click_target_mismatch":
                    break

        if status != "ok":
            return build_result(False, status, data={"indicator_id": indicator_id, **detail})

        # Die Maus steht bisher auf dem Titel. Auf das Icon fahren und ein
        # DRITTES Mal messen -- geklickt wird nur, was jetzt noch stimmt.
        await keyboard.move_mouse_to(client, detail["click_x"], detail["click_y"])
        await sleeper(HOVER_POLL_INTERVAL)
        probe = await _measure(client, indicator_id)
        status, detail = pine_legend_anchor.evaluate_probe(probe, indicator_id)
        if status != "ok":
            return build_result(False, status, data={"indicator_id": indicator_id, **detail})

        pine_id = detail.get("pine_id")
        if not pine_id:
            return build_result(
                False,
                "indicator_pine_id_not_readable",
                data={"indicator_id": indicator_id},
                warnings=[
                    "Die Pine-ID des Indikators liess sich nicht lesen -- ohne sie waere nach dem "
                    "Klick nicht pruefbar, ob der Editor wirklich DIESES Skript zeigt. "
                    "Es wurde NICHTS geklickt."
                ],
            )

        await keyboard.click_at(client, detail["click_x"], detail["click_y"])

        binding: dict = {}
        source: dict = {}
        for _attempt in range(OPEN_POLL_ATTEMPTS):
            await sleeper(OPEN_POLL_INTERVAL)
            binding = await pine_common.get_binding_state(client)
            if binding.get("script_id") != pine_id:
                continue
            source = await pine_common.get_source(client)
            if source.get("ok") and source.get("length"):
                break

        if binding.get("script_id") != pine_id:
            return build_result(
                False,
                "editor_not_bound_to_indicator",
                data={
                    "indicator_id": indicator_id,
                    "pine_id": pine_id,
                    "bound_script_id": binding.get("script_id"),
                    "bound_script_name": binding.get("script_name"),
                    "discarded_draft": discarded_draft,
                },
                warnings=[
                    "Das Quellcode-Icon wurde geklickt, der Editor zeigt aber nicht das Skript "
                    "dieses Indikators -- als Fehlschlag gemeldet, statt einen Quelltext "
                    "zurueckzugeben, der zu etwas anderem gehoert."
                ],
            )

        if not (source.get("ok") and source.get("length")):
            return build_result(
                False,
                "source_unavailable",
                data={"indicator_id": indicator_id, "pine_id": pine_id, "detail": source.get("reason", "")},
            )

        read_only = await client.evaluate(READ_ONLY_EXPRESSION)

        return build_result(
            True,
            "ok",
            data={
                "indicator_id": indicator_id,
                "indicator_name": detail.get("indicator_name"),
                "pine_id": pine_id,
                "source": source["source"],
                "length": source["length"],
                "line_count": source["line_count"],
                "read_only": read_only.get("read_only") if read_only.get("ok") else None,
                "bound_script_name": binding.get("script_name"),
                "discarded_draft": discarded_draft,
            },
            warnings=(
                [
                    "Ein ungespeicherter Entwurf der zuvor UNGEBUNDENEN Editor-Session wurde beim "
                    "Oeffnen verworfen (TradingView fragt dabei nicht) -- sein Text steht als "
                    "discarded_draft im Ergebnis."
                ]
                if discarded_draft
                else []
            ),
            side_effects=["pine_editor_geoeffnet", "pine_editor_session_gebunden", "pine_editor_inhalt_ersetzt"],
        )
