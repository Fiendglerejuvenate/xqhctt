# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Warte-Poller: Takte, Deckel, Stabilitaets-Logik -- reine Python-Logik.

Der JS-Schnappschuss selbst ist nur live pruefbar (`test_wait_live_smoke.py`);
hier steht ausschliesslich, was Python aus einer Folge von Schnappschuessen
macht: wann `chart_ready` True wird, dass ein Timeout nie wirft, und dass Takt
und Deckel exakt den festgelegten Werten entsprechen.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep

from cdp import wait
from cdp.errors import CdpEvaluationError


class SequenceClient:
    """CDP-Client-Attrappe: liefert eine vorgegebene Schnappschuss-Folge.

    Ist die Folge erschoepft, wird der letzte Wert weiter zurueckgegeben --
    fuer die Timeout-Faelle wird bewusst eine Folge uebergeben, die nie
    zweimal denselben Wert in Folge liefert.
    """

    def __init__(self, snapshots: list[dict]) -> None:
        self._snapshots = snapshots
        self.calls = 0

    async def evaluate(self, _expression: str, **_kwargs) -> dict:
        index = min(self.calls, len(self._snapshots) - 1)
        self.calls += 1
        return self._snapshots[index]


def _ready_snapshot(symbol: str = "BINANCE:BTCUSDT", loading: bool = False, bar_count=700) -> dict:
    return {"ready_api": True, "loading": loading, "symbol": symbol, "bar_count": bar_count}


def _render_snapshot(symbol="BINANCE:BTCUSDT", resolution="1D", canvas_signature="630x1048:16") -> dict:
    return {"ready_api": True, "symbol": symbol, "resolution": resolution, "canvas_signature": canvas_signature}


# -- Takte und Deckel exakt wie festgelegt ----------------------------------


def test_ready_poller_takt_und_deckel() -> None:
    assert wait.READY_INTERVAL_SECONDS == 0.2
    assert wait.READY_TIMEOUT_SECONDS == 10.0
    assert wait.READY_STABLE_ROUNDS == 2


def test_render_poller_takt_und_deckel() -> None:
    assert wait.RENDER_INTERVAL_SECONDS == 0.2
    assert wait.RENDER_TIMEOUT_SECONDS == 5.0
    assert wait.RENDER_STABLE_ROUNDS == 3


# -- wait_for_chart_ready -----------------------------------------------------


def test_wait_for_chart_ready_wird_fertig_sobald_bar_count_zweimal_stabil_ist() -> None:
    client = SequenceClient(
        [
            _ready_snapshot(bar_count=698),
            _ready_snapshot(bar_count=699),
            _ready_snapshot(bar_count=700),
            _ready_snapshot(bar_count=700),  # zweite gleiche Zahl in Folge -> stabil
        ]
    )
    sleeper = RecordingSleep()
    result = asyncio.run(wait.wait_for_chart_ready(client, sleep=sleeper))
    assert result["chart_ready"] is True
    assert result["bar_count"] == 700
    assert result["rounds"] == 4
    assert len(sleeper.calls) == 3


def test_wait_for_chart_ready_liefert_false_statt_zu_werfen_wenn_es_nie_stabil_wird() -> None:
    """Bar-Anzahl steigt jede Runde -- wird nie zweimal in Folge gleich."""
    growing = [_ready_snapshot(bar_count=700 + i) for i in range(200)]
    client = SequenceClient(growing)
    sleeper = RecordingSleep()
    result = asyncio.run(wait.wait_for_chart_ready(client, sleep=sleeper))
    assert result["chart_ready"] is False
    expected_rounds = int(wait.READY_TIMEOUT_SECONDS / wait.READY_INTERVAL_SECONDS) + 1
    assert result["rounds"] == expected_rounds
    assert len(sleeper.calls) == expected_rounds - 1


def test_wait_for_chart_ready_zaehlt_spinner_und_fehlendes_symbol_nicht_als_gueltig() -> None:
    client = SequenceClient(
        [
            _ready_snapshot(loading=True, bar_count=700),  # Spinner noch da
            _ready_snapshot(symbol=None, bar_count=700),  # Symbol fehlt noch
            _ready_snapshot(bar_count=700),
            _ready_snapshot(bar_count=700),
        ]
    )
    sleeper = RecordingSleep()
    result = asyncio.run(wait.wait_for_chart_ready(client, sleep=sleeper))
    assert result["chart_ready"] is True
    assert result["rounds"] == 4  # erst ab dem gueltigen Schnappschuss zaehlt Stabilitaet


def test_wait_for_chart_ready_wirft_nicht_bei_cdp_fehler_waehrend_des_pollens() -> None:
    """Ein JS-Fehler mitten im Aufbau ist kein Abbruch, sondern ein ungueltiger Schnappschuss."""

    class FlakyClient:
        def __init__(self) -> None:
            self.calls = 0

        async def evaluate(self, _expression: str, **_kwargs) -> dict:
            self.calls += 1
            if self.calls <= 2:
                raise CdpEvaluationError("window.TradingViewApi noch nicht initialisiert")
            return _ready_snapshot(bar_count=700)

    client = FlakyClient()
    sleeper = RecordingSleep()
    result = asyncio.run(wait.wait_for_chart_ready(client, sleep=sleeper, timeout=1.0, interval=0.1))
    assert result["chart_ready"] is True
    assert client.calls == 4  # 2 Fehlversuche + 2 gleiche gueltige Schnappschuesse


# -- wait_for_chart_render -----------------------------------------------------


def test_wait_for_chart_render_wird_fertig_sobald_dreimal_stabil() -> None:
    client = SequenceClient(
        [
            _render_snapshot(canvas_signature="a"),
            _render_snapshot(canvas_signature="b"),
            _render_snapshot(canvas_signature="c"),
            _render_snapshot(canvas_signature="c"),
            _render_snapshot(canvas_signature="c"),
        ]
    )
    sleeper = RecordingSleep()
    result = asyncio.run(wait.wait_for_chart_render(client, sleep=sleeper))
    assert result["chart_ready"] is True
    assert result["rounds"] == 5


def test_wait_for_chart_render_liefert_false_statt_zu_werfen_wenn_es_nie_stabil_wird() -> None:
    never_stable = [_render_snapshot(canvas_signature=f"sig-{i}") for i in range(200)]
    client = SequenceClient(never_stable)
    sleeper = RecordingSleep()
    result = asyncio.run(wait.wait_for_chart_render(client, sleep=sleeper))
    assert result["chart_ready"] is False
    expected_rounds = int(wait.RENDER_TIMEOUT_SECONDS / wait.RENDER_INTERVAL_SECONDS) + 1
    assert result["rounds"] == expected_rounds


def test_wait_for_chart_render_verlangt_stabilitaet_von_symbol_aufloesung_und_canvas_gemeinsam() -> None:
    """Nur der Canvas gleich, Symbol wechselt noch -- zaehlt nicht als stabil."""
    client = SequenceClient(
        [
            _render_snapshot(symbol="A", canvas_signature="x"),
            _render_snapshot(symbol="B", canvas_signature="x"),
            _render_snapshot(symbol="B", canvas_signature="x"),
            _render_snapshot(symbol="B", canvas_signature="x"),
        ]
    )
    sleeper = RecordingSleep()
    result = asyncio.run(wait.wait_for_chart_render(client, sleep=sleeper))
    assert result["chart_ready"] is True
    assert result["symbol"] == "B"
    assert result["rounds"] == 4
