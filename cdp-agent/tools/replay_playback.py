"""`tv_replay_set_autoplay` — das selbständige Abspielen der Wiedergabe.

Ein Tool für zwei Stellschrauben, die in der Oberfläche zusammengehören: läuft
es, und wie schnell. Beides ist einzeln setzbar (nur Geschwindigkeit ändern,
ohne zu starten) — deshalb kein Aufteilen in zwei Tools.

Die Geschwindigkeit ist keine freie Zahl (gemessen 03.08.2026): TradingView
kennt neun Stufen, jede als Verzögerung in Millisekunden zwischen zwei Balken.
Ein Wert daneben würde von `changeAutoplayDelay()` klaglos entgegengenommen und
läge dann neben jeder Stufe der Oberfläche — die Prüfung liegt deshalb hier.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import render_js

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeCall, tool
from .replay_common import iso_from_epoch, status_text

AUTOPLAY_TIMEOUT_SECONDS = 20.0

# Die neun Stufen aus `autoplayDelaySpeeds()`, gemessen am 03.08.2026, mit der
# Beschriftung der Oberfläche. Kleiner Wert = schneller.
SPEED_STEPS: dict[str, int] = {
    "10x": 100,
    "7x": 143,
    "5x": 200,
    "3x": 300,
    "1x": 1000,
    "0.5x": 2000,
    "0.3x": 3000,
    "0.2x": 5000,
    "0.1x": 10000,
}
DELAY_VALUES = sorted(SPEED_STEPS.values())


def resolve_speed(value) -> Optional[int]:
    """Nimmt die Beschriftung ('5x') oder die Verzögerung in ms (200).

    Liefert `None`, wenn der Wert zu keiner Stufe gehört -- der Aufrufer macht
    daraus eine Ablehnung mit der Liste der gültigen Stufen.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        key = value.strip().lower().replace(",", ".")
        if key in SPEED_STEPS:
            return SPEED_STEPS[key]
        try:
            value = int(key)
        except ValueError:
            return None
    if isinstance(value, int) and value in DELAY_VALUES:
        return value
    return None


@tool(
    name="tv_replay_set_autoplay",
    description=(
        "Startet oder stoppt das selbständige Abspielen der Balkenwiedergabe "
        "und setzt die Geschwindigkeit. 'running' true startet, false hält an; "
        "ohne Angabe bleibt der Lauf-Zustand, wie er ist (dann lässt sich allein "
        "die Geschwindigkeit ändern). 'speed' nimmt die Beschriftung der "
        "Oberfläche ('10x', '5x', '1x', '0.1x') oder die Verzögerung in "
        "Millisekunden (100, 200, 1000 ...); nur die neun bekannten Stufen sind "
        "zulässig, ein Wert daneben wird abgelehnt statt still danebenzuliegen. "
        "Klein = schnell: 100 ms sind 10 Balken je Sekunde, 1000 ms einer. Setzt "
        "eine laufende Wiedergabe voraus (tv_replay_start). Das Tool setzt einen "
        "Zielzustand, es schaltet nicht um -- zweimal 'running: true' lässt die "
        "Wiedergabe laufen, statt sie beim zweiten Mal anzuhalten."
    ),
    side_effects=(
        "startet oder stoppt den selbständigen Lauf der Wiedergabe im "
        "gemeinsamen Chart-Zustand; während er läuft, rückt der "
        "Wiedergabe-Zeitpunkt fortlaufend weiter und die lesenden Datentools "
        "liefern bei jedem Aufruf einen anderen Ausschnitt"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt running, running_before, delay_ms, "
        "delay_ms_before, speed, toggled, delay_changed, current_date, "
        "status_code und status_text"
    ),
    params=(
        Param("running", bool, description="true startet, false hält an; ohne Angabe unverändert"),
        Param(
            "speed",
            str,
            description="Stufe wie '5x'/'1x' oder Verzögerung in ms (100/143/200/300/1000/2000/3000/5000/10000)",
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def replay_set_autoplay(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    running = overrides.get("running")
    if running is not None and not isinstance(running, bool):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "running ist optional, muss aber true oder false sein"},
        )

    speed = overrides.get("speed")
    delay_ms = None
    if speed is not None:
        delay_ms = resolve_speed(speed)
        if delay_ms is None:
            return build_result(
                False,
                "invalid_parameter",
                data={
                    "detail": (
                        f"'{speed}' ist keine bekannte Geschwindigkeit -- zulaessig sind "
                        f"{', '.join(SPEED_STEPS)} oder die Werte in ms: "
                        f"{', '.join(str(v) for v in DELAY_VALUES)}"
                    ),
                    "valid_speeds": list(SPEED_STEPS),
                },
            )

    if running is None and delay_ms is None:
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "mindestens eines von running/speed ist noetig -- sonst gibt es nichts zu setzen"},
        )

    # Abgesenkte Bereitschaftsstufe -- dieses Tool ist
    # der Weg, ein laufendes Abspielen ANZUHALTEN (running=False) oder zu
    # verlangsamen. Waehrend es laeuft, waechst die Bar-Anzahl fortlaufend und
    # wird nie stabil; die strenge Stufe sperrte gemessen genau die Aufrufe aus,
    # die die Bewegung haetten beenden sollen.
    client, _config, failure = await resolve_chart_client(
        overrides, config=config, require_stable_bars=False
    )
    if failure is not None:
        return failure

    expression = render_js(
        "replay_set_autoplay",
        RUNNING="null" if running is None else ("true" if running else "false"),
        DELAY_MS="null" if delay_ms is None else str(delay_ms),
    )

    async with chart_lock():
        result = await client.evaluate(
            expression, await_promise=True, timeout=AUTOPLAY_TIMEOUT_SECONDS
        ) or {}

    if not result.get("ok"):
        reason = result.get("reason") or "replay_autoplay_failed"
        warnings = []
        if reason == "replay_at_end":
            # Kein Fehler der Mechanik: in der Gegenwart gibt es nichts
            # abzuspielen. Der Aufrufer braucht den naechsten Schritt, nicht
            # eine Fehlermeldung aus der Seite.
            warnings.append(
                "Die Wiedergabe steht am Ende der Aufzeichnung -- abzuspielen "
                "gibt es dort nichts. Erst mit tv_replay_reset_to_start "
                "zurueckspringen oder mit tv_replay_start neu setzen."
            )
        return build_result(
            False,
            reason,
            data={"detail": result.get("error", "")},
            warnings=warnings,
        )

    before = result.get("before") or {}
    measured_delay = result.get("delay_ms")
    # Die Beschriftung aus dem gemessenen Wert ableiten, nicht aus dem
    # angeforderten -- sonst behauptet das Ergebnis eine Stufe, die gar nicht
    # gesetzt wurde.
    speed_label = next((k for k, v in SPEED_STEPS.items() if v == measured_delay), None)

    data = {
        "running": result.get("running"),
        "running_before": before.get("running"),
        "delay_ms": measured_delay,
        "delay_ms_before": before.get("delay_ms"),
        "speed": speed_label,
        "toggled": bool(result.get("toggled")),
        "delay_changed": bool(result.get("delay_changed")),
        "current_date": iso_from_epoch(result.get("current_date_epoch")),
        "status_code": result.get("status_code"),
        "status_text": status_text(result.get("status_code")),
    }

    warnings = []
    side_effects = []
    if data["toggled"]:
        side_effects.append("abspielen_gestartet" if data["running"] else "abspielen_angehalten")
    if data["delay_changed"]:
        side_effects.append("geschwindigkeit_gesetzt")

    # Der Zielzustand ist der Zweck des Aufrufs -- wird er nicht gemessen, ist
    # er nicht eingetreten.
    if running is not None and data["running"] is not running:
        return build_result(
            False,
            "autoplay_state_not_reached",
            data=data,
            warnings=["Der gewuenschte Lauf-Zustand wurde nach dem Umschalten nicht gemessen."],
            side_effects=side_effects,
        )
    if delay_ms is not None and measured_delay != delay_ms:
        return build_result(
            False,
            "speed_not_applied",
            data=data,
            warnings=[f"Geschwindigkeit {delay_ms} ms angefordert, gemessen wurde {measured_delay} ms."],
            side_effects=side_effects,
        )

    return build_result(True, "ok", data=data, warnings=warnings, side_effects=side_effects)
