# free signals: https://194-242-56-10.sslip.io/m/gh
"""`indicator_search_dialog_add` -- aus dem offenen Dialog auf den Chart.

Zweiter Schritt des Research-Wegs: `indicator_search_dialog.py` macht den
Dialog auf und filtert, der Nutzer sucht sich eine Zeile aus, dieses Modul
klickt sie an.

Eigenes Modul, weil es als einziges der Dialog-Familie den **Chart-Zustand**
veraendert -- die uebrigen fassen nur die UI an. (Die 350-Zeilen-Grenze war
der Anlass, die Trennlinie stand aber ohnehin hier.)

Nichts wird nachgebaut: die Dialog-Mechanik kommt aus `indicator_dialog.py`,
die Zielauswahl (`_pick_target`) und das Warten auf die neue Studie
(`_wait_for_new_study`) aus `indicator_add.py`.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from . import indicator_dialog as dialog
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .indicator_add import _pick_target, _wait_for_new_study
from .indicator_search_dialog import CLOSE_POLL_INTERVAL, CLOSE_POLL_TIMEOUT, VISIBLE_ONLY_NOTE
from .registry import Param, SmokeCall, tool

_Sleep = Optional[Callable[[float], Awaitable[None]]]


@tool(
    name="tv_indicator_search_dialog_add",
    description=(
        "Fügt aus dem BEREITS OFFENEN Indikator-Dialog eine Zeile auf den "
        "Chart hinzu -- der zweite Schritt des Research-Wegs: nach "
        "tv_indicator_search_dialog_find hat der Nutzer sich einen Treffer "
        "ausgesucht und benennt ihn ('nimm den zweiten', 'nimm RSI Candles'). "
        "Adressiert wird über position (1-basiert, wie am Bildschirm von oben "
        "gezählt) ODER title (exakter Titel vor Teiltreffer) -- genau eines "
        "von beiden. Öffnet den Dialog NICHT selbst und sucht auch nicht: ist "
        "er zu, kommt ok:false mit status 'dialog_not_open' (dafür gibt es "
        "tv_indicator_search_add_chart). Grund: die Ergebnisspalte ist "
        "virtualisiert -- eine neue Suche würde eine andere Liste aufbauen als "
        "die, auf die der Nutzer gerade schaut. Verifiziert per chart_get_state "
        "vor/nach dem Klick -- keine Behauptung ohne Rücklesen. Schließt den "
        "Dialog danach: der Research-Weg ist mit dem Hinzufügen zu Ende. Nur "
        "wenn der Nutzer ausdrücklich weitersuchen will ('such mir RSI und "
        "SMA raus'), hält keep_dialog_open=True ihn offen."
    ),
    side_effects=(
        "legt einen neuen Indikator auf dem gemeinsamen Chart-Zustand an und "
        "schließt danach den Indikator-Dialog -- mit keep_dialog_open=True "
        "bleibt er offen; der tatsächliche Zustand steht als dialog_open im "
        "Ergebnis"
    ),
    smoke=SmokeCall(params={"position": 1}),
    returns=(
        "Kontrakt-Ergebnis; data trägt added (id/name/visible), matched_title, "
        "source, position, before_count, after_count, dialog_open"
    ),
    params=(
        Param("position", int, description="1-basierte Zeile der sichtbaren Liste (wie von oben gezählt)"),
        Param("title", str, description="Titel der Zeile, exakter Treffer vor Teiltreffer"),
        Param(
            "keep_dialog_open",
            bool,
            description=(
                "Dialog offen lassen statt ihn zu schließen (Vorgabe False) -- "
                "nur auf ausdrückliche Ansage, etwa wenn mehrere Indikatoren "
                "nacheinander ausgesucht werden"
            ),
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_search_dialog_add(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: _Sleep = None,
) -> dict:
    overrides = overrides or {}
    position = overrides.get("position")
    title = overrides.get("title")
    if (position is None) == (title is None):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "genau eines von position (int) oder title (str) angeben"},
        )
    if title is not None and (not isinstance(title, str) or not title.strip()):
        return build_result(False, "invalid_parameter", data={"detail": "title muss ein nicht-leerer str sein"})
    if position is not None and (not isinstance(position, int) or position < 1):
        return build_result(False, "invalid_parameter", data={"detail": "position muss ein int >= 1 sein"})
    keep_dialog_open = bool(overrides.get("keep_dialog_open"))

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        state = await dialog.read_dialog_state(client)
        if not state.get("ok"):
            return build_result(
                False, "dialog_state_unavailable", data={"detail": state.get("reason", "")}
            )
        if not state.get("open"):
            # Bewusst kein Selbst-Oeffnen: das waere eine Weiche, die man dem
            # Namen nicht ansieht (s. Tool-Beschreibung).
            return build_result(False, "dialog_not_open", data={"detail": "erst tv_indicator_search_dialog_find"})

        listed = await dialog._read_results(client)
        if not listed.get("ok"):
            return build_result(
                False, "dialog_closed_unexpectedly", data={"detail": listed.get("reason", "")}
            )
        items = [item for item in listed.get("items", []) if item.get("id")]

        if position is not None:
            if position > len(items):
                # Die Liste ist virtualisiert -- eine zu hohe Position kann
                # heissen "gibt es nicht" ODER "gerade nicht im Bild".
                return build_result(
                    False,
                    "position_not_visible",
                    data={
                        "position": position,
                        "visible_count": len(items),
                        "detail": VISIBLE_ONLY_NOTE,
                    },
                )
            target = items[position - 1]
        else:
            target = _pick_target(items, title.strip(), None)
            if target is None:
                return build_result(
                    False,
                    "no_matching_result",
                    data={"title": title, "visible_count": len(items), "detail": VISIBLE_ONLY_NOTE},
                )

        before_state = await read_chart_state(client)
        if not before_state.get("ok"):
            return build_result(
                False, "chart_state_unavailable", data={"detail": before_state.get("error", "")}
            )
        before_studies = before_state.get("studies", [])
        before_ids = {study["id"] for study in before_studies}

        clicked = await dialog.click_result(client, target["id"])
        if not clicked.get("ok"):
            return build_result(
                False, "click_failed", data={"detail": clicked.get("reason", ""), "target": target}
            )

        after_state = await _wait_for_new_study(client, before_ids, sleep=sleep)
        if after_state is None:
            after_state = await read_chart_state(client)
        if not after_state.get("ok"):
            return build_result(
                False, "chart_state_unavailable", data={"detail": after_state.get("error", "")}
            )

        # TradingView laesst den Dialog nach dem Klick offen stehen (gemessen
        # 02.08.2026). Der Research-Weg ist mit dem Hinzufuegen aber zu Ende --
        # also zumachen, ausser der Nutzer sucht ausdruecklich weiter.
        if keep_dialog_open:
            dialog_state_after = await dialog.read_dialog_state(client)
        else:
            await dialog.close_dialog(client)
            dialog_state_after = await dialog.wait_for_dialog_closed(
                client, timeout=CLOSE_POLL_TIMEOUT, interval=CLOSE_POLL_INTERVAL, sleep=sleep
            )

    after_studies = after_state.get("studies", [])
    new_studies = [study for study in after_studies if study["id"] not in before_ids]
    if not new_studies:
        return build_result(
            False,
            "indicator_not_added",
            data={
                "matched_title": target.get("title"),
                "before_count": len(before_studies),
                "after_count": len(after_studies),
            },
        )

    dialog_open = bool(dialog_state_after.get("ok") and dialog_state_after.get("open"))
    warnings = []
    if dialog_open and not keep_dialog_open:
        # Der Indikator liegt auf dem Chart -- das ist der Auftrag, also kein
        # ok:false. Der misslungene Teil wird aber benannt, nicht verschwiegen.
        warnings.append("Der Indikator wurde hinzugefuegt, der Dialog liess sich aber nicht schliessen.")

    return build_result(
        True,
        "ok",
        data={
            "added": new_studies[0],
            "matched_title": target.get("title"),
            "source": dialog.classify_source(target["id"]),
            "position": position,
            "before_count": len(before_studies),
            "after_count": len(after_studies),
            "dialog_open": dialog_open,
        },
        warnings=warnings,
        side_effects=["indikator_hinzugefuegt"]
        + ([] if dialog_open else ["indikator_dialog_geschlossen"]),
    )
