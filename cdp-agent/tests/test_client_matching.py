# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""id<->response-Matching und Fehlerbehandlung — gegen gespeicherte CDP-Antworten."""

from __future__ import annotations

import asyncio

import pytest
from conftest import FakeWebSocket, connector_for, load_fixture, wait_until

from cdp.client import CdpClient
from cdp.errors import CdpEvaluationError, CdpProtocolError, CdpTimeoutError


def _client(*sockets: FakeWebSocket, **options) -> CdpClient:
    return CdpClient("ws://127.0.0.1:9222/devtools/page/AAAA1111",
                     connector=connector_for(*sockets), **options)


def test_zwanzig_parallele_requests_werden_korrekt_zugeordnet() -> None:
    """20 gleichzeitige Anfragen, Antworten in umgekehrter Reihenfolge."""

    async def scenario() -> None:
        socket = FakeWebSocket()
        client = _client(socket)
        await client.connect()

        pending = [asyncio.create_task(client.call("Runtime.evaluate", {"n": n})) for n in range(20)]
        await wait_until(lambda: len(socket.sent) == 20)

        requests = socket.requests()
        assert len({request["id"] for request in requests}) == 20, "ids muessen eindeutig sein"

        # Rueckwaerts antworten — genau hier wuerde eine Zuordnung ueber die
        # Reihenfolge statt ueber die id auffliegen.
        for request in reversed(requests):
            await socket.push({"id": request["id"], "result": {"echo": request["params"]["n"]}})

        results = await asyncio.gather(*pending)
        assert [result["echo"] for result in results] == list(range(20))
        await client.close()

    asyncio.run(scenario())


def test_antwort_auf_unbekannte_id_stoert_nicht() -> None:
    async def scenario() -> None:
        socket = FakeWebSocket()
        client = _client(socket)
        await client.connect()

        pending = asyncio.create_task(client.call("Browser.getVersion"))
        await wait_until(lambda: len(socket.sent) == 1)
        request_id = socket.requests()[0]["id"]

        await socket.push({"id": request_id + 999, "result": {"falsch": True}})
        await socket.push({"method": "Page.loadEventFired", "params": {}})
        await socket.push({"id": request_id, "result": load_fixture("browser_getversion")})

        result = await asyncio.wait_for(pending, timeout=2)
        assert result["protocolVersion"] == "1.3"
        await client.close()

    asyncio.run(scenario())


def test_error_antwort_wird_zur_ausnahme() -> None:
    async def scenario() -> None:
        socket = FakeWebSocket()
        client = _client(socket)
        await client.connect()

        pending = asyncio.create_task(client.call("Browser.getVersion"))
        await wait_until(lambda: len(socket.sent) == 1)
        await socket.push(
            {
                "id": socket.requests()[0]["id"],
                "error": {"code": -32601, "message": "'Browser.getVersion' wasn't found"},
            }
        )
        with pytest.raises(CdpProtocolError, match="wasn't found"):
            await asyncio.wait_for(pending, timeout=2)
        await client.close()

    asyncio.run(scenario())


def test_ausbleibende_antwort_laeuft_in_den_timeout() -> None:
    async def scenario() -> None:
        socket = FakeWebSocket()
        client = _client(socket)
        await client.connect()
        with pytest.raises(CdpTimeoutError):
            await client.call("Runtime.evaluate", {}, timeout=0.05)
        # Der Wartestand muss danach leer sein, sonst leckt jeder Timeout Speicher.
        assert client._pending == {}
        await client.close()

    asyncio.run(scenario())


def test_evaluate_liefert_den_wert_und_meldet_js_ausnahmen() -> None:
    async def scenario() -> None:
        socket = FakeWebSocket()
        client = _client(socket)
        await client.connect()

        ok = asyncio.create_task(client.evaluate("typeof window['TradingViewApi'] !== 'undefined'"))
        await wait_until(lambda: len(socket.sent) == 1)
        request = socket.requests()[0]
        assert request["params"]["returnByValue"] is True
        await socket.push({"id": request["id"], "result": load_fixture("runtime_evaluate_true")})
        assert await asyncio.wait_for(ok, timeout=2) is True

        failing = asyncio.create_task(client.evaluate("window.nichts.symbol"))
        await wait_until(lambda: len(socket.sent) == 2)
        await socket.push(
            {
                "id": socket.requests()[1]["id"],
                "result": load_fixture("runtime_evaluate_exception"),
            }
        )
        with pytest.raises(CdpEvaluationError, match="TypeError"):
            await asyncio.wait_for(failing, timeout=2)
        await client.close()

    asyncio.run(scenario())
