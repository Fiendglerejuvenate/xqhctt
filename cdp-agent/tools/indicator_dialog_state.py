# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`indicator_dialog_open`/`indicator_dialog_close` -- Indikator-Dialog auf
und zu, ohne Suche.

Die reinen Zustands-Tools der Dialog-Familie: sie machen auf bzw. zu und
messen zurueck, mehr nicht. Das Filtern liegt in `indicator_search_dialog.py`
(`dialog_find` macht den Dialog gleich mit auf), das Anklicken einer Zeile in
`indicator_search_dialog_add.py`.

Wie dort gilt: keine Dialog-Mechanik nachgebaut, alles Fassade ueber
`indicator_dialog.py`; das Chart-Lock wird nur waehrend des Aufrufs gehalten.
"""

from __future__ import annotations

from typing import Optional

from . import indicator_dialog as dialog
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .indicator_search_dialog import (
    CLOSE_POLL_INTERVAL,
    CLOSE_POLL_TIMEOUT,
    OPEN_POLL_INTERVAL,
    OPEN_POLL_TIMEOUT,
    _Sleep,
)
from .registry import Param, SmokeCall, tool


@tool(
    name="tv_indicator_search_dialog_open",
    description=(
        "Öffnet TradingViews Indikator-Dialog (die Indikatorsuche) und "
        "lässt ihn OFFEN stehen -- für den Nutzer sichtbar am Bildschirm. "
        "Anders als tv_indicator_search_dialog_find, das gleich mitfiltert, "
        "die Treffer als Daten liefert und ihn wieder schließt. Wartet bis "
        "der Dialog samt Suchfeld tatsächlich steht und liest den Zustand "
        "zurück, statt den Klick als Erfolg zu behaupten. Ist der Dialog "
        "schon offen, ist der Aufruf ein No-op (applied:false). Zum "
        "Schließen: tv_indicator_search_dialog_close."
    ),
    side_effects=(
        "öffnet den Indikator-Dialog und lässt ihn offen -- der Dialog "
        "verdeckt einen Teil des Charts, bis er geschlossen wird; kein "
        "Chart-Zustand betroffen (weder Symbol/Timeframe noch die "
        "Indikator-Liste)"
    ),
    smoke=SmokeCall(params={}),
    returns="Kontrakt-Ergebnis; data trägt before_open, after_open, applied, search_input_ready",
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_dialog_open(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: _Sleep = None,
) -> dict:
    overrides = overrides or {}

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        before = await dialog.read_dialog_state(client)
        if not before.get("ok"):
            return build_result(
                False, "dialog_state_unavailable", data={"detail": before.get("reason", "")}
            )
        before_open = bool(before.get("open"))

        opened = await dialog.open_dialog(client)
        if not opened.get("ok"):
            return build_result(
                False, "dialog_open_failed", data={"detail": opened.get("reason", "")}
            )

        after = await dialog.wait_for_dialog_open(
            client, timeout=OPEN_POLL_TIMEOUT, interval=OPEN_POLL_INTERVAL, sleep=sleep
        )

    after_open = bool(after.get("ok") and after.get("open"))
    search_input_ready = bool(after.get("ok") and after.get("search_input_ready"))

    if not after_open:
        # Kriterium: kein behaupteter Erfolg ohne gemessenen offenen Dialog.
        return build_result(
            False,
            "dialog_not_open",
            data={"before_open": before_open, "after_open": False, "applied": False},
        )

    applied = not before_open
    warnings = []
    if not search_input_ready:
        # Dialog steht, Suchfeld nicht -- offen gemeldet, aber ehrlich als
        # noch nicht tippbar markiert, statt es zu glaetten.
        warnings.append(
            f"Der Dialog ist offen, sein Suchfeld war nach {OPEN_POLL_TIMEOUT}s aber noch nicht bereit."
        )

    return build_result(
        True,
        "ok",
        data={
            "before_open": before_open,
            "after_open": True,
            "applied": applied,
            "search_input_ready": search_input_ready,
        },
        warnings=warnings,
        side_effects=["indikator_dialog_geoeffnet"] if applied else [],
    )


@tool(
    name="tv_indicator_search_dialog_close",
    description=(
        "Schließt TradingViews Indikator-Dialog (die Indikatorsuche) per "
        "echtem Escape-Tastendruck über die CDP-Input-Domain -- ein "
        "synthetisches Tastenereignis schließt ihn nachweislich nicht. "
        "Liest den Zustand zurück, statt den Tastendruck als Erfolg zu "
        "behaupten. Ist der Dialog bereits zu, ist der Aufruf ein No-op "
        "(applied:false). Zum Öffnen: tv_indicator_search_dialog_open."
    ),
    side_effects=(
        "schließt den Indikator-Dialog -- kein Chart-Zustand betroffen "
        "(weder Symbol/Timeframe noch die Indikator-Liste); ein im Dialog "
        "getippter Suchbegriff geht dabei verloren"
    ),
    smoke=SmokeCall(params={}),
    returns="Kontrakt-Ergebnis; data trägt before_open, after_open, applied",
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_dialog_close(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: _Sleep = None,
) -> dict:
    overrides = overrides or {}

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        before = await dialog.read_dialog_state(client)
        if not before.get("ok"):
            return build_result(
                False, "dialog_state_unavailable", data={"detail": before.get("reason", "")}
            )
        before_open = bool(before.get("open"))

        if not before_open:
            # Gemessener No-op -- nicht blind Escape druecken, das ginge sonst
            # an ein beliebiges anderes offenes Element der Seite.
            return build_result(
                True,
                "ok",
                data={"before_open": False, "after_open": False, "applied": False},
            )

        await dialog.close_dialog(client)
        after = await dialog.wait_for_dialog_closed(
            client, timeout=CLOSE_POLL_TIMEOUT, interval=CLOSE_POLL_INTERVAL, sleep=sleep
        )

    if not after.get("ok"):
        return build_result(
            False, "dialog_state_unavailable", data={"detail": after.get("reason", "")}
        )
    if after.get("open"):
        # Kriterium: kein behaupteter Erfolg bei weiterhin offenem Dialog.
        return build_result(
            False,
            "dialog_still_open",
            data={"before_open": True, "after_open": True, "applied": False},
        )

    return build_result(
        True,
        "ok",
        data={"before_open": True, "after_open": False, "applied": True},
        side_effects=["indikator_dialog_geschlossen"],
    )
