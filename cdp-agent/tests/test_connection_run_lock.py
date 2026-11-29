# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`cdp.connection.get_client()` nimmt das Chart-Zustands-Schloss.

Alle uebrigen Mock-Tests im Projekt ersetzen `connection.get_client` komplett
durch eine Attrappe (`monkeypatch.setattr(connection, "get_client", ...)`) --
diese Datei ist die einzige, die die ECHTE Funktion aufruft, mit einer
Attrappe nur fuer `CdpClient` selbst (kein echter WebSocket). Nur so laesst
sich belegen, dass `get_client()` das Schloss tatsaechlich nimmt/gibt, ohne
gegen einen echten Browser zu laufen.
"""

from __future__ import annotations

import asyncio
import msvcrt

import pytest

from cdp import connection, run_lock


class _FakeCdpClient:
    """Ersetzt den echten `CdpClient` -- kein WebSocket, nur die drei
    Methoden, die `get_client()` aufruft."""

    def __init__(self, ws_url: str, *, ping=None, **_kwargs) -> None:
        self.ws_url = ws_url
        self.connected = False

    async def connect(self) -> None:
        self.connected = True

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        self.connected = False


@pytest.fixture(autouse=True)
def _isoliertes_schloss(tmp_path, monkeypatch):
    monkeypatch.setattr(run_lock, "LOCK_PATH", tmp_path / "test_connection.lock")
    monkeypatch.setattr(connection, "CdpClient", _FakeCdpClient)
    monkeypatch.setattr(connection, "_clients", {})
    yield
    if run_lock._held_handle is not None:
        run_lock._held_handle.close()
        run_lock._held_handle = None
    run_lock._refcount = 0


def _open_and_lock_second_handle(path):
    path.touch(exist_ok=True)
    handle = open(path, "r+b")
    handle.write(b"0")
    handle.flush()
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    return handle


def _unlock_and_close(handle) -> None:
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    handle.close()


def test_get_client_gelingt_bei_freiem_schloss_und_gibt_es_wieder_frei() -> None:
    client = asyncio.run(connection.get_client("ws://eins"))

    assert isinstance(client, _FakeCdpClient)
    assert client.connected is True
    # Das Schloss ist nach dem Aufruf wieder frei -- `get_client()` haelt es
    # nur waehrend des Verbindungsaufbaus, nicht darueber hinaus (sonst
    # wuerde ein dauerhaft laufender MCP-Server jeden spaeteren Live-Lauf
    # blockieren, auch wenn er gerade nichts tut).
    assert run_lock._held_handle is None
    assert not run_lock.LOCK_PATH.exists()


def test_get_client_bricht_mit_run_lock_held_ab_wenn_ein_anderer_prozess_haelt() -> None:
    holder = _open_and_lock_second_handle(run_lock.LOCK_PATH)
    try:
        with pytest.raises(run_lock.RunLockHeld):
            asyncio.run(connection.get_client("ws://zwei"))
    finally:
        _unlock_and_close(holder)

    # Die eigene, gescheiterte Sperr-Buchhaltung darf nichts hinterlassen --
    # ein Folgeaufruf, sobald der Halter freigibt, muss wieder gelingen.
    client = asyncio.run(connection.get_client("ws://zwei"))
    assert isinstance(client, _FakeCdpClient)


def test_get_client_gelingt_nach_freigabe_des_haltenden_prozesses() -> None:
    holder = _open_and_lock_second_handle(run_lock.LOCK_PATH)
    with pytest.raises(run_lock.RunLockHeld):
        asyncio.run(connection.get_client("ws://drei"))
    _unlock_and_close(holder)

    client = asyncio.run(connection.get_client("ws://drei"))
    assert isinstance(client, _FakeCdpClient)
