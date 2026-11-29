"""`tv_replay_get_status` — der Lesezugriff der Tool-Gruppe Replay.

Reiner Lesezugriff, deshalb ohne Chart-Lock: das Tool wechselt weder Symbol
noch Zeitpunkt und kann einem parallel laufenden Zugriff nichts nehmen.

Die Quelle für Position und Gewinn ist nicht die naheliegende (gemessen am
03.08.2026): `_replayApi.position()` und `realizedPL()` liefern dauerhaft
`null`, auch bei offener Position — sie hängen an
`tradingUIController().activeModel()`, das in dieser TradingView-Version nie
belegt wird. Die Handelssitzung steht stattdessen in
`replayStrategyFacade().reportData()`, und genau von dort liest der
JS-Baustein.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import load_js

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeCall, tool
from .replay_common import iso_from_epoch, status_text

STATUS_EXPRESSION = load_js("replay_get_status")

# Feldauswahl. Die
# Kernfrage (laeuft die Wiedergabe, an welchem Zeitpunkt, welches Symbol)
# bleibt Standard; die uebrigen zwoelf Felder sind Diagnose des laufenden
# Wiedergabe-Prozesses (Geschwindigkeit, zulaessige Aufloesungen, Handels-
# bericht, Dialog-Zustand ...) und kommen nur auf Anforderung. `available`
# fehlte in der urspruenglichen Planung und wurde beim Bau ergaenzt --
# ohne eigenen Field-Eintrag wuerde `apply_selection()` es in jeder
# gefilterten Antwort stillschweigend verschlucken (dasselbe Muster wie
# `count` in `data_pine_graphics.py`).
REPLAY_STATUS_FIELDS = FieldSpec(
    fields=(
        Field("available", standard=True),
        Field("mode_active", standard=True),
        Field("at_past_point", standard=True),
        Field("status_code", kind=DIAGNOSTIC),
        Field("status_text", kind=DIAGNOSTIC),
        Field("autoplay", standard=True),
        Field("autoplay_delay_ms", kind=DIAGNOSTIC),
        Field("current_date", standard=True),
        Field("selected_date", kind=DIAGNOSTIC),
        Field("earliest_date", kind=DIAGNOSTIC),
        Field("resolutions", kind=DIAGNOSTIC),
        Field("current_resolution", standard=True),
        Field("auto_resolution", kind=DIAGNOSTIC),
        Field("symbol", standard=True),
        Field("chart_resolution", kind=DIAGNOSTIC),
        Field("bar_count", kind=DIAGNOSTIC),
        Field("last_bar_time", kind=DIAGNOSTIC),
        Field("trading", kind=DIAGNOSTIC),
        Field("saved_session_dialog", kind=DIAGNOSTIC),
    ),
)


@tool(
    name="tv_replay_get_status",
    description=(
        "Liest den Zustand der Balkenwiedergabe: ob sie läuft, an welchem "
        "Zeitpunkt sie steht, ob sie selbständig weiterläuft, welche "
        "Auflösungen die Wiedergabe zulässt und wie weit die Daten "
        "zurückreichen. Alle Zeitpunkte kommen als ISO-8601 in UTC. Läuft eine "
        "Handelssitzung im Wiedergabemodus, trägt 'trading' zusätzlich "
        "Position, Gewinn und Anzahl der Geschäfte -- gelesen aus dem Bericht "
        "der Wiedergabe-Strategie, nicht aus der Oberfläche. Erste Anlaufstelle "
        "bei der Frage, ob die Datentools gerade Vergangenheitswerte liefern: "
        "dafür zählt 'at_past_point' -- steht es auf true, endet die Bar-Reihe "
        "am Wiedergabe-Zeitpunkt. Davon zu trennen ist 'mode_active': der "
        "Wiedergabe-Modus ist eingeschaltet (Leiste offen). Nach einem Sprung "
        "ans Ende gilt mode_active weiter, at_past_point nicht mehr -- dann "
        "liefern die Datentools wieder Gegenwartswerte, obwohl die Wiedergabe "
        "sichtbar läuft. "
        "Browser, Profil und Port kommen aus der Konfiguration; die optionalen "
        "Argumente haben Vorrang. Liefert ohne weitere Angabe available, "
        "mode_active, at_past_point, autoplay, current_date, "
        "current_resolution, symbol; die übrigen zwölf Felder (u. a. "
        "trading, resolutions, bar_count, saved_session_dialog) sind Diagnose "
        "des laufenden Wiedergabe-Prozesses und kommen nur auf Anforderung "
        "(fields, z. B. ['+diagnose'] oder ['alles'])."
    ),
    side_effects="keine (reiner Lesezugriff)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt mode_active, at_past_point, status_code, status_text, autoplay, "
        "autoplay_delay_ms, current_date, selected_date, earliest_date, resolutions, "
        "current_resolution, auto_resolution, symbol, chart_resolution, bar_count, "
        "last_bar_time, trading (oder null) und saved_session_dialog. Standard-Set: "
        "available, mode_active, at_past_point, autoplay, current_date, "
        "current_resolution, symbol. Diagnose: die übrigen zwölf Felder"
    ),
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=REPLAY_STATUS_FIELDS,
)
async def replay_get_status(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    snapshot = await client.evaluate(STATUS_EXPRESSION) or {}
    if not snapshot.get("ok"):
        return build_result(
            False,
            snapshot.get("reason") or "replay_status_unavailable",
            data={"detail": snapshot.get("error", "")},
        )

    warnings = []
    if snapshot.get("saved_session_dialog"):
        warnings.append(
            "Der Dialog zur gespeicherten Wiedergabe steht offen -- bis er "
            "beantwortet ist, greift kein Schreibzugriff auf die Wiedergabe."
        )

    return build_result(
        True,
        "ok",
        data={
            "available": snapshot.get("available"),
            # `mode_active`: Wiedergabe-Modus an (Leiste offen).
            # `at_past_point`: steht auf einem Zeitpunkt VOR der Gegenwart --
            # NUR dann liefern die Datentools Vergangenheitswerte. Nach einem
            # Sprung ans Ende gilt das erste, nicht das zweite.
            "mode_active": snapshot.get("mode_active"),
            "at_past_point": snapshot.get("at_past_point"),
            "status_code": snapshot.get("status_code"),
            "status_text": status_text(snapshot.get("status_code")),
            "autoplay": snapshot.get("autoplay"),
            "autoplay_delay_ms": snapshot.get("autoplay_delay_ms"),
            "current_date": iso_from_epoch(snapshot.get("current_date_epoch")),
            "selected_date": iso_from_epoch(snapshot.get("selected_date_epoch")),
            "earliest_date": iso_from_epoch(snapshot.get("earliest_date_epoch")),
            "resolutions": snapshot.get("resolutions"),
            "current_resolution": snapshot.get("current_resolution"),
            "auto_resolution": snapshot.get("auto_resolution"),
            "symbol": snapshot.get("symbol"),
            "chart_resolution": snapshot.get("chart_resolution"),
            "bar_count": snapshot.get("bar_count"),
            "last_bar_time": iso_from_epoch(snapshot.get("last_bar_epoch")),
            "trading": snapshot.get("trading"),
            "saved_session_dialog": bool(snapshot.get("saved_session_dialog")),
        },
        warnings=warnings,
    )
