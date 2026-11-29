# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Zustandsschutz-Baustein fuer den Pine-Editor -- ergaenzt
`chart_state_guard.py`, ausgelagert wegen der 350-Zeilen-Regel des Projekts
(Vorbild `dialog_guard.py`/`draw_state_guard.py`, die aus demselben Grund
neben `chart_state_guard.py` stehen statt darin).

Die Pine-Tool-Gruppe oeffnet den Editor, ersetzt seinen Inhalt
(`pine_set_editor_source`/`pine_create_editor_template`/`pine_open_script_in_editor`)
und kompiliert (`pine_compile_and_add_to_chart`,
legt eine Studie an -- deren Aufraeumen uebernimmt bereits
`chart_state_restore.js`s generischer "neue Studie entfernen"-Schritt, hier
nicht verdoppelt). War der Editor vor dem Test zu, wird er danach wieder
geschlossen; war er offen, wird sein Inhalt auf den gesicherten Quelltext
zurueckgesetzt -- ohne diesen Waechter waere ein veraenderter oder offen
gelassener Editor nach einem solchen Testlauf die Regel, nicht die Ausnahme
(dieselbe Begruendung wie bei den uebrigen Zustandsbereichen in
`chart_state_guard.py`s Moduldocstring).

Nutzt `tools/pine_common.py` (dieselben Bausteine wie die Tools selbst)
statt eines Test-eigenen Nachbaus -- kein eigener JS-Baustein hier.
"""

from __future__ import annotations

from typing import Optional

from tools import pine_common


async def snapshot_pine_editor_state(client) -> dict:
    """Liest, ob der Pine-Editor offen ist und -- falls ja -- seinen
    aktuellen Quelltext. Liefert `{"open_before": bool, "source_before":
    str | None}`."""
    open_before = await pine_common.is_editor_open(client)
    source_before = None
    if open_before:
        source_result = await pine_common.get_source(client)
        if source_result.get("ok"):
            source_before = source_result.get("source")
    return {"open_before": open_before, "source_before": source_before}


async def restore_pine_editor_state(client, open_before: bool, source_before: Optional[str]) -> dict:
    """Stellt den Editor-Offen/Zu-Zustand und -- falls vorher offen -- den
    gesicherten Quelltext wieder her. Liefert `{"editor_open_restored":
    bool | None, "source_restored": bool | None, "error": str}` (`error` nur
    bei einer Ausnahme, best-effort Aufraeumen wie im Moduldocstring
    beschrieben)."""
    pine_result: dict = {"editor_open_restored": None, "source_restored": None}
    try:
        if open_before:
            opened = await pine_common.ensure_editor_open(client)
            pine_result["editor_open_restored"] = opened
            if opened and source_before is not None:
                set_result = await pine_common.set_source(client, source_before)
                pine_result["source_restored"] = bool(set_result.get("ok")) and set_result.get("source") == source_before
        else:
            if await pine_common.is_editor_open(client):
                await pine_common.close_editor(client)
            pine_result["editor_open_restored"] = not await pine_common.is_editor_open(client)
    except Exception as exc:  # noqa: BLE001 -- best-effort Aufraeumen, s. Moduldocstring
        pine_result["error"] = str(exc)
    return pine_result
