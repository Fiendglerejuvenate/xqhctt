# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test fuer `pine_rename_editor_name` gegen einen echten Windows-Browser.

Deckt die drei Verweigerungsfaelle (falsche Bindung, Namenskollision,
nicht lesbarer Bindungszustand ist bereits per Mock belegt und hier nicht
sinnvoll live reproduzierbar) sowie den Erfolgspfad ab: Umbenennen mit
unveraendertem Quelltext (bis auf Zeile 2), ueberlebende Bindung (ein
nachfolgendes `pine_save` mit dem neuen Namen aktualisiert dasselbe Skript),
und das eigenstaendige Umbinden ueber TradingViews Oeffnen-Dialog, wenn die
Session an ein ANDERES Skript haengt.

Ausschliesslich eigene `zz_test_`-Skripte auf dem Testlayout, nie ein
Bestandsskript. Die Aufraeumung im `finally` folgt dem Kontostand
(`pine_scripts_state_guard.py`), nicht einer selbst gefuehrten Namensliste.
Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_pine_rename_live_smoke.py
"""

from __future__ import annotations

import asyncio
import secrets

import pytest

from cdp import connection
from tools import pine_common, pine_new, pine_rename, pine_save, pine_scripts, pine_source
from tools.chart_common import resolve_chart_client

from pine_scripts_state_guard import cleanup_new_test_scripts_now, snapshot_ids_now

pytestmark = pytest.mark.live


def test_live_pine_rename_erfolgreich_bereits_gebunden_quelltext_zeichengleich(
    protected_chart_state,
) -> None:
    """Direkt nach dem Anlegen ist die Session bereits an `target` gebunden --
    `pine_rename_editor_name` muss nicht erst ueber den Oeffnen-Dialog umbinden. Belegt:
    Editor-Name gewechselt, Skript-ID unveraendert, Quelltext VOLLSTAENDIG
    zeichengleich (auch der Code-Name in Zeile 2 -- umbenannt wird nur der
    Bibliothekseintrag), Bindung ueberlebt (ein nachfolgendes `pine_save` mit
    dem neuen Namen aktualisiert dasselbe Skript, keine neue Anlage)."""
    suffix = secrets.token_hex(4)
    name_a = f"zz_test_alt_{suffix}"
    name_b = f"zz_test_neu_{suffix}"
    # Es gibt keinen "erwarteten Quelltext nach dem Umbenennen"
    # mehr -- der Quelltext BLEIBT `source_a`, Zeile 2 eingeschlossen.
    source_a = f'//@version=6\nindicator("{name_a}")\nplot(close)\n// marker {suffix}\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        async def setup_scenario() -> tuple[dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                assert await pine_common.ensure_editor_open(client)

                new_result = await pine_new.pine_create_editor_template({"script_type": "indicator"})
                set_result = await pine_source.pine_set_editor_source({"source": source_a})
                save_result = await pine_save.pine_save({"name": name_a})
                return new_result, set_result, save_result
            finally:
                await connection.close_all()

        new_result, set_result, save_result = asyncio.run(setup_scenario())
        assert new_result["ok"] is True, new_result
        assert set_result["ok"] is True, set_result
        assert save_result["ok"] is True and save_result["status"] == "saved_new", save_result

        async def rename_scenario() -> dict:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                # `pine_save` schliesst den Editor nach dem Speichern immer --
                # der Titel-Knopf, ueber den die Bindung gelesen wird, lebt
                # NUR im geoeffneten Editor, deshalb hier erst wieder oeffnen.
                assert await pine_common.ensure_editor_open(client)
                binding_before = await pine_common.get_binding_state_stable(client)
                assert binding_before.get("bound") is True, binding_before
                bound_name = (binding_before.get("script_name") or "").strip().lower()
                assert bound_name == name_a.lower(), binding_before

                return await pine_rename.pine_rename_editor_name({"target": name_a, "new_name": name_b})
            finally:
                await connection.close_all()

        rename_result = asyncio.run(rename_scenario())
        assert rename_result["ok"] is True, rename_result
        assert rename_result["status"] == "renamed", rename_result
        script_id = rename_result["data"]["script_id"]

        async def verify_scenario() -> tuple[dict, dict]:
            try:
                list_result = await pine_scripts.pine_list_scripts({})
                open_result = await pine_scripts.pine_get_script_source({"name": name_b})
                return list_result, open_result
            finally:
                await connection.close_all()

        list_result, open_result = asyncio.run(verify_scenario())
        assert list_result["ok"] is True, list_result
        names = {s["editor_name"] for s in list_result["data"]["scripts"]}
        assert name_b in names, names
        assert name_a not in names, names
        matching = [s for s in list_result["data"]["scripts"] if s["editor_name"] == name_b]
        assert len(matching) == 1, matching
        assert matching[0]["id"] == script_id, matching

        assert open_result["ok"] is True, open_result
        assert open_result["data"]["script_id"] == script_id, open_result
        read_source = open_result["data"]["source"].replace("\r\n", "\n")
        # Seit 02.08.2026: VOLLSTAENDIG zeichengleich -- auch Zeile 2.
        # `tv_pine_rename_editor_name` benennt den Bibliothekseintrag um und
        # laesst den CODE-Namen im indicator()-Aufruf stehen; beide Namen
        # duerfen auseinanderlaufen, TradingView erlaubt das ausdruecklich.
        # Vorher erwartete diese Zeile den NEUEN Namen auch im Quelltext und
        # forderte damit die Kopplung ein, die als Bevormundung ausgebaut
        # wurde -- der Live-Test wurde beim Ausbau nicht mitgezogen und war
        # seither rot, ohne dass es auffiel (der Nachweis lief damals ueber
        # CLI-Einzelaufrufe). Jetzt belegt er die Abwesenheit der Kopplung,
        # wofuer es bisher nur den Mock-Test
        # `test_rename_fasst_den_quelltext_nicht_an` gab.
        assert read_source == source_a, (read_source, source_a)

        # Beleg: die Bindung ueberlebt das Umbenennen -- pine_save mit dem
        # NEUEN Namen aktualisiert dasselbe Skript (saved_updated), legt kein
        # zweites an.
        async def save_after_rename_scenario() -> tuple[dict, dict, dict]:
            try:
                before_list = await pine_scripts.pine_list_scripts({})
                save_result2 = await pine_save.pine_save({"name": name_b})
                after_list = await pine_scripts.pine_list_scripts({})
                return before_list, save_result2, after_list
            finally:
                await connection.close_all()

        before_list, save_result2, after_list = asyncio.run(save_after_rename_scenario())
        assert save_result2["ok"] is True, save_result2
        assert save_result2["status"] == "saved_updated", save_result2
        assert before_list["data"]["count"] == after_list["data"]["count"], (before_list, after_list)
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_pine_rename_bindet_selbst_um_wenn_session_woanders_haengt(
    protected_chart_state,
) -> None:
    """Die Session haengt an einem ANDEREN Skript (B) -- `pine_rename_editor_name` steuert
    sein Ziel (A) selbst an, ueber denselben Weg wie `tv_pine_open_script_in_editor`, ohne dass
    der Aufrufer vorher selbst binden muss. B bleibt dabei unangetastet."""
    suffix = secrets.token_hex(4)
    name_a = f"zz_test_alt2_{suffix}"
    name_b = f"zz_test_other_{suffix}"
    name_a_renamed = f"zz_test_alt2_renamed_{suffix}"
    source_a = f'//@version=6\nindicator("{name_a}")\nplot(close)\n'
    source_b = f'//@version=6\nindicator("{name_b}")\nplot(close)\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        async def setup_scenario() -> tuple[dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                assert await pine_common.ensure_editor_open(client)

                await pine_new.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": source_a})
                save_a = await pine_save.pine_save({"name": name_a})

                # Zweites Skript -- die Session haengt danach an B, NICHT an A.
                await pine_new.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": source_b})
                save_b = await pine_save.pine_save({"name": name_b})

                # `pine_save` schliesst den Editor nach dem Speichern immer --
                # erst wieder oeffnen, um den Bindungszustand ueberhaupt lesen
                # zu koennen (der Titel-Knopf lebt nur im geoeffneten Editor).
                assert await pine_common.ensure_editor_open(client)
                binding_before = await pine_common.get_binding_state_stable(client)
                return save_a, save_b, binding_before
            finally:
                await connection.close_all()

        save_a, save_b, binding_before = asyncio.run(setup_scenario())
        assert save_a["ok"] is True and save_a["status"] == "saved_new", save_a
        assert save_b["ok"] is True and save_b["status"] == "saved_new", save_b
        bound_name = (binding_before.get("script_name") or "").strip().lower()
        assert bound_name == name_b.lower(), binding_before

        async def rename_scenario() -> dict:
            try:
                return await pine_rename.pine_rename_editor_name({"target": name_a, "new_name": name_a_renamed})
            finally:
                await connection.close_all()

        rename_result = asyncio.run(rename_scenario())
        assert rename_result["ok"] is True, rename_result
        assert rename_result["status"] == "renamed", rename_result

        async def verify_scenario() -> dict:
            try:
                return await pine_scripts.pine_list_scripts({})
            finally:
                await connection.close_all()

        list_result = asyncio.run(verify_scenario())
        names = {s["editor_name"] for s in list_result["data"]["scripts"]}
        assert name_a_renamed in names, names
        assert name_b in names, names  # unangetastet
        assert name_a not in names, names
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_pine_rename_verweigert_namenskollision(protected_chart_state) -> None:
    """Zwei eigene Testskripte -- Umbenennen von A auf den Namen von B wird
    abgewiesen, ohne das Titelmenue ueberhaupt zu oeffnen. Beide Skripte
    bleiben unangetastet."""
    suffix = secrets.token_hex(4)
    name_a = f"zz_test_collA_{suffix}"
    name_b = f"zz_test_collB_{suffix}"
    source_a = f'//@version=6\nindicator("{name_a}")\nplot(close)\n'
    source_b = f'//@version=6\nindicator("{name_b}")\nplot(close)\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        async def setup_scenario() -> tuple[dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                assert await pine_common.ensure_editor_open(client)

                await pine_new.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": source_a})
                save_a = await pine_save.pine_save({"name": name_a})

                await pine_new.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": source_b})
                save_b = await pine_save.pine_save({"name": name_b})
                return save_a, save_b
            finally:
                await connection.close_all()

        save_a, save_b = asyncio.run(setup_scenario())
        assert save_a["ok"] is True and save_a["status"] == "saved_new", save_a
        assert save_b["ok"] is True and save_b["status"] == "saved_new", save_b

        async def rename_scenario() -> dict:
            try:
                return await pine_rename.pine_rename_editor_name({"target": name_a, "new_name": name_b})
            finally:
                await connection.close_all()

        result = asyncio.run(rename_scenario())
        assert result["ok"] is False, result
        assert result["status"] == "new_name_already_exists", result

        async def verify_scenario() -> dict:
            try:
                return await pine_scripts.pine_list_scripts({})
            finally:
                await connection.close_all()

        list_result = asyncio.run(verify_scenario())
        names = [s["editor_name"] for s in list_result["data"]["scripts"]]
        assert names.count(name_a) == 1, names
        assert names.count(name_b) == 1, names
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup
