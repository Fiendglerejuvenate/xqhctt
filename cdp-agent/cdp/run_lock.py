# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Cross-Prozess-Schloss fuer den einen geteilten Chart-Zustand.

**Herkunft (Nachtrag 28.07.2026):** dieses Modul lag bis hierher
unter `tests/live_run_lock.py` und schuetzte nur `pytest -m live` -- ein
CLI-Aufruf (`python -m cli.main chart-state`) sah das Schloss nicht, weil
kein Code unter `cli/` es je pruefte. Der Schaden ist aber identisch zu zwei
gleichzeitigen Live-Laeufen: es ist derselbe Chart, und beide Ergebnisse
werden wertlos, nicht nur eines (Grundsatz "Ein gemeinsamer Chart-Zustand").

**Warum der Kern (`cdp/`) und nicht eine der beiden Huellen:** `cdp/
connection.get_client()` ist die EINE Stelle, an der ueberhaupt eine echte
CDP-Verbindung entsteht -- CLI, MCP und die Live-Testsuite laufen alle durch
genau diese Funktion, kein Tool baut sich eine zweite Verbindung. Wer das
Schloss dort nimmt, sieht jeden echten Zugriff, unabhaengig davon, welche
Huelle ihn ausgeloest hat, ohne dass beide Huellen es je einzeln aufrufen
muessten. Die Mock-Suite ruft `get_client()` nie auf -- sie ersetzt den
Client komplett durch Attrappen (`FakeClient`/`ScriptedClient`/monkeypatchtes
`connection.get_client`) --, deshalb bleibt sie von diesem Schloss vollstaendig
unberuehrt, obwohl es jetzt im Kern liegt.

Reentrant per Prozess ueber einen Referenzzaehler: eine Live-Pytest-Session
nimmt das Schloss einmal fuer ihre ganze Laufzeit (`tests/live_run_lock.py`,
`acquire_or_exit()`/`release_if_own()`); jeder darin ausgefuehrte
`get_client()`-Aufruf nimmt es zusaetzlich (`acquire()`/`release()`) und gibt
es sofort wieder frei -- das zaehlt den Referenzzaehler nur kurz hoch und
wieder runter, ohne die aeussere Session-Sperre vorzeitig zu loesen. Ein CLI-
oder MCP-Prozess, der nie eine Session-Sperre haelt, erlebt `acquire()`/
`release()` als das, was es fuer ihn ist: die Sperre fuer die Dauer genau
dieses einen Verbindungsaufbaus -- lang genug, um eine zur selben Zeit
laufende Live-Session zuverlaessig zu bemerken, ohne zwischen zwei
Werkzeugaufrufen ungenutzt weiterzuhalten (sonst wuerde ein dauerhaft
laufender MCP-Server jeden spaeteren Live-Lauf blockieren, auch wenn er
gerade nichts tut).

**Warum keine PID-Lebendigkeitspruefung:** eine fruehere Fassung schrieb die
eigene PID in die Sperrdatei und pruefte beim naechsten Lauf per
`OpenProcess`/`GetExitCodeProcess`, ob diese PID noch lebt. Windows vergibt
beendete PIDs aber schnell neu -- gemessen am 28.07.2026: ein
laengst beendeter Lauf hinterliess seine PID in der Sperrdatei, ein voellig
projektfremdes Programm erbte dieselbe Nummer, und der Schutz hielt es
faelschlich fuer den alten Lauf. Der Live-Lauf brach mit einem Fehlalarm ab,
obwohl kein zweiter Lauf mehr existierte.

**Loesung:** keine Prozess-Identitaet mehr pruefen, sondern eine echte
Betriebssystem-Sperre auf der Datei halten (`msvcrt.locking`, Windows-CRT via
`ctypes`-freien Stdlib-Zugriff). Das haltende Handle bleibt fuer die gesamte
Session offen. Stirbt der Prozess -- ob regulaer, abgestuerzt oder hart
gekillt --, schliesst Windows alle seine Handles und gibt die Sperre damit
selbst frei; eine neu vergebene PID kann daran nichts mehr aendern, weil der
Inhalt der Datei fuer die Pruefung gar nicht mehr gelesen wird. Empirisch
bestaetigt (28.07.2026): ein per `taskkill /F` hart beendeter Halter gibt die
Sperre sofort frei, und die Sperre wirkt exklusiv auch zwischen zwei offenen
Handles im selben Prozess, nicht nur prozessuebergreifend. Der
Verwaisungsschutz braucht damit keinen eigenen Codepfad: ein Schloss mit
einer Kennung, zu der kein Prozess mehr laeuft, IST ein freies Schloss, weil
Windows die Sperre laengst zurueckgegeben hat.

Die eigene PID steht weiterhin als Inhalt in der Datei -- rein informativ
fuer die Abbruchmeldung und eine Person, die nachschaut, nicht mehr als
Grundlage einer Pruefung.
"""

from __future__ import annotations

import logging
import msvcrt
import os
import tempfile
from pathlib import Path
from typing import BinaryIO, Optional

logger = logging.getLogger(__name__)

LOCK_PATH = Path(tempfile.gettempdir()) / "tv_mcp_v1_live_test.lock"

_LOCK_REGION_BYTES = 1
# Der PID-Text beginnt HINTER dem gesperrten Sentinel-Byte, nicht bei Offset 0:
# `msvcrt.locking()` sperrt exklusiv exakt den Bytebereich, den ein fremder
# Lesezugriff sonst braeuchte, um die PID zu lesen -- ein Leseversuch bei
# Offset 0 (z. B. `Path.read_text()`) scheitert deshalb IMMER mit
# `PermissionError`, solange die Sperre haelt (gemessen). Liegt die PID hinter
# dem gesperrten Byte, ist sie fuer einen fremden Leser trotzdem erreichbar,
# ohne die Exklusivitaet der Sperre selbst aufzuweichen.
_PID_OFFSET = _LOCK_REGION_BYTES

# Haelt das offene, gesperrte Datei-Handle fuer die Dauer der Belegung -- die
# Sperre ist an dieses Handle gebunden, nicht an eine PID im Dateiinhalt.
_held_handle: Optional[BinaryIO] = None
# Referenzzaehler fuer verschachtelte acquire()/release()-Aufrufe im selben
# Prozess (z. B. ein `get_client()`-Aufruf waehrend eine Live-Session das
# Schloss schon fuer ihre ganze Laufzeit haelt).
_refcount = 0


class RunLockHeld(Exception):
    """Das Schloss wird gerade von einem anderen Prozess gehalten."""

    def __init__(self, holder_pid: Optional[int]) -> None:
        self.holder_pid = holder_pid
        holder_text = f"PID {holder_pid}" if holder_pid is not None else "unbekannter Halter"
        super().__init__(
            f"Chart-Zustands-Schloss belegt ({LOCK_PATH}, Halter: {holder_text}) -- "
            "ein anderer CDP-Zugriff (Live-Testlauf, CLI oder MCP) laeuft vermutlich "
            "gerade auf demselben Chart (Grundsatz 'Ein gemeinsamer Chart-Zustand'). "
            "Warten, bis er fertig ist, dann erneut versuchen."
        )


def _read_holder_pid() -> Optional[int]:
    """Liest die im Sperrdatei-Inhalt (hinter dem gesperrten Sentinel-Byte)
    stehende PID -- rein informativ fuer die Abbruchmeldung, s. Modulkopf: die
    Sperrentscheidung selbst haengt nie an diesem Inhalt. Ein eigener,
    unabhaengiger Lesezugriff scheitert nur, wenn die Datei gar nicht existiert
    oder waehrenddessen verschwindet -- nicht wegen der Sperre selbst, die den
    gelesenen Bereich bewusst ausspart."""
    try:
        with open(LOCK_PATH, "rb") as handle:
            handle.seek(_PID_OFFSET)
            content = handle.read().decode("utf-8", errors="replace").strip()
    except OSError:
        return None
    try:
        return int(content) if content else None
    except ValueError:
        return None


def _try_lock_handle() -> Optional[BinaryIO]:
    """Oeffnet die Sperrdatei und versucht, das erste Byte nicht-blockierend
    exklusiv zu sperren. Gibt das offene, gesperrte Handle zurueck, oder
    `None`, wenn ein anderer Prozess die Sperre gerade haelt."""
    LOCK_PATH.touch(exist_ok=True)
    handle = open(LOCK_PATH, "r+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() < _LOCK_REGION_BYTES:
            handle.write(b"0" * _LOCK_REGION_BYTES)
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, _LOCK_REGION_BYTES)
    except OSError:
        handle.close()
        return None
    handle.seek(_PID_OFFSET)
    handle.write(str(os.getpid()).encode("utf-8"))
    handle.truncate()
    handle.flush()
    return handle


def acquire() -> None:
    """Nimmt das Schloss fuer diesen Prozess, reentrant ueber einen
    Referenzzaehler -- ein zweiter Aufruf im selben Prozess sperrt nicht
    erneut, sondern zaehlt nur hoch. Wirft `RunLockHeld`, wenn ein anderer
    Prozess die Sperre tatsaechlich haelt."""
    global _held_handle, _refcount
    if _held_handle is not None:
        _refcount += 1
        return
    holder_pid = _read_holder_pid()
    handle = _try_lock_handle()
    if handle is None:
        raise RunLockHeld(holder_pid)
    logger.info("Chart-Zustands-Schloss belegt (%s, PID %d).", LOCK_PATH, os.getpid())
    _held_handle = handle
    _refcount = 1


def release() -> None:
    """Gibt eine Ebene der Belegung frei -- entsperrt die Datei und entfernt
    sie erst, wenn der Referenzzaehler auf 0 faellt. Haelt dieser Prozess das
    Schloss gar nicht (mehr), ist der Aufruf ein No-op."""
    global _held_handle, _refcount
    if _held_handle is None:
        return
    _refcount -= 1
    if _refcount > 0:
        return
    handle = _held_handle
    _held_handle = None
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, _LOCK_REGION_BYTES)
    except OSError:
        pass
    handle.close()
    try:
        LOCK_PATH.unlink()
    except OSError:
        pass
