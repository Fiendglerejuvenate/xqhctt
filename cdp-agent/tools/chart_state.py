# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`chart_get_state` -- das Lese-Fundament der Tool-Gruppe Chart.

Alle Folge-Tools dieser Gruppe (`chart_control.py`, `chart_range.py`) lesen
ihre eigene Wirkung ueber `read_chart_state()` zurueck, statt eine zweite
Lese-Implementierung mitzubringen -- exakt die Rolle, die diesem Tool
zugedacht ist: die Folge-Gruppen pruefen ihre Wirkung darueber.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.client import CdpClient
from cdp.js_loader import load_js

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .pane_manage import focus_pane_locked_body
from .registry import Param, SmokeCall, tool
from .replay_common import iso_from_epoch

STATE_EXPRESSION = load_js("chart_get_state")

# Feldauswahl.
# `bar_count`/`symbol_resolved` sind Diagnose: `cdp/js/chart_get_state.js`
# fuehrt sie selbst als "drei Diagnosefelder" (mit `error_card_present`, das
# hier nicht mal ins Ergebnis kommt) -- gebaut fuer die eigene Vorher/Nachher-
# Verifikation der schreibenden Chart-Tools, nicht um die Fachdaten dieses
# Aufrufs zu deuten. `replay_mode_active`/`replay_date` bleiben dagegen
# Fachdatum (Zustand des Charts selbst, nur seltener gebraucht als
# `replay_active`). `chart_index` steht nur dann in `data`, wenn er angegeben
# war (s. `_state_result`) -- fehlt er, liefert auch eine Anforderung nichts,
# `apply_selection()` ueberspringt fehlende Schluessel.
#
# `has_changes`: Fachdatum, kein Diagnosefeld -- sein
# Fehlen fuehrt zu einer falschen Deutung der Fachdaten (Gegenprobe,
# s. Modulkopf von `field_selection.py`): ohne das Feld laesst
# sich "traegt der Chart ungespeicherte Aenderungen?" gar nicht beantworten,
# es beschreibt den CHART-Zustand selbst, nicht den Lesevorgang. Deshalb im
# Standard-Set, wie `replay_active`. Gilt fuer
# den Chart, nicht fuer den Pine-Editor -- dafuer gibt es einen eigenen,
# davon unabhaengigen Zustand (`pine_editor_binding_state.js`).
CHART_STATE_FIELDS = FieldSpec(
    fields=(
        Field("symbol", standard=True),
        Field("resolution", standard=True),
        Field("chart_type", standard=True),
        Field("indicators", standard=True),
        Field("layout", standard=True),
        Field("replay_active", standard=True),
        Field("has_changes", standard=True),
        Field("replay_mode_active"),
        Field("replay_date"),
        Field("bar_count", kind=DIAGNOSTIC),
        Field("symbol_resolved", kind=DIAGNOSTIC),
        Field("chart_index"),
    ),
)


async def read_chart_state(client: CdpClient) -> dict:
    """Liest Symbol/Aufloesung/Chart-Typ/Studies plus Diagnosefelder.

    `ok: false` (fehlende `TradingViewApi`/`activeChart`) wird durchgereicht,
    nie in eine Ausnahme verwandelt -- der Aufrufer entscheidet, was das fuer
    sein eigenes Ergebnis bedeutet.
    """
    snapshot = await client.evaluate(STATE_EXPRESSION)
    return snapshot or {"ok": False}


def _state_result(state: dict, chart_index: Optional[int] = None) -> dict:
    """Formt den Rohzustand zum Kontrakt-Ergebnis.

    `chart_index` steht nur dann im `data`-Teil, wenn er angegeben war -- das
    Ergebnis nennt damit das Chart-Feld, auf das es sich bezieht.
    """
    extra = {} if chart_index is None else {"chart_index": chart_index}
    if not state.get("ok"):
        return build_result(
            False,
            "chart_state_unavailable",
            data={"detail": state.get("error", ""), **extra},
        )

    return build_result(
        True,
        "ok",
        data={
            "symbol": state.get("symbol"),
            "resolution": state.get("resolution"),
            "chart_type": state.get("chart_type"),
            "indicators": state.get("studies", []),
            # Layout-Identitaet (id/name/url) des geladenen Charts --
            # feldgleich mit dem STANDARD-SET von `tv_layout_list` (id/name/url),
            # NICHT dessen Vollform (die zusaetzlich resolution/favorite/modified
            # traegt, nur auf Anforderung). Dieses Feld hier wird
            # in `cdp/js/chart_get_state.js` unveraendert dreiteilig gebaut und
            # nimmt an der eigenen Feldauswahl dieses Tools nicht teil -- geprueft
            # 20.08.2026: die Zusage stimmt weiterhin. `None`, wenn
            # der Chart an kein Layout gebunden ist.
            "layout": state.get("layout"),
            # Traegt der Chart ungespeicherte
            # Aenderungen (TradingViews `hasChanges()`, derselbe "Speichern"-
            # Hinweis neben dem Layoutnamen, den `tv_layout_save` zur
            # Verifikation liest). `None`, wenn sich der Wert nicht lesen
            # laesst -- die uebrigen Felder bleiben davon unberuehrt, deshalb
            # kein `bool()` hier wie bei `replay_active`.
            "has_changes": state.get("has_changes"),
            "bar_count": state.get("bar_count"),
            "symbol_resolved": state.get("symbol_resolved"),
            # Zustand der Balkenwiedergabe. Steht `replay_active` auf
            # true, endet die Bar-Reihe am `replay_date` statt in der Gegenwart
            # -- und jedes lesende Datentool liefert Vergangenheitswerte, ohne
            # dass am Aufruf etwas anders aussieht. An der Balkenzahl ist das
            # nicht zu erkennen (gemessen 03.08.2026). Ausfuehrlicher Zustand:
            # `tv_replay_get_status`.
            "replay_active": bool(state.get("replay_active")),
            "replay_mode_active": bool(state.get("replay_mode_active")),
            "replay_date": iso_from_epoch(state.get("replay_date")),
            **extra,
        },
    )


@tool(
    name="tv_chart_get_state",
    description=(
        "Liest den Chart-Zustand: Symbol, Timeframe, Chart-Typ und alle "
        "Indikatoren mit Entity-ID und visible-Flag. Lese-Fundament der "
        "Chart-Tool-Gruppe -- vor jeder Analyse zuerst aufrufen. 'layout' nennt "
        "das gerade geladene Layout (id/name/url, feldgleich mit dem "
        "Standard-Set von tv_layout_list) und beantwortet damit VOR jedem "
        "Schreibzugriff, ob der Chart auf dem Layout steht, das der Nutzer "
        "meint; null heißt: an kein gespeichertes Layout gebunden. Entity-IDs "
        "gelten nur für die laufende Sitzung, nicht als dauerhafter "
        "Bezeichner. Bei mehreren Chart-Feldern sagt chart_index, welches "
        "gemeint ist (0-basiert wie bei "
        "multichart_list_charts/multichart_set_active_chart): das Feld wird "
        "zuerst fokussiert, dann gelesen. Ohne chart_index wird das aktive "
        "Feld gelesen. 'replay_active' sagt, ob die Balkenwiedergabe auf einem "
        "Zeitpunkt in der Vergangenheit steht: in diesem Zustand endet die "
        "Bar-Reihe dort und ALLE lesenden Datentools liefern "
        "Vergangenheitswerte, ohne dass am Aufruf etwas anders aussieht -- an "
        "der Balkenzahl allein ist das nicht zu erkennen (gemessen), deshalb "
        "steht es im Standard-Set. 'has_changes' sagt, ob der Chart seit dem "
        "letzten Speichern ungesicherte Änderungen trägt (der 'Speichern'-"
        "Hinweis neben dem Layoutnamen, TradingViews hasChanges()); null, "
        "wenn sich der Wert nicht lesen lässt -- das kippt das übrige "
        "Ergebnis nicht. Der Wert gilt für den CHART, nicht für den "
        "Pine-Editor -- dafür gibt es einen eigenen, davon unabhängigen "
        "Zustand (siehe tv_system_get_object_inventory). Liefert ohne "
        "weitere Angabe symbol, resolution, chart_type, indicators, layout, "
        "replay_active und has_changes; replay_mode_active (Wiedergabe-Modus "
        "eingeschaltet, unabhängig davon ob auf Vergangenheit gestellt) und "
        "replay_date kommen nur auf Anforderung (fields, z. B. "
        "['+replay_date']), ebenso die Diagnosefelder bar_count und "
        "symbol_resolved (['+diagnose']). Browser, Profil und Port kommen "
        "aus der Konfiguration; die optionalen Argumente haben Vorrang."
    ),
    side_effects=(
        "ohne chart_index keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready "
        "höchstens Browser/Chartseite her); mit chart_index wird zusätzlich das "
        "gemeinte Chart-Feld fokussiert"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt symbol, resolution, chart_type, "
        "indicators (id/name/visible), layout (id/name/url oder null), "
        "replay_active, has_changes (oder null), replay_mode_active, "
        "replay_date, bar_count, symbol_resolved (mit chart_index zusätzlich "
        "chart_index). Standard-Set: symbol, resolution, chart_type, "
        "indicators, layout, replay_active, has_changes. Nur auf Anforderung: "
        "replay_mode_active, replay_date, chart_index. Diagnosefelder: "
        "bar_count, symbol_resolved"
    ),
    params=(
        Param(
            "chart_index",
            int,
            description="0-basiertes Chart-Feld (aus multichart_list_charts); ohne Angabe das aktive Feld",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=CHART_STATE_FIELDS,
)
async def chart_get_state(
    overrides: Optional[dict] = None,
    *,
    config=None,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
) -> dict:
    """Liest den Chart-Zustand -- ohne `chart_index` kein Lock, reiner Lesezugriff."""
    overrides = overrides or {}

    # Optionales Chart-Feld. Ohne Angabe bleibt der Ablauf
    # unveraendert -- kein Lock, kein Fokuswechsel, kein Pane-Snapshot.
    chart_index = overrides.get("chart_index")
    if chart_index is not None and (
        not isinstance(chart_index, int) or isinstance(chart_index, bool) or chart_index < 0
    ):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "chart_index ist optional, muss aber ein nicht-negativer int sein"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    if chart_index is None:
        return _state_result(await read_chart_state(client))

    async with chart_lock():
        # Lockfreier Koerper von `multichart_set_active_chart` -- der Lock ist hier bereits
        # genommen und nicht wiedereintrittsfaehig.
        focus = await focus_pane_locked_body(client, chart_index, sleep=sleep)
        if not focus["ok"]:
            # Kein Rueckfall auf das aktive Feld: sonst laege der gelesene
            # Zustand an einem anderen Chart-Feld als dem gemeinten.
            return build_result(
                False,
                focus["status"],
                data={**focus["data"], "chart_index": chart_index},
                warnings=focus["warnings"],
            )
        focused = not focus["data"].get("already_active", False)
        result = _state_result(await read_chart_state(client), chart_index)

    if focused:
        # Tatsaechlich eingetretene Nebenwirkung -- der Fokus blieb auch dann
        # verschoben, wenn das Lesen danach fehlschlug.
        result["side_effects"].append("pane_fokussiert")
    return result
