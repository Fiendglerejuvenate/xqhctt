# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_replay_start`, `tv_replay_step_bars`, `tv_replay_stop` — Kontraktform,
Datumsumrechnung und Entscheidungslogik ohne echten Browser.

Ob die injizierten JS-Bausteine in der echten Seite greifen, beweist erst ein
Live-Lauf. Was hier bewiesen wird, ist die Python-Seite: dass Millisekunden
hinein- und Sekunden herauskommen, dass ein Teilerfolg kein `ok` bekommt und
dass kein Tool einen Zustand meldet, den es nicht gemessen hat.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import replay_control, replay_navigate, replay_read

# 05.01.2025 23:59:59 UTC in Sekunden -- der Wert, auf den TradingView beim
# gemessenen Lauf eingerastet ist (angefragt war der 06.01.).
LANDED_EPOCH = 1736121599
EARLIEST_EPOCH = 1502928000


def _patch_resolver(monkeypatch, module, client) -> None:
    # `**kwargs` schluckt `require_stable_bars` -- die anhaltenden Tools der
    # Gruppe reichen es seit dem 21.08.2026 durch. Ob sie den richtigen Wert
    # setzen, prueft nicht dieser Fake, sondern der eigene Wachtest weiter
    # unten: ein Fake, der alles schluckt, bewacht nichts.
    async def fake_resolver(overrides, *, config=None, **_kwargs):
        return client, config, None

    monkeypatch.setattr(module, "resolve_chart_client", fake_resolver)


# -- tv_replay_start ----------------------------------------------------------


def test_start_setzt_millisekunden_ein_und_meldet_sekunden_zurueck(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"mode_active": False, "at_past_point": False, "current_date_epoch": None},
                "requested_ms": 1736121600000.0,
                "mode_active": True,
                "at_past_point": True,
                "status_code": 3,
                "current_date_epoch": LANDED_EPOCH,
                "selected_date_epoch": LANDED_EPOCH,
                "earliest_date_epoch": EARLIEST_EPOCH,
                "bar_count": 1072,
                "last_bar_epoch": 1736035200,
                "bars_ready": True,
                "saved_session_discarded": False,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_start({"date": "2025-01-06"}))

    assert result["ok"] is True
    assert result["data"]["at_past_point"] is True
    assert result["data"]["status_text"] == "pausiert"
    # Hinein gehen Millisekunden: 06.01.2025 00:00 UTC == 1736121600000.
    assert "1736121600000.0" in client.expressions[0]
    # Heraus kommt ISO aus Sekunden -- der eingerastete Zeitpunkt, nicht der angefragte.
    assert result["data"]["current_date"] == "2025-01-05T23:59:59Z"
    assert result["data"]["requested_date"] == "2025-01-06"
    assert result["data"]["earliest_date"] == "2017-08-17T00:00:00Z"
    assert result["side_effects"] == ["wiedergabe_gestartet"]


def test_start_ohne_datum_setzt_null_literal(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"mode_active": False, "at_past_point": False},
                "mode_active": True,
                "at_past_point": True,
                "status_code": 3,
                "current_date_epoch": EARLIEST_EPOCH,
                "bar_count": 10,
                "bars_ready": True,
                "saved_session_discarded": False,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_start({}))

    assert result["ok"] is True
    assert "await replay.selectFirstAvailableDate()" in client.expressions[0]
    assert "const requested = null;" in client.expressions[0]


def test_start_meldet_verworfene_sitzung_als_nebenwirkung(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"mode_active": False, "at_past_point": False},
                "mode_active": True,
                "at_past_point": True,
                "status_code": 3,
                "current_date_epoch": LANDED_EPOCH,
                "bars_ready": True,
                "saved_session_discarded": True,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_start({"date": "2025-01-06"}))

    assert result["ok"] is True
    assert "gespeicherte_wiedergabe_verworfen" in result["side_effects"]
    assert result["data"]["saved_session_discarded"] is True


def test_start_ohne_gemessenen_replay_meldet_kein_ok(monkeypatch) -> None:
    """Der Aufruf lief durch, der Zustand ist aber nicht eingetreten."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"mode_active": False, "at_past_point": False},
                "mode_active": False,
                "at_past_point": False,
                "status_code": 0,
                "current_date_epoch": None,
                "saved_session_discarded": False,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_start({"date": "2025-01-06"}))

    assert result["ok"] is False
    assert result["status"] == "replay_not_started"
    assert result["warnings"]


def test_start_warnt_wenn_die_bar_reihe_noch_nicht_steht(monkeypatch) -> None:
    """Live gemessen (03.08.2026): nach einem Start, der den Sitzungsdialog
    wegdruecken musste, meldete der Baustein `bar_count: 0`. Der
    Wiedergabe-Zeitpunkt stand, die Reihe wurde gerade neu geladen -- ein
    sofort folgendes Datentool liest dann ins Leere. Das darf nicht als
    kommentarloses `ok` durchgehen."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"mode_active": False, "at_past_point": False},
                "mode_active": True,
                "at_past_point": True,
                "status_code": 3,
                "current_date_epoch": LANDED_EPOCH,
                "bar_count": 0,
                "last_bar_epoch": None,
                "bars_ready": False,
                "saved_session_discarded": True,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_start({"date": "2025-01-06"}))

    assert result["ok"] is True
    assert result["data"]["bars_ready"] is False
    assert any("Bar-Reihe" in w for w in result["warnings"])


def test_start_weist_unlesbares_datum_ab_ohne_browser(monkeypatch) -> None:
    client = ScriptedClient([])
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_start({"date": "sechster Januar"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
    # Kein JS abgesetzt -- die Ablehnung passiert vor jedem Chart-Zugriff.
    assert client.expressions == []


def test_start_reicht_grund_des_bausteins_durch(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "replay_not_available"}])
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_start({"date": "2025-01-06"}))

    assert result["ok"] is False
    assert result["status"] == "replay_not_available"


# -- tv_replay_step_bars ------------------------------------------------------


def test_step_geht_die_verlangte_anzahl(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "requested": 3,
                "steps_done": 3,
                "finished": False,
                "bars_not_arrived": 0,
                "start_date_epoch": LANDED_EPOCH,
                "current_date_epoch": LANDED_EPOCH + 3 * 86400,
                "start_bar_epoch": 1736035200,
                "last_bar_epoch": 1736035200 + 3 * 86400,
                "bar_count": 1075,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_step_bars({"count": 3}))

    assert result["ok"] is True
    assert result["data"]["steps_done"] == 3
    assert result["data"]["current_date"] == "2025-01-08T23:59:59Z"
    assert result["side_effects"] == ["wiedergabe_vorgerueckt"]


def test_step_teilerfolg_ist_kein_ok(monkeypatch) -> None:
    """Zwei von zehn Balken gegangen: die Strecke wird gemeldet, `ok` nicht."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "requested": 10,
                "steps_done": 2,
                "finished": True,
                "finish_detail": "Replay is finished",
                "bars_not_arrived": 0,
                "current_date_epoch": LANDED_EPOCH,
                "bar_count": 1074,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_step_bars({"count": 10}))

    assert result["ok"] is False
    assert result["status"] == "replay_finished"
    assert result["data"]["steps_done"] == 2
    assert "wiedergabe_vorgerueckt" in result["side_effects"]


def test_step_warnt_wenn_der_balken_nicht_ankam(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "requested": 2,
                "steps_done": 2,
                "finished": False,
                "bars_not_arrived": 1,
                "current_date_epoch": LANDED_EPOCH,
                "bar_count": 1074,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_step_bars({"count": 2}))

    assert result["ok"] is True
    assert any("hinterherhinken" in w for w in result["warnings"])


def test_step_ohne_count_geht_einen_balken(monkeypatch) -> None:
    client = ScriptedClient(
        [{"ok": True, "requested": 1, "steps_done": 1, "finished": False, "bars_not_arrived": 0}]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_step_bars({}))

    assert result["ok"] is True
    assert result["data"]["requested"] == 1
    assert "for (let i = 0; i < 1; i++)" in client.expressions[0]


def test_step_weist_unsinnige_anzahl_ab(monkeypatch) -> None:
    client = ScriptedClient([])
    _patch_resolver(monkeypatch, replay_navigate, client)

    for wert in (0, -5, 501, "drei", True):
        result = asyncio.run(replay_navigate.replay_step_bars({"count": wert}))
        assert result["ok"] is False, wert
        assert result["status"] == "invalid_parameter", wert
    assert client.expressions == []


def test_step_ohne_laufende_wiedergabe(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "replay_not_started"}])
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_step_bars({"count": 1}))

    assert result["ok"] is False
    assert result["status"] == "replay_not_started"


# -- tv_replay_stop -----------------------------------------------------------


def test_stop_beendet_und_misst_den_endzustand(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "was_active": True,
                "mode_active": False,
                "at_past_point": False,
                "status_code": 0,
                "before": {"mode_active": True, "at_past_point": True, "current_date_epoch": LANDED_EPOCH},
                "bars_restored": True,
                "last_bar_epoch": 1754179200,
                "bar_count": 1072,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_stop({}))

    assert result["ok"] is True
    assert result["data"]["at_past_point"] is False
    assert result["data"]["status_text"] == "aus"
    assert result["data"]["date_before"] == "2025-01-05T23:59:59Z"
    assert result["side_effects"] == ["wiedergabe_beendet"]


def test_stop_warnt_wenn_die_bar_reihe_noch_im_replay_steht(monkeypatch) -> None:
    """Live gemessen (03.08.2026): der Modus ging sofort aus, der letzte Balken
    war aber noch der der Wiedergabe (05.01.2025) -- Sekunden spaeter stand die
    Reihe wieder in der Gegenwart. Genau dieser Zwischenstand sieht wie ein
    sauberes Ergebnis aus und muss benannt werden."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "was_active": True,
                "mode_active": False,
                "at_past_point": False,
                "status_code": 0,
                "bars_restored": False,
                "before": {"mode_active": True, "at_past_point": True, "current_date_epoch": LANDED_EPOCH},
                "last_bar_epoch": 1736035200,
                "bar_count": 1075,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_stop({}))

    assert result["ok"] is True
    assert result["data"]["bars_restored"] is False
    assert any("Bar-Reihe" in w for w in result["warnings"])


def test_stop_ohne_laufende_wiedergabe_ruehrt_nichts_an(monkeypatch) -> None:
    client = ScriptedClient(
        [{"ok": True, "was_active": False, "mode_active": False, "at_past_point": False, "before": {"mode_active": False, "at_past_point": False}}]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_stop({}))

    assert result["ok"] is True
    assert result["status"] == "not_active"
    assert result["side_effects"] == []


def test_stop_meldet_kein_ok_wenn_die_wiedergabe_stehen_bleibt(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "was_active": True,
                "mode_active": True,
                "at_past_point": True,
                "status_code": 3,
                "before": {"mode_active": True, "at_past_point": True, "current_date_epoch": LANDED_EPOCH},
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_control, client)

    result = asyncio.run(replay_control.replay_stop({}))

    assert result["ok"] is False
    assert result["status"] == "replay_still_active"


# -- tv_replay_get_status -----------------------------------------------------


def test_status_reicht_die_handelssitzung_durch(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "available": True,
                "mode_active": True,
                "at_past_point": True,
                "status_code": 3,
                "autoplay": False,
                "autoplay_delay_ms": 1000,
                "current_date_epoch": LANDED_EPOCH,
                "selected_date_epoch": LANDED_EPOCH,
                "earliest_date_epoch": EARLIEST_EPOCH,
                "resolutions": ["1H", "1D"],
                "current_resolution": None,
                "auto_resolution": "1D",
                "symbol": "BINANCE:BTCUSDT",
                "chart_resolution": "1D",
                "bar_count": 1072,
                "last_bar_epoch": 1736035200,
                "trading": {
                    "currency": "USDT",
                    "position_qty": 1,
                    "position_price": 98363.61,
                    "net_profit": 0,
                    "closed_trades": 0,
                    "open_trades": 1,
                },
                "saved_session_dialog": False,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_read, client)

    result = asyncio.run(replay_read.replay_get_status({}))

    assert result["ok"] is True
    assert result["data"]["at_past_point"] is True
    assert result["data"]["status_text"] == "pausiert"
    assert result["data"]["current_date"] == "2025-01-05T23:59:59Z"
    assert result["data"]["trading"]["position_qty"] == 1
    assert result["side_effects"] == []


def test_status_warnt_bei_offenem_sitzungsdialog(monkeypatch) -> None:
    client = ScriptedClient(
        [{"ok": True, "mode_active": False, "at_past_point": False, "status_code": 0, "saved_session_dialog": True}]
    )
    _patch_resolver(monkeypatch, replay_read, client)

    result = asyncio.run(replay_read.replay_get_status({}))

    assert result["ok"] is True
    assert result["data"]["saved_session_dialog"] is True
    assert any("gespeicherten Wiedergabe" in w for w in result["warnings"])


def test_status_ohne_replay_api(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "no_replay_api"}])
    _patch_resolver(monkeypatch, replay_read, client)

    result = asyncio.run(replay_read.replay_get_status({}))

    assert result["ok"] is False
    assert result["status"] == "no_replay_api"
