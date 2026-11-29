# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test für `pine_create_copy_from_script` gegen einen echten
Windows-Browser.

Deckt den Erfolgspfad mit allen verlangten Nachweisen ab
(Bestandszahl genau +1, beide Skripte vorhanden, Quelltext zeichengleich,
Code-Name unverändert, Session an die KOPIE gebunden, anschließendes
`tv_pine_save` schreibt in die Kopie) sowie die Namenskollision. Die
Verweigerung bei nicht herstellbarer Bindung ist per Mock belegt und live
nicht sinnvoll reproduzierbar -- sie verlangt ein Skript, das sich nicht
binden lässt.

Ausschließlich eigene `zz_test_`-Skripte auf dem Testlayout, nie ein
Bestandsskript. Die Aufräumung im `finally` folgt dem Kontostand
(`pine_scripts_state_guard.py`), nicht einer selbst geführten Namensliste.
Ein normaler Testlauf überspringt diese Datei. Manuell anstoßen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_pine_copy_live_smoke.py
"""

from __future__ import annotations

import asyncio
import secrets

import pytest

from cdp import connection
from tools import pine_common, pine_copy, pine_new, pine_save, pine_scripts, pine_source
from tools.chart_common import resolve_chart_client

from pine_scripts_state_guard import cleanup_new_test_scripts_now, snapshot_ids_now

pytestmark = pytest.mark.live


def _quelle_anlegen(name: str, source: str):
    """Legt ein eigenes Testskript an und lässt die Session daran gebunden
    zurück. Liefert das `pine_save`-Ergebnis."""

    async def scenario() -> dict:
        try:
            client, _config, failure = await resolve_chart_client({})
            assert failure is None, failure
            assert await pine_common.ensure_editor_open(client)
            await pine_new.pine_create_editor_template({"script_type": "indicator"})
            await pine_source.pine_set_editor_source({"source": source})
            return await pine_save.pine_save({"name": name})
        finally:
            await connection.close_all()

    return asyncio.run(scenario())


def test_live_pine_copy_erfolgreich_bereits_gebunden(protected_chart_state) -> None:
    """Direkt nach dem Anlegen ist die Session bereits an die Quelle
    gebunden -- `pine_create_copy_from_script` muss nicht erst umbinden.
    Belegt alle verlangten Nachweise in einem Lauf."""
    suffix = secrets.token_hex(4)
    name_src = f"zz_test_copysrc_{suffix}"
    name_dst = f"zz_test_copydst_{suffix}"
    code_name = f"code_{suffix}"
    # Lizenzkopf-Zeile davor: die Deklaration steht bewusst NICHT in Zeile 2,
    # damit ein Zeile-2-Zugriff auffiele.
    source = f'//@version=6\n// Kopf, damit die Deklaration nicht in Zeile 2 steht\nindicator("{code_name}")\nplot(close)\n// marker {suffix}\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        save_result = _quelle_anlegen(name_src, source)
        assert save_result["ok"] is True and save_result["status"] == "saved_new", save_result

        async def copy_scenario() -> tuple[dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                # `pine_save` lässt den Editor offen; die Bindung wird über den
                # Titel-Knopf gelesen, der nur im geöffneten Editor lebt.
                assert await pine_common.ensure_editor_open(client)
                binding_before = await pine_common.get_binding_state_stable(client)
                before = await pine_scripts.pine_list_scripts({})
                copy_result = await pine_copy.pine_create_copy_from_script(
                    {"target": name_src, "new_name": name_dst}
                )
                return binding_before, before, copy_result
            finally:
                await connection.close_all()

        binding_before, before_list, copy_result = asyncio.run(copy_scenario())
        assert (binding_before.get("script_name") or "").strip().lower() == name_src.lower(), binding_before
        assert copy_result["ok"] is True, copy_result
        assert copy_result["status"] == "copied", copy_result

        copy_id = copy_result["data"]["copy_script_id"]
        source_id = copy_result["data"]["source_script_id"]
        assert copy_id != source_id, copy_result

        async def verify_scenario() -> tuple[dict, dict, dict, bool]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                listing = await pine_scripts.pine_list_scripts({})
                binding_after = await pine_common.get_binding_state_stable(client)
                editor_source = await pine_common.get_source(client)
                editor_offen = await pine_common.is_editor_open(client)
                return listing, binding_after, editor_source, editor_offen
            finally:
                await connection.close_all()

        listing, binding_after, editor_source, editor_offen = asyncio.run(verify_scenario())

        # Bestandszahl genau +1, beide Skripte vorhanden.
        assert listing["data"]["count"] == before_list["data"]["count"] + 1, (before_list, listing)
        namen = {s["editor_name"] for s in listing["data"]["scripts"]}
        assert name_src in namen and name_dst in namen, namen

        eintraege = {s["id"]: s for s in listing["data"]["scripts"]}
        assert eintraege[source_id]["editor_name"] == name_src, eintraege[source_id]
        assert eintraege[copy_id]["editor_name"] == name_dst, eintraege[copy_id]
        # Der Code-Name wird NICHT mitgeändert -- beide tragen denselben.
        assert eintraege[copy_id]["code_name"] == code_name, eintraege[copy_id]
        assert eintraege[source_id]["code_name"] == code_name, eintraege[source_id]

        # Die Session hängt an der KOPIE, und der Editor steht noch offen.
        assert binding_after.get("script_id") == copy_id, binding_after
        assert editor_offen is True
        # Quelltext zeichengleich.
        assert editor_source["source"].replace("\r\n", "\n") == source, editor_source["source"]

        # Ein anschließendes tv_pine_save schreibt in die KOPIE: es
        # aktualisiert (kein neues Skript) und der Bestand bleibt stehen.
        async def save_scenario() -> tuple[dict, dict]:
            try:
                result = await pine_save.pine_save({"name": name_dst})
                after = await pine_scripts.pine_list_scripts({})
                return result, after
            finally:
                await connection.close_all()

        save_after, after_list = asyncio.run(save_scenario())
        assert save_after["ok"] is True and save_after["status"] == "saved_updated", save_after
        assert after_list["data"]["count"] == listing["data"]["count"], (listing, after_list)
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_pine_copy_verweigert_namenskollision(protected_chart_state) -> None:
    """Zwei eigene Testskripte -- eine Kopie von A auf den Namen von B wird
    abgewiesen, ohne das Titelmenü zu öffnen. Beide bleiben unangetastet, der
    Bestand ändert sich nicht."""
    suffix = secrets.token_hex(4)
    name_a = f"zz_test_collA_{suffix}"
    name_b = f"zz_test_collB_{suffix}"

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        save_a = _quelle_anlegen(name_a, f'//@version=6\nindicator("{name_a}")\nplot(close)\n')
        save_b = _quelle_anlegen(name_b, f'//@version=6\nindicator("{name_b}")\nplot(close)\n')
        assert save_a["ok"] is True and save_a["status"] == "saved_new", save_a
        assert save_b["ok"] is True and save_b["status"] == "saved_new", save_b

        async def copy_scenario() -> tuple[dict, dict, dict]:
            try:
                before = await pine_scripts.pine_list_scripts({})
                result = await pine_copy.pine_create_copy_from_script({"target": name_a, "new_name": name_b})
                after = await pine_scripts.pine_list_scripts({})
                return before, result, after
            finally:
                await connection.close_all()

        before_list, result, after_list = asyncio.run(copy_scenario())
        assert result["ok"] is False, result
        assert result["status"] == "new_name_already_exists", result
        assert after_list["data"]["count"] == before_list["data"]["count"], (before_list, after_list)

        namen = [s["editor_name"] for s in after_list["data"]["scripts"]]
        assert namen.count(name_a) == 1, namen
        assert namen.count(name_b) == 1, namen
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup
