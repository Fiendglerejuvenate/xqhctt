"""Nachweis der Serialisierung durch das Chart-Lock.

Es gibt noch kein echtes symbolwechselndes Tool -- das Chart-Lock baut nur das
Fundament (Notizen, Entscheidung 3). Das Pruefmittel ist ein fiktives Tool,
das ausschliesslich hier lebt: ein gemeinsamer Chart-Zustand (ein `dict`, statt
eines echten CDP-Clients -- das Lock selbst kennt CDP nicht) und ein
Aufruf-Protokoll, in das jede Phase eingetragen wird.
"""

from __future__ import annotations

import asyncio

import pytest

from tools.chart_lock import chart_lock


class CallLog:
    """Protokolliert jede Phase eines fiktiven Symbolwechsels in Ablaufreihenfolge."""

    def __init__(self) -> None:
        self.entries: list[tuple[str, str]] = []

    def record(self, caller: str, phase: str) -> None:
        self.entries.append((caller, phase))


def _has_interleaving(entries: list[tuple[str, str]]) -> bool:
    """True, wenn ein Aufrufer auftaucht, nachdem bereits zu einem anderen gewechselt wurde
    und *danach* wieder zurueckgewechselt wird -- also kein zusammenhaengender Block je Aufrufer."""
    seen_and_left: set[str] = set()
    current: str | None = None
    for caller, _phase in entries:
        if caller != current:
            if current is not None:
                seen_and_left.add(current)
            if caller in seen_and_left:
                return True
            current = caller
    return False


async def _fake_symbol_switching_tool(
    log: CallLog,
    caller: str,
    symbol: str,
    chart_state: dict,
    *,
    use_lock: bool,
    fail: bool = False,
) -> dict:
    """Simuliert ein Tool, das den Chart dauerhaft auf ein neues Symbol umschaltet
    (kein Rueckstellen wie `data_get_symbol_quote_by_chart_switch`, -- das waere ein anderer Fall). Zwischen
    den Phasen liegt ein `asyncio.sleep(0)`, das der Event-Loop nutzen kann, um den
    jeweils anderen Task laufen zu lassen, sofern kein Lock das verhindert."""

    async def _body() -> dict:
        log.record(caller, "start")
        await asyncio.sleep(0)
        chart_state["symbol"] = symbol
        log.record(caller, "set_symbol")
        await asyncio.sleep(0)
        if fail:
            log.record(caller, "fail")
            raise RuntimeError(f"{caller} scheitert absichtlich mitten im Lauf")
        log.record(caller, "done")
        return {"caller": caller, "symbol": symbol}

    if use_lock:
        async with chart_lock():
            return await _body()
    return await _body()


# -- Rot-Nachweis: ohne Lock verschachteln sich zwei Aufrufe tatsaechlich ----


def test_ohne_lock_verschachteln_sich_zwei_gleichzeitige_aufrufe_real() -> None:
    """Zeigt, wogegen das Lock schuetzt -- beobachtet, nicht behauptet.

    Ohne `chart_lock()` laufen beide Tasks unserialisiert; die beiden
    `asyncio.sleep(0)`-Punkte im fiktiven Tool geben dem jeweils anderen Task
    genug Gelegenheit, dazwischenzufunken.
    """
    log = CallLog()
    chart_state = {"symbol": None}

    async def scenario() -> None:
        await asyncio.gather(
            _fake_symbol_switching_tool(log, "A", "AAPL", chart_state, use_lock=False),
            _fake_symbol_switching_tool(log, "B", "MSFT", chart_state, use_lock=False),
        )

    asyncio.run(scenario())
    assert _has_interleaving(log.entries), (
        "Erwartete Verschachtelung ohne Lock ist ausgeblieben -- Protokoll: " f"{log.entries}"
    )


# -- Mit Lock laufen zwei gleichzeitige Aufrufe nachweislich nacheinander ---------------


def test_mit_lock_laufen_zwei_gleichzeitige_aufrufe_nacheinander() -> None:
    log = CallLog()
    chart_state = {"symbol": None}

    async def scenario() -> tuple[dict, dict]:
        return await asyncio.gather(
            _fake_symbol_switching_tool(log, "A", "AAPL", chart_state, use_lock=True),
            _fake_symbol_switching_tool(log, "B", "MSFT", chart_state, use_lock=True),
        )

    results = asyncio.run(scenario())

    assert not _has_interleaving(log.entries), f"Protokoll verschachtelt trotz Lock: {log.entries}"

    # Der Chart steht auf dem Symbol des zuletzt FERTIG gewordenen Aufrufs.
    last_done_caller = next(caller for caller, phase in reversed(log.entries) if phase == "done")
    last_symbol = next(r["symbol"] for r in results if r["caller"] == last_done_caller)
    assert chart_state["symbol"] == last_symbol
    # Keine Mischung: das Endsymbol ist eines der beiden, nicht z. B. leer/None.
    assert chart_state["symbol"] in {"AAPL", "MSFT"}


# -- Ein mitten im Lauf scheiternder Aufruf gibt das Lock frei ----------------


def test_verklemmen_ohne_try_finally_ist_der_grund_fuer_async_with() -> None:
    """Vorstufe: zeigt, dass ein *manuelles* acquire()/release()
    ohne Schutz bei einer Ausnahme tatsaechlich haengen bleibt -- der Rot-Nachweis
    dafuer wurde vor dem Bau einmal separat als Wegwerf-Skript beobachtet.
    Dieser Test belegt dieselbe Aussage dauerhaft, aber ohne
    den eigentlichen Produktionscode: mit `pytest.raises`/`wait_for` auf einer
    lokalen, bewusst ungeschuetzten Lock-Nutzung."""

    async def scenario() -> str:
        naked_lock = asyncio.Lock()
        await naked_lock.acquire()
        try:
            raise RuntimeError("scheitert, ohne das Lock freizugeben")
        except RuntimeError:
            pass  # Lock bleibt absichtlich gehalten -- kein finally, kein `async with`

        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(naked_lock.acquire(), timeout=0.2)
        return "verklemmt wie erwartet"

    assert asyncio.run(scenario()) == "verklemmt wie erwartet"


def test_ein_mitten_im_lauf_scheiternder_aufruf_gibt_das_lock_frei() -> None:
    """Der eigentliche Nachweis, gegen `chart_lock()` (mit `async with`, kein Verklemmen)."""
    log = CallLog()
    chart_state = {"symbol": None}

    async def scenario() -> dict:
        with pytest.raises(RuntimeError, match="scheitert absichtlich"):
            await _fake_symbol_switching_tool(
                log, "A", "AAPL", chart_state, use_lock=True, fail=True
            )
        # Kommt B durch das Lock, obwohl A mitten im Lauf gescheitert ist? Ein
        # `wait_for` mit kurzer Frist macht ein tatsaechliches Verklemmen sichtbar
        # (Timeout) statt den Test einfach haengen zu lassen.
        return await asyncio.wait_for(
            _fake_symbol_switching_tool(log, "B", "MSFT", chart_state, use_lock=True),
            timeout=2.0,
        )

    result = asyncio.run(scenario())
    assert result == {"caller": "B", "symbol": "MSFT"}
    assert chart_state["symbol"] == "MSFT"
    assert ("A", "fail") in log.entries
    assert ("B", "done") in log.entries
