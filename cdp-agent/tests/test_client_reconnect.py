# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Reconnect und Backoff — der CDP-Vorteil: ein erneutes Verbinden an dieselbe
Target-URL genuegt.

Diese Tests pruefen die Python-Seite davon: Abbruch fuehrt zu Reconnect statt
Absturz, die Pausen folgen der Politik, und nach erschoepften Versuchen kommt
ein klarer Fehler statt eines haengenden Aufrufs.
"""

from __future__ import annotations

import asyncio

import pytest
from conftest import FakeWebSocket, RecordingSleep, connector_for, wait_until

from cdp.client import CdpClient
from cdp.errors import CdpConnectionError
from cdp.retry import RetryPolicy

WS_URL = "ws://127.0.0.1:9222/devtools/page/AAAA1111"


def test_abbruch_zwischen_zwei_aufrufen_fuehrt_zu_reconnect() -> None:
    async def scenario() -> None:
        first, second = FakeWebSocket(), FakeWebSocket()
        sleep = RecordingSleep()
        client = CdpClient(WS_URL, connector=connector_for(first, second), sleep=sleep)

        pending = asyncio.create_task(client.call("Browser.getVersion"))
        await wait_until(lambda: len(first.sent) == 1)
        await first.push({"id": first.requests()[0]["id"], "result": {"runde": 1}})
        assert (await asyncio.wait_for(pending, timeout=2)) == {"runde": 1}

        # Gegenstelle bricht weg — der Client merkt das ueber den Lesevorgang.
        await first.drop()
        await wait_until(lambda: not client.connected)

        pending = asyncio.create_task(client.call("Browser.getVersion"))
        await wait_until(lambda: len(second.sent) == 1)
        await second.push({"id": second.requests()[0]["id"], "result": {"runde": 2}})
        assert (await asyncio.wait_for(pending, timeout=2)) == {"runde": 2}

        # Erfolgreiches Verbinden im ersten Anlauf heisst: keine Backoff-Pause.
        assert sleep.calls == []
        await client.close()

    asyncio.run(scenario())


def test_abbruch_waehrend_eines_laufenden_aufrufs_wird_wiederholt() -> None:
    async def scenario() -> None:
        first, second = FakeWebSocket(), FakeWebSocket()
        client = CdpClient(WS_URL, connector=connector_for(first, second), sleep=RecordingSleep())

        pending = asyncio.create_task(client.call("Browser.getVersion"))
        await wait_until(lambda: len(first.sent) == 1)

        # Abbruch, waehrend die Anfrage noch offen ist.
        await first.drop()
        await wait_until(lambda: len(second.sent) == 1)
        await second.push({"id": second.requests()[0]["id"], "result": {"nach": "reconnect"}})

        assert (await asyncio.wait_for(pending, timeout=2)) == {"nach": "reconnect"}
        await client.close()

    asyncio.run(scenario())


def test_ohne_wiederholung_meldet_der_abbruch_einen_fehler() -> None:
    """Befehle mit Nebenwirkungen duerfen nicht stillschweigend doppelt laufen."""

    async def scenario() -> None:
        first, second = FakeWebSocket(), FakeWebSocket()
        client = CdpClient(WS_URL, connector=connector_for(first, second), sleep=RecordingSleep())

        pending = asyncio.create_task(
            client.call("Page.navigate", {}, retry_on_disconnect=False)
        )
        await wait_until(lambda: len(first.sent) == 1)
        await first.drop()

        with pytest.raises(CdpConnectionError):
            await asyncio.wait_for(pending, timeout=2)
        assert second.sent == [], "ohne Wiederholung darf nichts erneut gesendet werden"
        await client.close()

    asyncio.run(scenario())


def test_erschoepfte_versuche_ergeben_einen_klaren_fehler_mit_backoff() -> None:
    async def scenario() -> None:
        attempts = []

        async def failing_connector(_ws_url: str):
            attempts.append(_ws_url)
            raise ConnectionRefusedError("Zielcomputer verweigert die Verbindung")

        sleep = RecordingSleep()
        client = CdpClient(WS_URL, connector=failing_connector, sleep=sleep, retry=RetryPolicy())

        with pytest.raises(CdpConnectionError, match="nach 5 Versuchen"):
            await client.call("Browser.getVersion")

        assert len(attempts) == 5
        assert sleep.calls == [0.5, 1.0, 2.0, 4.0]

    asyncio.run(scenario())


def test_verbindung_kommt_nach_zwei_fehlversuchen_zustande() -> None:
    async def scenario() -> None:
        socket = FakeWebSocket()
        calls = {"n": 0}

        async def flaky_connector(_ws_url: str):
            calls["n"] += 1
            if calls["n"] < 3:
                raise ConnectionRefusedError("noch nicht bereit")
            return socket

        sleep = RecordingSleep()
        client = CdpClient(WS_URL, connector=flaky_connector, sleep=sleep)

        pending = asyncio.create_task(client.call("Browser.getVersion"))
        await wait_until(lambda: len(socket.sent) == 1)
        await socket.push({"id": socket.requests()[0]["id"], "result": {"da": True}})

        assert (await asyncio.wait_for(pending, timeout=2)) == {"da": True}
        assert sleep.calls == [0.5, 1.0]
        await client.close()

    asyncio.run(scenario())


def test_close_weckt_wartende_anfragen() -> None:
    async def scenario() -> None:
        socket = FakeWebSocket()
        client = CdpClient(WS_URL, connector=connector_for(socket), sleep=RecordingSleep())

        pending = asyncio.create_task(client.call("Browser.getVersion", retry_on_disconnect=False))
        await wait_until(lambda: len(socket.sent) == 1)
        await client.close()

        with pytest.raises(CdpConnectionError):
            await asyncio.wait_for(pending, timeout=2)
        assert not client.connected

    asyncio.run(scenario())
