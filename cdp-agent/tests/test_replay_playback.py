# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_replay_set_autoplay`, `tv_replay_reset_to_start`, `tv_replay_jump_to_end`
— Entscheidungslogik ohne echten Browser.

Schwerpunkt sind die drei Stellen, an denen diese Tools falsch liegen könnten:
die Geschwindigkeitsstufen (TradingView nimmt jeden Wert klaglos an, auch einen
sinnlosen), das Umschalten (die API kennt nur Toggle, das Tool aber einen
Zielzustand) und die Frage, ob der gewünschte Zustand danach wirklich gemessen
wurde.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from conftest import ScriptedClient

from tools import replay_control, replay_navigate, replay_playback

LANDED_EPOCH = 1736121599


def _patch_resolver(monkeypatch, module, client) -> None:
    # `**kwargs` schluckt `require_stable_bars` -- die anhaltenden Tools der
    # Gruppe reichen es seit dem 21.08.2026 durch. Ob sie den richtigen Wert
    # setzen, prueft nicht dieser Fake, sondern der eigene Wachtest weiter
    # unten: ein Fake, der alles schluckt, bewacht nichts.
    async def fake_resolver(overrides, *, config=None, **_kwargs):
        return client, config, None

    monkeypatch.setattr(module, "resolve_chart_client", fake_resolver)


# -- Geschwindigkeitsstufen ---------------------------------------------------


@pytest.mark.parametrize(
    "eingabe,erwartet",
    [
        ("10x", 100),
        ("5x", 200),
        ("1x", 1000),
        ("0.1x", 10000),
        ("0,5x", 2000),  # deutsches Dezimalkomma
        (" 1X ", 1000),
        (200, 200),
        ("200", 200),
    ],
)
def test_geschwindigkeit_wird_erkannt(eingabe, erwartet) -> None:
    assert replay_playback.resolve_speed(eingabe) == erwartet


@pytest.mark.parametrize("eingabe", ["2x", "schnell", 250, 0, -100, True, None, ""])
def test_geschwindigkeit_daneben_wird_abgelehnt(eingabe) -> None:
    """TradingView nimmt jeden Wert entgegen -- die Stufenpruefung liegt hier,
    sonst laege die Geschwindigkeit still neben jeder Stufe der Oberflaeche."""
    assert replay_playback.resolve_speed(eingabe) is None


def test_autoplay_weist_unbekannte_stufe_ab_ohne_browser(monkeypatch) -> None:
    client = ScriptedClient([])
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({"speed": "2x"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
    assert "10x" in result["data"]["valid_speeds"]
    assert client.expressions == []


def test_autoplay_ohne_jede_angabe_wird_abgelehnt(monkeypatch) -> None:
    client = ScriptedClient([])
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
    assert client.expressions == []


# -- Zielzustand statt Umschalten ---------------------------------------------


def test_autoplay_startet_und_meldet_die_stufe(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"running": False, "delay_ms": 1000},
                "running": True,
                "delay_ms": 200,
                "toggled": True,
                "delay_changed": True,
                "status_code": 2,
                "current_date_epoch": LANDED_EPOCH,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({"running": True, "speed": "5x"}))

    assert result["ok"] is True
    assert result["data"]["running"] is True
    assert result["data"]["delay_ms"] == 200
    assert result["data"]["speed"] == "5x"
    assert result["data"]["status_text"] == "laeuft"
    assert result["side_effects"] == ["abspielen_gestartet", "geschwindigkeit_gesetzt"]
    assert "const wanted = true;" in client.expressions[0]
    assert "const delay = 200;" in client.expressions[0]


def test_autoplay_schaltet_nicht_um_wenn_der_zustand_schon_stimmt(monkeypatch) -> None:
    """Zweimal 'running: true' darf nicht beim zweiten Mal anhalten -- die API
    kennt nur Umschalten, das Tool aber einen Zielzustand."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"running": True, "delay_ms": 1000},
                "running": True,
                "delay_ms": 1000,
                "toggled": False,
                "delay_changed": False,
                "status_code": 2,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({"running": True}))

    assert result["ok"] is True
    assert result["data"]["toggled"] is False
    assert result["side_effects"] == []


def test_autoplay_nur_geschwindigkeit_laesst_den_lauf_zustand_offen(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"running": False, "delay_ms": 200},
                "running": False,
                "delay_ms": 1000,
                "toggled": False,
                "delay_changed": True,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({"speed": "1x"}))

    assert result["ok"] is True
    assert "const wanted = null;" in client.expressions[0]
    assert result["side_effects"] == ["geschwindigkeit_gesetzt"]


def test_autoplay_wartet_auf_den_zustand_statt_auf_eine_feste_zeit() -> None:
    """Live erlebt (03.08.2026): eine erste Fassung sass nach dem Umschalten
    pauschal 400 ms ab und meldete daraufhin sporadisch
    `autoplay_state_not_reached`, obwohl das Anhalten griff -- es war nur noch
    nicht durch, als gemessen wurde. Wird das Warten wieder gegen einen festen
    Sleep getauscht, faellt dieser Waechter."""
    quelle = (Path(__file__).resolve().parent.parent / "cdp" / "js" / "replay_set_autoplay.js").read_text(
        encoding="utf-8"
    )
    assert "if (readWatched(() => replay.isAutoplayStarted()) === wanted) {" in quelle
    assert "SETTLE_MS" not in quelle


def test_autoplay_meldet_kein_ok_wenn_der_zustand_nicht_eintrat(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"running": False, "delay_ms": 1000},
                "running": False,
                "delay_ms": 1000,
                "toggled": True,
                "delay_changed": False,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({"running": True}))

    assert result["ok"] is False
    assert result["status"] == "autoplay_state_not_reached"


def test_autoplay_am_ende_der_aufzeichnung_nennt_den_ausweg(monkeypatch) -> None:
    """Live gemessen (03.08.2026): steht die Wiedergabe in der Gegenwart, wirft
    `toggleAutoplay()` "Assertion failed: Replay is not started". Anders als bei
    den Navigations-Tools reicht der Modus hier also nicht als Vorbedingung --
    und der Aufrufer bekommt den naechsten Schritt genannt statt einer
    durchgereichten Ausnahme."""
    client = ScriptedClient([{"ok": False, "reason": "replay_at_end"}])
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({"running": True}))

    assert result["ok"] is False
    assert result["status"] == "replay_at_end"
    assert any("tv_replay_reset_to_start" in w for w in result["warnings"])


def test_autoplay_ohne_laufende_wiedergabe(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "replay_not_started"}])
    _patch_resolver(monkeypatch, replay_playback, client)

    result = asyncio.run(replay_playback.replay_set_autoplay({"running": True}))

    assert result["ok"] is False
    assert result["status"] == "replay_not_started"


# -- Rücksprung an den Start --------------------------------------------------


def test_reset_springt_auf_den_gemerkten_startpunkt(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": LANDED_EPOCH + 3 * 86400, "autoplay": False},
                "start_date_epoch": LANDED_EPOCH,
                "current_date_epoch": LANDED_EPOCH,
                "arrived": True,
                "last_bar_epoch": 1736035200,
                "autoplay": False,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_reset_to_start({}))

    assert result["ok"] is True
    assert result["data"]["start_date"] == "2025-01-05T23:59:59Z"
    assert result["data"]["date_before"] == "2025-01-08T23:59:59Z"
    assert result["side_effects"] == ["wiedergabe_zurueckgesetzt"]


def test_reset_setzt_eine_sekunde_auf_gegen_die_drift(monkeypatch) -> None:
    """Live gemessen (03.08.2026): `selectDate(startpunkt)` rastet auf den
    Balken VOR dem Zeitpunkt und rutscht dabei jedes Mal eine Sekunde zurueck
    (1735689598 -> 597 -> 596), weil ein Startpunkt immer exakt auf einem
    Bar-Ende liegt. Der gemerkte Startpunkt wandert mit -- nach genuegend
    Ruecksprungen waere man einen ganzen Balken daneben. Der Aufschlag von
    einer Sekunde haelt ihn stehen und darf nicht wegoptimiert werden."""
    quelle = (Path(__file__).resolve().parent.parent / "cdp" / "js" / "replay_reset_to_start.js").read_text(
        encoding="utf-8"
    )
    assert "selectDate((startEpoch + 1) * 1000)" in quelle


def test_reset_bestaetigt_trotz_einrasten_um_eine_sekunde(monkeypatch) -> None:
    """Der Ruecksprung war korrekt, der Zeitpunkt liegt aber eine Sekunde
    daneben -- daran darf die Bestaetigung nicht scheitern."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": LANDED_EPOCH + 5 * 86400, "autoplay": False},
                "start_date_epoch": LANDED_EPOCH,
                "current_date_epoch": LANDED_EPOCH - 1,
                "arrived": True,
                "last_bar_epoch": 1736035200,
                "autoplay": False,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_reset_to_start({}))

    assert result["ok"] is True
    assert result["data"]["arrived"] is True


def test_reset_nutzt_den_gemerkten_startpunkt(monkeypatch) -> None:
    """Nach einem Sprung ans Ende verwirft TradingView seinen eigenen
    Startpunkt (gemessen: `getReplaySelectedDate()` dann null). Der Merker aus
    der Chartseite ist dann die einzige Quelle -- und genau in diesem Zustand
    braucht man 'zurueck zum Anfang' am ehesten, naemlich nach einem
    Durchlauf."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": 1754179200, "autoplay": False},
                "start_date_epoch": LANDED_EPOCH,
                "start_source": "gemerkt",
                "current_date_epoch": LANDED_EPOCH,
                "arrived": True,
                "last_bar_epoch": 1736035200,
                "autoplay": False,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_reset_to_start({}))

    assert result["ok"] is True
    assert result["data"]["start_source"] == "gemerkt"
    assert result["data"]["start_date"] == "2025-01-05T23:59:59Z"


def test_merker_liegt_in_der_seite_nicht_im_prozess() -> None:
    """Bei der CLI ist jeder Aufruf ein eigener Prozess -- ein Modul-globaler
    Merker (Muster `tools/tab_state.py`) waere zwischen `tv_replay_start` und
    `tv_replay_reset_to_start` schon wieder weg, waehrend er im MCP-Server
    ueberlebte. Beide Zugaenge muessen sich gleich verhalten, deshalb liegt der
    Merker in der Chartseite. Wird er nach Python gezogen, faellt dieser
    Waechter."""
    js = Path(__file__).resolve().parent.parent / "cdp" / "js"
    assert "window.__tvMcpReplay = { startEpoch: remembered }" in (js / "replay_start.js").read_text(
        encoding="utf-8"
    )
    assert "window.__tvMcpReplay.startEpoch" in (js / "replay_reset_to_start.js").read_text(encoding="utf-8")
    # Und beim Beenden wieder weg, sonst spraenge ein spaeterer Ruecksprung auf
    # den Startpunkt einer laengst beendeten Sitzung.
    assert "delete window.__tvMcpReplay" in (js / "replay_stop.js").read_text(encoding="utf-8")


def test_reset_ohne_bestaetigten_ruecksprung_ist_kein_ok(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": LANDED_EPOCH + 86400},
                "start_date_epoch": LANDED_EPOCH,
                "current_date_epoch": LANDED_EPOCH + 86400,
                "arrived": False,
                "autoplay": False,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_reset_to_start({}))

    assert result["ok"] is False
    assert result["status"] == "reset_not_confirmed"


def test_reset_warnt_wenn_nebenher_abgespielt_wird(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": LANDED_EPOCH + 86400, "autoplay": True},
                "start_date_epoch": LANDED_EPOCH,
                "current_date_epoch": LANDED_EPOCH,
                "arrived": True,
                "autoplay": True,
                "status_code": 2,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_reset_to_start({}))

    assert result["ok"] is True
    assert any("selbstaendig" in w for w in result["warnings"])


def test_reset_ohne_startpunkt(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "no_start_point"}])
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_reset_to_start({}))

    assert result["ok"] is False
    assert result["status"] == "no_start_point"


# -- Sprung ans Ende ----------------------------------------------------------


def test_jump_bleibt_im_modus_und_meldet_die_gegenwart(monkeypatch) -> None:
    """Zwei Zustaende, die nicht dasselbe sind -- der Fehler, den eine erste
    Fassung machte: nach dem Sprung ans Ende steht `at_past_point` auf false
    (die Wiedergabe ist in der Gegenwart), `mode_active` aber weiter auf true
    (die Leiste ist offen). Gegengeprueft ueber den Endsprung-Knopf der Leiste,
    geklickt wie ein Nutzer: danach `isReplayToolbarVisible()` true,
    `isReplayStarted()` false. Wer daraus ein Ende der Wiedergabe meldet,
    behauptet einen Zustand, den niemand gemessen hat."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": LANDED_EPOCH, "last_bar_epoch": 1736035200},
                "current_date_epoch": None,
                "last_bar_epoch": 1754179200,
                "settled": True,
                "mode_active": True,
                "at_past_point": False,
                "autoplay": False,
                "status_code": 0,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_jump_to_end({}))

    assert result["ok"] is True
    assert result["data"]["mode_active"] is True
    assert result["data"]["at_past_point"] is False
    assert result["data"]["date_before"] == "2025-01-05T23:59:59Z"
    # Kein "wiedergabe_beendet": der Modus laeuft weiter.
    assert result["side_effects"] == ["wiedergabe_ans_ende_gesprungen"]
    assert any("Gegenwartswerte" in w for w in result["warnings"])


def test_jump_meldet_keinen_hinweis_wenn_noch_in_der_vergangenheit(monkeypatch) -> None:
    """Endet die Aufzeichnung vor der Gegenwart, bleibt die Wiedergabe auf einem
    Punkt in der Vergangenheit -- dann gibt es nichts zu warnen. Dieser Fall ist
    NICHT live gemessen; deshalb liest das Tool den Zustand, statt ihn
    vorauszusetzen."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": LANDED_EPOCH},
                "current_date_epoch": LANDED_EPOCH + 10 * 86400,
                "settled": True,
                "mode_active": True,
                "at_past_point": True,
                "autoplay": False,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_jump_to_end({}))

    assert result["ok"] is True
    assert result["warnings"] == []


def test_jump_warnt_wenn_der_stand_noch_lief(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "before": {"current_date_epoch": LANDED_EPOCH},
                "current_date_epoch": 1754179200,
                "settled": False,
                "active": True,
                "autoplay": False,
                "status_code": 3,
            }
        ]
    )
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_jump_to_end({}))

    assert result["ok"] is True
    assert any("ueberholt" in w for w in result["warnings"])


def test_jump_ohne_laufende_wiedergabe(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "replay_not_started"}])
    _patch_resolver(monkeypatch, replay_navigate, client)

    result = asyncio.run(replay_navigate.replay_jump_to_end({}))

    assert result["ok"] is False
    assert result["status"] == "replay_not_started"


# -- Die abgesenkte Bereitschaftsstufe der anhaltenden Werkzeuge --------------
# Befund vom 21.08.2026: bei laufendem Autoplay waechst die Bar-Anzahl
# fortlaufend und wird nie zweimal gleich. `wait_for_chart_ready()` verlangte
# aber genau das, und deshalb scheiterten `tv_replay_stop`,
# `tv_replay_set_autoplay(running=False)` und `tv_replay_jump_to_end` alle mit
# `not_ready` -- also genau die drei Aufrufe, mit denen sich die Bewegung
# haette beenden lassen. Der Chart war ueber die Werkzeuge nicht mehr
# anzuhalten, bis die Aufzeichnung von selbst ihr Ende erreichte.
#
# Diese drei Tests sind der Wachposten davor. Sie pruefen NICHT die
# Warte-Mechanik (die hat ihre eigenen Tests in `test_wait.py`), sondern nur,
# dass das Flag ueberhaupt gesetzt wird -- die eine Zeile, deren Fehlen den
# Zustand zurueckbringt.


def _capture_require_stable_bars(monkeypatch, module, client) -> dict:
    """Faengt ab, mit welchem `require_stable_bars` das Modul seinen Client holt."""
    seen: dict = {}

    async def capturing_resolver(overrides, *, config=None, require_stable_bars=True, **_kwargs):
        seen["require_stable_bars"] = require_stable_bars
        return client, config, None

    monkeypatch.setattr(module, "resolve_chart_client", capturing_resolver)
    return seen


def test_stop_verlangt_keine_ruhende_bar_reihe(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "replay_not_started"}])
    seen = _capture_require_stable_bars(monkeypatch, replay_control, client)

    asyncio.run(replay_control.replay_stop({}))

    assert seen["require_stable_bars"] is False


def test_autoplay_verlangt_keine_ruhende_bar_reihe(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "replay_not_started"}])
    seen = _capture_require_stable_bars(monkeypatch, replay_playback, client)

    asyncio.run(replay_playback.replay_set_autoplay({"running": False}))

    assert seen["require_stable_bars"] is False


def test_jump_to_end_verlangt_keine_ruhende_bar_reihe(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "replay_not_started"}])
    seen = _capture_require_stable_bars(monkeypatch, replay_navigate, client)

    asyncio.run(replay_navigate.replay_jump_to_end({}))

    assert seen["require_stable_bars"] is False


def test_step_bars_verlangt_weiter_eine_ruhende_bar_reihe(monkeypatch) -> None:
    """Gegenprobe -- die Absenkung gilt NUR fuer die anhaltenden Werkzeuge.
    `tv_replay_step_bars` rueckt vor und liest danach den neuen Balken: dort
    ist die ruhende Bar-Reihe die Voraussetzung dafuer, dass der gelesene Wert
    etwas bedeutet. Ohne diese Gegenprobe koennte die Absenkung unbemerkt auf
    die ganze Gruppe wandern."""
    client = ScriptedClient([{"ok": False, "reason": "replay_not_started"}])
    seen = _capture_require_stable_bars(monkeypatch, replay_navigate, client)

    asyncio.run(replay_navigate.replay_step_bars({"count": 1}))

    assert seen["require_stable_bars"] is True
