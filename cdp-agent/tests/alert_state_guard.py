# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Zustandsschutz für die Tool-Gruppe Alarme -- eigene, dedizierte
Fixture nach dem Vorbild von `watchlist_state_guard.py`, aber einfacher:
Alarme hängen an keinem "aktiven Zeiger" wie die Beobachtungsliste (kein
Äquivalent zu deren `_restore_active_list()` nötig).

Ruft die echten, registrierten Tool-Funktionen auf (`tools.alert_read.
alert_list_definitions`, `tools.alert_delete.alert_delete_one_by_id`), keinen Nachbau der
JS-Bausteine -- derselbe Grundsatz wie beim Beobachtungslisten-Wächter.

**Der Wächter räumt nur seinen EIGENEN Überschuss ab** -- die Differenz
der Alarm-IDs gegen das Vorher-Bild, NICHT alles, was er anhand des
`zz_test_`-Namenspräfixes für eigen hält (ein Fehlgriff in der Testlogik
könnte theoretisch einen Alarm mit falschem Namen anlegen; eine Namens-
Filterung würde den dann NICHT aufräumen, die ID-Differenz schon). Das
Vorher-Bild wird deshalb als ID-MENGE gesichert, bevor irgendetwas es
verändern kann, und der Aufräum-Zyklus läuft in einem `try`/`finally`,
das direkt danach beginnt.

Zwei Richtungen, beide über `test_alert_live_smoke.py` rot->grün belegt:
    (a) ein selbst angelegter Testalarm verschwindet auch bei
        Testabbruch -- ID-Differenz nach dem Testlauf ist leer.
    (b) ein vorher vorhandener fremder Alarm überlebt den Lauf
        UNVERÄNDERT (volle Feld-Gleichheit, nicht nur ID-Präsenz) --
        ein Wert, der sich ändert, ohne dass die ID verschwindet, wäre
        sonst unsichtbar.

Steht bereits VOR diesem Testlauf ein `zz_test_`-Alarm im Konto, ist das
ein Rest eines vorigen Abbruchs -- die Fixture überspringt dann, statt ihn
automatisch anzufassen (dieselbe Vorsicht wie bei `watchlist_state_guard.
protected_test_watchlist`)."""

from __future__ import annotations

import asyncio
from typing import Iterator, Optional

import pytest

from cdp import connection
from tools import alert_delete, alert_read

TEST_ALERT_NAME_PREFIX = "zz_test_"


def _is_test_alert(alert: dict) -> bool:
    return (alert.get("name") or "").strip().lower().startswith(TEST_ALERT_NAME_PREFIX)


async def snapshot_alerts() -> Optional[list]:
    """Liest alle Alarme über den bereits produktiven `tv_alert_list_definitions` --
    `None` bei einem Lesefehlschlag."""
    result = await alert_read.alert_list_definitions({})
    if not result.get("ok"):
        return None
    return result["data"]["alerts"]


async def _snapshot_cycle() -> Optional[list]:
    """Ein vollständiger Zyklus: Client holen (über `alert_list_definitions` selbst),
    Alarme lesen, Verbindungen schließen -- selbstständig statt
    verbindungsübergreifend gehalten (Vorbild `watchlist_state_guard.
    _snapshot_cycle`)."""
    try:
        return await snapshot_alerts()
    finally:
        await connection.close_all()


async def _remove_new_alerts(before_ids: set) -> dict:
    """Löscht alle Alarme, die seit dem Vorher-Bild NEU hinzugekommen
    sind -- Differenz gegen `before_ids`, s. Moduldocstring. Best-effort je
    Alarm: ein Fehlschlag beim Löschen eines Alarms hält die übrigen
    nicht auf, wird aber im Ergebnis sichtbar (kein stilles Verschlucken)."""
    current = await snapshot_alerts()
    if current is None:
        return {"ok": False, "reason": "alerts_unreadable", "outcomes": []}
    new_ids = [a["alert_id"] for a in current if a["alert_id"] not in before_ids]
    outcomes = []
    for alert_id in new_ids:
        try:
            outcome = await alert_delete.alert_delete_one_by_id({"alert_id": alert_id})
        except Exception as exc:  # noqa: BLE001 -- best-effort, s. Docstring
            outcome = {"ok": False, "reason": "exception", "detail": str(exc)}
        outcomes.append({"alert_id": alert_id, "outcome": outcome})
    return {"ok": all(o["outcome"].get("ok") for o in outcomes), "outcomes": outcomes, "new_ids": new_ids}


async def _teardown_cycle(before_ids: set) -> dict:
    """Ein vollständiger Zyklus: neue Alarme entfernen, Alarme erneut
    lesen, Verbindungen schließen."""
    try:
        cleanup = await _remove_new_alerts(before_ids)
        after = await snapshot_alerts()
        return {"cleanup": cleanup, "after": after}
    finally:
        await connection.close_all()


@pytest.fixture
def protected_test_alerts() -> Iterator[list]:
    """Sichert das Fremd-Inventar vor dem Test und stellt es danach sicher:
    entfernt jeden Alarm, dessen ID seit dem Vorher-Bild neu ist (Richtung
    a), prüft danach, dass alle vorher vorhandenen Alarme UNVERÄNDERT
    sind (Richtung b) -- auch wenn der Test mittendrin mit einer Ausnahme
    abbricht. Liefert das Vorher-Bild als Liste, falls ein Test es selbst
    braucht."""
    before = asyncio.run(_snapshot_cycle())
    if before is None:
        pytest.skip("Alarmliste vor dem Test nicht lesbar -- Live-Voraussetzung fehlt")

    before_ids = {a["alert_id"] for a in before}
    preexisting_test_alerts = [a for a in before if _is_test_alert(a)]

    try:
        if preexisting_test_alerts:
            pytest.skip(
                f"Es stehen bereits Alarme mit Präfix '{TEST_ALERT_NAME_PREFIX}' im Konto "
                f"({[a['alert_id'] for a in preexisting_test_alerts]}) -- vermutlich Rest eines "
                "vorigen Abbruchs, von Hand prüfen statt automatisch anzufassen."
            )
        yield before
    finally:
        teardown = asyncio.run(_teardown_cycle(before_ids))
        after = teardown["after"]
        assert after is not None, "Alarmliste nach dem Testlauf nicht lesbar"

        # Richtung (a): keine seit dem Vorher-Bild neue ID bleibt übrig.
        after_ids = {a["alert_id"] for a in after}
        assert after_ids <= before_ids, (
            "Neu angelegte Testalarme nach dem Testlauf NICHT entfernt",
            sorted(after_ids - before_ids),
            teardown["cleanup"],
        )

        # Richtung (b): jeder vorher vorhandene Alarm ist UNVERÄNDERT --
        # volle Feld-Gleichheit, nicht nur ID-Präsenz.
        before_by_id = {a["alert_id"]: a for a in before}
        after_by_id = {a["alert_id"]: a for a in after if a["alert_id"] in before_ids}
        assert after_by_id == before_by_id, (
            "Fremde Alarme wurden durch den Testlauf verändert",
            before_by_id,
            after_by_id,
        )
