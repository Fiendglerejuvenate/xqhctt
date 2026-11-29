"""`tv_replay_step_bars`, `tv_replay_reset_to_start`, `tv_replay_jump_to_end`.

Bewegung INNERHALB einer laufenden Wiedergabe: einen Schritt weiter, zurück an
den Anfang, ans Ende. Alle drei setzen eine laufende Wiedergabe voraus
(`tv_replay_start`) und lassen sie laufen -- das Verlassen des
Wiedergabe-Modus ist `tv_replay_stop` und steht bewusst woanders.

Keines der drei hält ein laufendes selbständiges Abspielen an (Entscheidung
vom 03.08.2026): das Anhalten ist ein eigener Befehl
(`tv_replay_set_autoplay`), den der Aufrufer gibt. Läuft es trotzdem, sagen
die Tools das in einer Warnung -- ihre Zeitangaben können dann schon überholt
sein.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import require_finite

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .replay_common import iso_from_epoch, status_text

# Die Bausteine warten selbst auf den gemessenen Zustand (3 s je Balken, 8 s
# beim Rücksprung, 10 s beim Sprung ans Ende). Der CDP-Timeout muss darüber
# liegen, sonst bricht die Verbindung ab, während die Seite noch arbeitet.
STEP_BASE_SECONDS = 15.0
STEP_PER_BAR_SECONDS = 3.5
RESET_TIMEOUT_SECONDS = 25.0
JUMP_TIMEOUT_SECONDS = 30.0

# Obergrenze für `count`. Kein Werturteil über sinnvolle Schrittweiten,
# sondern die Laufzeitgrenze eines einzelnen CDP-Aufrufs: darüber gehört der
# Lauf auf mehrere Aufrufe verteilt, damit ein Abbruch nicht die ganze Strecke
# kostet.
MAX_STEP_COUNT = 500

RESET_EXPRESSION = load_js("replay_reset_to_start")
JUMP_EXPRESSION = load_js("replay_jump_to_end")


@tool(
    name="tv_replay_step_bars",
    description=(
        "Geht in der laufenden Balkenwiedergabe eine Anzahl Balken weiter "
        "(Vorgabe 1). Jeder Schritt wartet auf den neuen Balken, nicht nur auf "
        "die Bestätigung des Befehls: der Wiedergabe-Zeitpunkt rückt sofort, "
        "die Bar-Reihe folgt rund 400 ms später (gemessen) -- wer sofort "
        "danach liest, bekäme sonst den Vorgängerbalken. Ist das Ende der "
        "Aufzeichnung erreicht, bricht der Lauf ab und meldet die tatsächlich "
        "gegangenen Schritte (ok:false bei Teilerfolg). Setzt eine laufende "
        "Wiedergabe voraus (tv_replay_start), sonst reason 'replay_not_started'."
    ),
    side_effects=(
        "schiebt den Wiedergabe-Zeitpunkt des gemeinsamen Chart-Zustands nach "
        "vorn; die Bar-Reihe und alle daraus lesenden Datentools zeigen danach "
        "einen anderen Ausschnitt"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt requested, steps_done, finished, "
        "start_date, current_date, start_bar_time, last_bar_time, bar_count, "
        "autoplay, status_code und status_text"
    ),
    params=(
        Param("count", int, description="Anzahl Balken (Vorgabe 1, höchstens 500)"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def replay_step_bars(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    count = overrides.get("count", 1)
    if count is None:
        count = 1
    if not isinstance(count, int) or isinstance(count, bool) or count < 1 or count > MAX_STEP_COUNT:
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": f"count ist optional, muss aber ein int von 1 bis {MAX_STEP_COUNT} sein"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    expression = render_js("replay_step_bars", COUNT=str(int(require_finite(count))))
    timeout = STEP_BASE_SECONDS + count * STEP_PER_BAR_SECONDS

    async with chart_lock():
        result = await client.evaluate(expression, await_promise=True, timeout=timeout) or {}

    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason") or "replay_step_failed",
            data={"detail": result.get("error", ""), "requested": count},
        )

    steps_done = result.get("steps_done") or 0
    data = {
        "requested": count,
        "steps_done": steps_done,
        "finished": bool(result.get("finished")),
        "start_date": iso_from_epoch(result.get("start_date_epoch")),
        "current_date": iso_from_epoch(result.get("current_date_epoch")),
        "start_bar_time": iso_from_epoch(result.get("start_bar_epoch")),
        "last_bar_time": iso_from_epoch(result.get("last_bar_epoch")),
        "bar_count": result.get("bar_count"),
        "status_code": result.get("status_code"),
        "status_text": status_text(result.get("status_code")),
        "autoplay": result.get("autoplay"),
    }

    warnings = []
    # Nebenher laufendes Abspielen macht die Schrittzaehlung unbrauchbar: der
    # Zeitsprung im Ergebnis stammt dann nicht nur aus diesem Aufruf.
    if data["autoplay"]:
        warnings.append(
            "Die Wiedergabe spielt selbstaendig weiter -- der Zeitsprung "
            "stammt nicht allein aus diesen Schritten. Anhalten mit "
            "tv_replay_set_autoplay."
        )
    # Ein Balken, der nicht rechtzeitig ankam, ist keine Nebensaechlichkeit:
    # genau dann liest ein Folgetool den Vorgaengerbalken.
    not_arrived = result.get("bars_not_arrived") or 0
    if not_arrived:
        warnings.append(
            f"Bei {not_arrived} von {steps_done} Schritten war der neue Balken "
            f"nach 3 s noch nicht in der Bar-Reihe -- Folgewerte koennen einen "
            f"Balken hinterherhinken."
        )

    side_effects = ["wiedergabe_vorgerueckt"] if steps_done else []

    if steps_done < count:
        # Teilerfolg ist kein Erfolg: der Aufrufer bekommt die gegangene
        # Strecke, aber kein `ok`.
        detail = result.get("finish_detail")
        return build_result(
            False,
            "replay_finished" if result.get("finished") else "replay_step_incomplete",
            data={**data, "detail": detail},
            warnings=warnings
            + [f"Nur {steps_done} von {count} Balken gegangen -- Ende der Aufzeichnung erreicht."],
            side_effects=side_effects,
        )

    return build_result(True, "ok", data=data, warnings=warnings, side_effects=side_effects)



@tool(
    name="tv_replay_reset_to_start",
    description=(
        "Setzt die laufende Wiedergabe auf ihren Startpunkt zurück -- denselben "
        "Zeitpunkt, mit dem tv_replay_start begonnen hat. Der Startpunkt muss "
        "nicht mitgegeben werden; er kommt aus zwei Quellen: solange die "
        "Wiedergabe in der Vergangenheit steht, aus TradingView selbst, danach "
        "aus einem Merker, den tv_replay_start in der Chartseite hinterlegt "
        "('start_source' nennt die benutzte Quelle). Den Merker braucht es, weil "
        "TradingView den eigenen Startpunkt beim Sprung ans Ende verwirft -- "
        "sonst wäre 'zurück zum Anfang' genau nach einem Durchlauf unmöglich. "
        "Ein Neuladen der Seite löscht ihn; dann meldet das Tool "
        "'no_start_point', statt zu raten. Die Wiedergabe bleibt aktiv, nur der "
        "Zeitpunkt geht zurück -- gehandelte Positionen der Sitzung bleiben "
        "bestehen. Ein laufendes selbständiges Abspielen wird NICHT angehalten "
        "(dafür tv_replay_set_autoplay), aber gemeldet."
    ),
    side_effects=(
        "setzt den Wiedergabe-Zeitpunkt des gemeinsamen Chart-Zustands auf den "
        "Startpunkt zurück; die Bar-Reihe endet danach wieder dort, alle "
        "lesenden Datentools zeigen entsprechend einen früheren Ausschnitt"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt start_date, start_source (tradingview|gemerkt), "
        "current_date, date_before, last_bar_time, arrived, autoplay, status_code "
        "und status_text"
    ),
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def replay_reset_to_start(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        result = await client.evaluate(
            RESET_EXPRESSION, await_promise=True, timeout=RESET_TIMEOUT_SECONDS
        ) or {}

    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason") or "replay_reset_failed",
            data={"detail": result.get("error", "")},
        )

    before = result.get("before") or {}
    data = {
        "start_date": iso_from_epoch(result.get("start_date_epoch")),
        # Woher der Startpunkt kam: aus TradingView selbst oder aus dem Merker,
        # den tv_replay_start in der Chartseite hinterlegt hat.
        "start_source": result.get("start_source"),
        "current_date": iso_from_epoch(result.get("current_date_epoch")),
        "date_before": iso_from_epoch(before.get("current_date_epoch")),
        "last_bar_time": iso_from_epoch(result.get("last_bar_epoch")),
        "arrived": bool(result.get("arrived")),
        "autoplay": result.get("autoplay"),
        "status_code": result.get("status_code"),
        "status_text": status_text(result.get("status_code")),
    }

    warnings = []
    if data["autoplay"]:
        warnings.append(
            "Die Wiedergabe spielt selbstaendig weiter -- sie laeuft vom "
            "Startpunkt sofort wieder los. Anhalten mit tv_replay_set_autoplay."
        )

    if not data["arrived"]:
        # Der Rücksprung ist der ganze Zweck des Tools -- wird er nicht
        # gemessen, ist er nicht eingetreten.
        return build_result(
            False,
            "reset_not_confirmed",
            data=data,
            warnings=warnings
            + ["Der Startpunkt wurde nach dem Ruecksprung nicht als erreicht gemessen."],
            side_effects=["wiedergabe_zurueckgesetzt"],
        )

    return build_result(
        True, "ok", data=data, warnings=warnings, side_effects=["wiedergabe_zurueckgesetzt"]
    )


@tool(
    name="tv_replay_jump_to_end",
    description=(
        "Spult die Wiedergabe bis ans Ende der Aufzeichnung vor und BLEIBT im "
        "Wiedergabe-Modus -- die Leiste bleibt offen, ausgeschaltet wird sie nur "
        "über tv_replay_stop oder den Wiedergabe-Knopf. Danach steht "
        "'mode_active' auf true und 'at_past_point' auf false: die Wiedergabe "
        "läuft, steht aber in der Gegenwart, weshalb die Datentools wieder "
        "Gegenwartswerte liefern. Gegengeprüft gegen den Endsprung-Knopf der "
        "Leiste, der dasselbe tut. Wartet, bis der Stand steht, statt eine feste "
        "Zeit abzusitzen."
    ),
    side_effects=(
        "schiebt den Wiedergabe-Zeitpunkt bis ans Ende der Aufzeichnung; der "
        "Wiedergabe-Modus bleibt dabei eingeschaltet, die Bar-Reihe reicht "
        "danach wieder bis in die Gegenwart"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt current_date, date_before, last_bar_time, "
        "bar_time_before, settled, mode_active, at_past_point, autoplay, "
        "status_code und status_text"
    ),
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def replay_jump_to_end(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    # Abgesenkte Bereitschaftsstufe wie bei
    # `tv_replay_stop`/`tv_replay_set_autoplay` -- der Sprung ans Ende beendet
    # eine laufende Bewegung ebenfalls und darf nicht auf deren Stillstand
    # warten. Das eigene Warten auf den Endstand bleibt davon unberuehrt: es
    # steht weiter unten und misst den Wiedergabe-Zeitpunkt, nicht die
    # Bar-Anzahl.
    client, _config, failure = await resolve_chart_client(
        overrides, config=config, require_stable_bars=False
    )
    if failure is not None:
        return failure

    async with chart_lock():
        result = await client.evaluate(
            JUMP_EXPRESSION, await_promise=True, timeout=JUMP_TIMEOUT_SECONDS
        ) or {}

    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason") or "replay_jump_failed",
            data={"detail": result.get("error", "")},
        )

    before = result.get("before") or {}
    data = {
        "current_date": iso_from_epoch(result.get("current_date_epoch")),
        "date_before": iso_from_epoch(before.get("current_date_epoch")),
        "last_bar_time": iso_from_epoch(result.get("last_bar_epoch")),
        "bar_time_before": iso_from_epoch(before.get("last_bar_epoch")),
        "settled": bool(result.get("settled")),
        "mode_active": result.get("mode_active"),
        "at_past_point": result.get("at_past_point"),
        "autoplay": result.get("autoplay"),
        "status_code": result.get("status_code"),
        "status_text": status_text(result.get("status_code")),
    }

    warnings = []
    if not data["settled"]:
        warnings.append(
            "Der Stand bewegte sich beim Lesen noch -- die Zeitangaben koennen "
            "bereits ueberholt sein."
        )
    if data["autoplay"]:
        warnings.append(
            "Die Wiedergabe spielt selbstaendig weiter. Anhalten mit "
            "tv_replay_set_autoplay."
        )

    side_effects = ["wiedergabe_ans_ende_gesprungen"]
    # Der Wiedergabe-Modus BLEIBT an (gemessen und ueber den Endsprung-Knopf der
    # Leiste gegengeprueft) -- nur der Wiedergabe-Punkt ist keiner mehr, weil er
    # jetzt die Gegenwart ist. Das ist eine Aussage ueber die Daten, kein Ende
    # der Wiedergabe.
    if data["at_past_point"] is False:
        warnings.append(
            "Die Wiedergabe steht jetzt am Ende der Aufzeichnung -- die "
            "Datentools liefern wieder Gegenwartswerte. Der Wiedergabe-Modus "
            "bleibt eingeschaltet; beenden mit tv_replay_stop."
        )

    return build_result(True, "ok", data=data, warnings=warnings, side_effects=side_effects)
