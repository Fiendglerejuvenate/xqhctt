"""Das Wartefenster auf den Chart-Inhalt.

Gegen eine Client-Attrappe, ohne Chrome und ohne eine echte Sekunde Wartezeit
(`sleep` wird injiziert). Gruen ist hier die Entscheidungslogik: wann sofort
akzeptiert, wann gepollt, wann aufgegeben wird. Ob der JS-Baustein in einer
echten Seite greift, beweist erst der Live-Lauf.
"""

from __future__ import annotations

import asyncio

from cdp.errors import CdpError
from tools import chart_content_wait

VISIBLE = {"ok": True, "studies": [{"id": "aa", "name": "Volume", "visible": True}]}
HIDDEN_ONLY = {"ok": True, "studies": [{"id": "aa", "name": "Volume", "visible": False}]}
EMPTY = {"ok": True, "studies": []}


class ScriptedClient:
    """Liefert je Aufruf den naechsten Schnappschuss; der letzte wiederholt sich."""

    def __init__(self, snapshots: list) -> None:
        self.snapshots = snapshots
        self.calls = 0

    async def evaluate(self, _expression: str, **_kwargs):
        index = min(self.calls, len(self.snapshots) - 1)
        self.calls += 1
        snapshot = self.snapshots[index]
        if isinstance(snapshot, Exception):
            raise snapshot
        return snapshot


class RecordingSleep:
    def __init__(self) -> None:
        self.durations: list[float] = []

    async def __call__(self, duration: float) -> None:
        self.durations.append(duration)


def _run(client, **kwargs) -> dict:
    return asyncio.run(chart_content_wait.wait_for_visible_study(client, **kwargs))


def test_sichtbare_study_wird_sofort_akzeptiert_ohne_zu_warten() -> None:
    """Selbstbelegend: was da ist, verschwindet nicht wieder."""
    client = ScriptedClient([VISIBLE])
    sleeper = RecordingSleep()

    result = _run(client, sleep=sleeper)

    assert result["found"] is True, result
    assert result["waited"] == 0.0, result
    assert result["polls"] == 1, result
    assert sleeper.durations == [], "es haette nicht gewartet werden duerfen"


def test_spaeter_auftauchende_study_wird_gefunden() -> None:
    """Genau der gemessene Kaltstart-Fall: erst leer, dann da."""
    client = ScriptedClient([EMPTY, EMPTY, VISIBLE])
    sleeper = RecordingSleep()

    result = _run(client, sleep=sleeper, interval=0.5)

    assert result["found"] is True, result
    assert result["polls"] == 3, result
    assert result["waited"] == 1.0, result
    assert sleeper.durations == [0.5, 0.5]


def test_dauerhaft_leerer_bestand_gibt_nach_dem_fenster_auf() -> None:
    """Ein Layout ohne Studies ist legitim -- das Fenster laeuft ab, ohne Fehlschlag."""
    client = ScriptedClient([EMPTY])
    sleeper = RecordingSleep()

    result = _run(client, sleep=sleeper, timeout=2.0, interval=0.5)

    assert result["found"] is False, result
    assert result["waited"] == 2.0, result
    assert sleeper.durations == [0.5, 0.5, 0.5, 0.5]


def test_nur_unsichtbare_studies_zaehlen_nicht_als_geladen() -> None:
    """`visible:false` liefert leer aus (Kernmine der Datengruppe) -- eine
    ausgeblendete Study belegt den fertigen Aufbau also nicht."""
    client = ScriptedClient([HIDDEN_ONLY])

    result = _run(client, sleep=RecordingSleep(), timeout=1.0, interval=0.5)

    assert result["found"] is False, result


def test_nicht_ansprechbarer_renderer_beendet_das_warten_nicht() -> None:
    """Waehrend des Aufbaus antwortet der Renderer zeitweise gar nicht -- genau
    der Zustand, auf den gewartet wird, kein Abbruchgrund."""
    client = ScriptedClient([CdpError("Renderer weg"), CdpError("Renderer weg"), VISIBLE])

    result = _run(client, sleep=RecordingSleep(), interval=0.5)

    assert result["found"] is True, result
    assert result["polls"] == 3, result


def test_fensterlaenge_steht_ueber_der_gemessenen_streuung() -> None:
    """Die Vorgabe stammt aus drei Kaltstarts (0,0 / 4,44 / 4,47 s) -- ein
    Fenster darunter liesse genau den Fehler durch, gegen den es gebaut ist."""
    assert chart_content_wait.CONTENT_TIMEOUT_SECONDS > 4.47
