# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tv_replay_start`, `tv_replay_step_bars`, `tv_replay_stop`.

Alle drei verändern den gemeinsamen Chart-Zustand und nehmen deshalb das
Chart-Lock. Sie sind die weitreichendsten Schreibzugriffe der Suite: **im
Wiedergabe-Modus endet `mainSeries().bars()` am Wiedergabe-Zeitpunkt statt in
der Gegenwart** (gemessen 03.08.2026). `tv_data_get_ohlcv`,
`tv_data_get_symbol_quote_by_chart_switch`, `tv_data_get_indicator_values` und
die Strategie-Tester-Tools liefern danach Vergangenheitswerte, ohne dass am
Aufruf etwas anders aussieht. Erkennbar ist der Zustand über
`tv_replay_get_status` und `tv_chart_get_state`.

Der Klickweg wird nicht gebraucht: `selectDate()` schaltet den Modus selbst
ein. Wiedergabe-Knopf und blaue Startlinie kommen in dieser Gruppe nicht vor.

Verifikation wie in `chart_control.py`: nicht dem schreibenden Aufruf glauben,
sondern den Zustand danach messen. Die Wartepunkte liegen dabei in den
JS-Bausteinen, weil dort auf den Balken gewartet werden kann, ohne für jede
Runde einen CDP-Umlauf zu bezahlen.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import require_finite

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .registry import Param, SmokeCall, SmokeSkip, tool
from .replay_common import DateParseError, iso_from_epoch, parse_date_to_ms, status_text

# Zeitzuschlaege fuer die CDP-Antwort: die Bausteine warten selbst auf den
# gemessenen Zustand (8 s beim Start, 3 s je Balken, 6 s beim Beenden). Der
# Timeout muss darueber liegen, sonst bricht die Verbindung ab, waehrend die
# Seite noch korrekt arbeitet.
START_TIMEOUT_SECONDS = 30.0
STOP_TIMEOUT_SECONDS = 20.0
STEP_BASE_SECONDS = 15.0
STEP_PER_BAR_SECONDS = 3.5

# Obergrenze fuer `count`. Kein Werturteil ueber sinnvolle Schrittweiten,
# sondern die Laufzeitgrenze eines einzelnen CDP-Aufrufs: darueber gehoert der
# Lauf auf mehrere Aufrufe verteilt, damit ein Abbruch nicht die ganze Strecke
# kostet.
MAX_STEP_COUNT = 500


@tool(
    name="tv_replay_start",
    description=(
        "Startet die Balkenwiedergabe an einem Zeitpunkt. 'date' nimmt ISO-8601 "
        "(z. B. '2025-01-06' oder '2025-01-06T14:30:00Z'); ohne Zeitzone gilt "
        "UTC. Ohne 'date' beginnt die Wiedergabe am frühesten verfügbaren "
        "Zeitpunkt. Der Wiedergabe-Modus wird dabei selbst eingeschaltet -- kein "
        "Klick auf den Wiedergabe-Knopf, kein Setzen der blauen Startlinie "
        "nötig. TradingView rastet auf den Balken ein, der VOR dem Zeitpunkt "
        "endet (gemessen: 06.01.2025 00:00 UTC angefragt, 05.01. 23:59:59 "
        "gesetzt); 'requested_date' und 'current_date' stehen beide im Ergebnis. "
        "Der Startpunkt wird in die Bildmitte gerückt, damit rechts Platz für "
        "die kommenden Kerzen bleibt -- der Zoom bleibt dabei unverändert. "
        "ACHTUNG, weitreichende Folge: solange die Wiedergabe läuft, endet die "
        "Bar-Reihe am Wiedergabe-Zeitpunkt -- tv_data_get_ohlcv, "
        "tv_data_get_indicator_values, tv_data_get_symbol_quote_by_chart_switch "
        "und die Strategie-Tester-Tools liefern dann Vergangenheitswerte, ohne "
        "dass am Aufruf etwas anders aussieht. Beendet wird mit tv_replay_stop. "
        "Wirkt auf das aktive Chart-Feld."
    ),
    side_effects=(
        "versetzt den gemeinsamen Chart-Zustand in den Wiedergabe-Modus: die "
        "Bar-Reihe endet danach am Wiedergabe-Zeitpunkt statt in der Gegenwart "
        "und alle lesenden Datentools liefern Vergangenheitswerte; verschiebt "
        "zusätzlich die Ansicht, damit der Startpunkt mittig steht (der Zoom "
        "bleibt); steht der "
        "Dialog einer gespeicherten Wiedergabe-Sitzung im Weg, wird 'Neu "
        "starten' gewählt (der gespeicherte Fortschritt geht damit verloren) -- "
        "sonst würde der angeforderte Zeitpunkt still überschrieben"
    ),
    smoke=SmokeSkip(
        reason=(
            "würde den Chart im Sammel-Konformitätslauf in die Vergangenheit "
            "versetzen und alle danach aufgerufenen Datentools unbemerkt auf "
            "Vergangenheitswerte umstellen -- tv_replay_start läuft nur gezielt"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt mode_active, at_past_point, status_code, status_text, "
        "requested_date, current_date, selected_date, earliest_date, bar_count, "
        "last_bar_time, bars_ready, view_centered, right_offset, visible_bars, "
        "autoplay, was_active_before und saved_session_discarded"
    ),
    params=(
        Param(
            "date",
            str,
            description=(
                "Startzeitpunkt als ISO-8601 (UTC, wenn ohne Zeitzone); ohne "
                "Angabe der frühest verfügbare Zeitpunkt"
            ),
        ),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def replay_start(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    date_text = overrides.get("date")
    start_literal = "null"
    if date_text is not None:
        try:
            start_ms = require_finite(parse_date_to_ms(date_text))
        except DateParseError as exc:
            return build_result(False, "invalid_parameter", data={"detail": str(exc)})
        start_literal = repr(start_ms)

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    expression = render_js("replay_start", START_MS=start_literal)

    async with chart_lock():
        result = await client.evaluate(
            expression, await_promise=True, timeout=START_TIMEOUT_SECONDS
        ) or {}

    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason") or "replay_start_failed",
            data={"detail": result.get("error", ""), "requested_date": date_text},
        )

    before = result.get("before") or {}
    side_effects = []
    if result.get("saved_session_discarded"):
        side_effects.append("gespeicherte_wiedergabe_verworfen")

    data = {
        # Zwei Zustaende, die nicht dasselbe sind (gemessen 03.08.2026):
        # `mode_active` = Wiedergabe-Modus eingeschaltet (Leiste offen),
        # `at_past_point` = steht auf einem Zeitpunkt VOR der Gegenwart. Nur das
        # zweite bedeutet, dass die Datentools Vergangenheitswerte liefern.
        "mode_active": bool(result.get("mode_active")),
        "at_past_point": bool(result.get("at_past_point")),
        "status_code": result.get("status_code"),
        "status_text": status_text(result.get("status_code")),
        "requested_date": date_text,
        "current_date": iso_from_epoch(result.get("current_date_epoch")),
        "selected_date": iso_from_epoch(result.get("selected_date_epoch")),
        "earliest_date": iso_from_epoch(result.get("earliest_date_epoch")),
        "bar_count": result.get("bar_count"),
        "last_bar_time": iso_from_epoch(result.get("last_bar_epoch")),
        "bars_ready": bool(result.get("bars_ready")),
        "view_centered": bool(result.get("view_centered")),
        "right_offset": result.get("right_offset"),
        "visible_bars": result.get("visible_bars"),
        "autoplay": result.get("autoplay"),
        "was_active_before": before.get("mode_active"),
        "saved_session_discarded": bool(result.get("saved_session_discarded")),
    }

    warnings = []
    # Laeuft das Abspielen, rueckt der Zeitpunkt weiter, waehrend gemessen wird
    # -- gemeldet wird dann ein Stand, der beim Ankommen schon ueberholt ist
    # (live erlebt am 03.08.2026: gesetzt 01.01.2025, gemeldet 24.12.2025, weil
    # nebenher mit 5x abgespielt wurde). Angehalten wird NICHT: das Anhalten
    # ist ein eigener Befehl (`tv_replay_set_autoplay`), den der Aufrufer gibt.
    if data["autoplay"]:
        warnings.append(
            "Die Wiedergabe spielt selbstaendig weiter -- der gemeldete "
            "Zeitpunkt kann bereits ueberholt sein. Anhalten mit "
            "tv_replay_set_autoplay."
        )
    # Live gemessen: nach einem Start, der den Sitzungsdialog wegdruecken
    # musste, war die Bar-Reihe noch leer. Der Wiedergabe-Zeitpunkt steht dann
    # zwar, ein sofort folgendes Datentool liest aber ins Leere.
    if not data["bars_ready"]:
        warnings.append(
            "Die Bar-Reihe war nach dem Start noch nicht aufgebaut -- lesende "
            "Datentools brauchen einen Moment oder liefern noch den alten Stand."
        )

    if not data["at_past_point"] or data["current_date"] is None:
        # Der Aufruf lief durch, der Zustand ist aber nicht eingetreten --
        # gemeldet wird der gemessene Zustand, nicht der erwartete.
        return build_result(
            False,
            "replay_not_started",
            data=data,
            warnings=warnings
            + ["Wiedergabe-Modus wurde nach dem Startbefehl nicht als aktiv gemessen."],
            side_effects=side_effects,
        )

    side_effects.append("wiedergabe_gestartet")
    if data["view_centered"]:
        side_effects.append("ansicht_zentriert")
    return build_result(True, "ok", data=data, warnings=warnings, side_effects=side_effects)



@tool(
    name="tv_replay_stop",
    description=(
        "Beendet die Balkenwiedergabe -- schaltet also den Wiedergabe-Modus aus, "
        "schließt die Leiste und stellt den Chart auf die Gegenwart zurück. "
        "Damit endet auch der Nebeneffekt auf alle Datentools. Maßgeblich ist "
        "der MODUS, nicht der Wiedergabe-Punkt: nach einem Sprung ans Ende steht "
        "die Wiedergabe zwar in der Gegenwart, läuft aber weiter -- auch dann "
        "beendet dieses Tool sie. Ist der Modus bereits aus, meldet es ok mit "
        "status 'not_active' und rührt nichts an. Der Endzustand wird gemessen (Wiedergabe inaktiv, Leiste "
        "geschlossen), nicht behauptet. Abzugrenzen von einem Sprung ans Ende "
        "der Aufzeichnung: dieses Tool verlässt den Wiedergabe-Modus."
    ),
    side_effects=(
        "beendet den Wiedergabe-Modus des gemeinsamen Chart-Zustands; die "
        "Bar-Reihe reicht danach wieder bis in die Gegenwart"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt mode_active, at_past_point, was_active_before, "
        "status_code, status_text, bars_restored, last_bar_time, bar_count und date_before"
    ),
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def replay_stop(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    # Seit 21.08.2026 abgesenkte Bereitschaftsstufe. Dieses Tool HAELT
    # die Wiedergabe an -- es darf deshalb nicht darauf warten, dass die
    # Bar-Reihe zur Ruhe kommt: bei laufender Automatik tut sie das nie, und
    # gemessen war der einzige Weg aus dem Abspielen dadurch versperrt.
    client, _config, failure = await resolve_chart_client(
        overrides, config=config, require_stable_bars=False
    )
    if failure is not None:
        return failure

    expression = render_js("replay_stop")

    async with chart_lock():
        result = await client.evaluate(
            expression, await_promise=True, timeout=STOP_TIMEOUT_SECONDS
        ) or {}

    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason") or "replay_stop_failed",
            data={"detail": result.get("error", "")},
        )

    before = result.get("before") or {}
    data = {
        "mode_active": bool(result.get("mode_active")),
        "at_past_point": bool(result.get("at_past_point")),
        "was_active_before": bool(result.get("was_active")),
        "status_code": result.get("status_code"),
        "status_text": status_text(result.get("status_code")),
        "last_bar_time": iso_from_epoch(result.get("last_bar_epoch")),
        "bar_count": result.get("bar_count"),
        "bars_restored": bool(result.get("bars_restored")),
        "date_before": iso_from_epoch(before.get("current_date_epoch")),
    }

    if not data["was_active_before"]:
        return build_result(True, "not_active", data=data)

    if data["mode_active"]:
        return build_result(
            False,
            "replay_still_active",
            data=data,
            warnings=["Wiedergabe war nach dem Beenden-Befehl weiterhin als aktiv gemessen."],
        )

    warnings = []
    # Der Modus geht sofort aus, die Bar-Reihe folgt spaeter (live gemessen).
    # Ohne diesen Vorbehalt meldete das Tool "beendet" und im selben Atemzug
    # den letzten Balken der Wiedergabe -- ein Stand, der Sekunden spaeter
    # nicht mehr galt.
    if not data["bars_restored"]:
        warnings.append(
            "Die Bar-Reihe reichte beim Lesen noch nicht ueber den "
            "Wiedergabe-Zeitpunkt hinaus -- 'last_bar_time' ist noch der Stand "
            "der Wiedergabe, nicht der Gegenwart."
        )

    return build_result(
        True, "ok", data=data, warnings=warnings, side_effects=["wiedergabe_beendet"]
    )
