"""Live-Nachweis: `pine_bind` bindet die Editor-Session an ein
bestehendes Cloud-Skript -- der Schritt, der "spaeter aendern" aus dem
Leitfall des Projekts ueberhaupt erst herstellbar macht.

**Der Rot-Zweig ist Teil desselben Laufs, nicht nachgestellt:** vor dem
Bindungswechsel wird `pine_save` auf dasselbe Ziel aufgerufen und MUSS mit
`bound_to_different_script` abbrechen (der gemessene Ist-Zustand -- ohne
`pine_bind` gibt es keinen Weg, ein bestimmtes Skript zum Ziel zu machen;
`tv_pine_get_script_source` liest nur, es fasst den Editor nicht an). Erst
danach folgt derselbe Aufruf
nach `pine_bind` und liefert `saved_updated`. Rot und Gruen stehen damit im
selben Testkoerper nebeneinander, ohne dass Code zurueckgedreht werden muss.

Ein gruener Status allein belegt nichts (Kernlehre): geprueft
wird zusaetzlich der Inhalt BEIDER Skripte in der Cloud -- das Zielskript
traegt den neuen Marker, das zuvor gebundene ist unberuehrt.

**Aufbau ueber `pine_create_editor_template -> pine_set_editor_source -> pine_save`, nicht mehr ueber
TradingViews Menuepunkte (Nachtrag 01.08.2026):** der erste Test dieser
Datei legte beide Ausgangsskripte frueher ueber `_bind_via_rename_menu()`
("Umbenennen...") und `_copy_via_menu()` ("Kopie erstellen") an -- beide
Wege setzen voraus, dass die Session zu Beginn UNGEBUNDEN ist (sonst
benennt "Umbenennen..." ein bestehendes Skript um, statt ein neues
anzulegen, und wird seit einer eigenen Absicherung deshalb bewusst
verweigert). Im Vollauf ist die Session nach vorangegangenen Pine-Tests
aber regelmaessig bereits gebunden -- der Testaufbau brach dort ab, bevor
der eigentliche Bindungswechsel ueberhaupt gemessen wurde. Der Testkoerper
nutzt jetzt `_create_cloud_script_via_new_and_save()` (definiert in
`test_pine_live_smoke.py`, importiert wie zuvor) fuer BEIDE Skripte -- das
funktioniert unabhaengig vom Ausgangszustand, weil `pine_create_editor_template` die Session
vor jeder Neuanlage selbst entbindet. Danach ist die Session ausdruecklich
an das ZWEITE, ANDERE Skript (B) gebunden -- diese Ausgangslage wird
gemessen und geprueft, bevor `pine_bind` sie auf das Ziel (A) umstellt.

Ausschliesslich eigene `zz_test_`-Skripte auf dem Testlayout (aBcDeFgH), nie
ein Bestandsskript; die Aufraeumung im `finally` folgt dem Kontostand
(`pine_scripts_state_guard.py`), nicht einer selbst gefuehrten Namensliste --
ein Ueberschuss gegenueber der Vorher-Menge mit `zz_test_`-Praefix wird
entfernt, auch wenn ein Test seinen eigenen Erfolg nie verbucht hat. Ein
normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_pine_bind_live_smoke.py
"""

from __future__ import annotations

import asyncio
import secrets

import pytest

from cdp import connection
from tools import pine_bind, pine_common, pine_save, pine_scripts, pine_source
from tools.chart_common import resolve_chart_client

from pine_scripts_state_guard import cleanup_new_test_scripts_now, snapshot_ids_now
from test_pine_live_smoke import _bind_via_rename_menu, _create_cloud_script_via_new_and_save

pytestmark = pytest.mark.live


def test_live_pine_bind_bindet_bestehendes_skript_und_pine_save_aktualisiert_es(protected_chart_state) -> None:
    """Session an B gebunden (Ausgangslage, ausdruecklich hergestellt und
    gemessen -- nicht abgewartet), Ziel A -- das schon vorher als eigenes
    Cloud-Skript existiert -- binden, `pine_save(A)` aktualisiert A und
    laesst B unberuehrt.

    Aufbau ueber den regulaeren Erfolgspfad `pine_create_editor_template -> pine_set_editor_source ->
    pine_save` (Helfer `_create_cloud_script_via_new_and_save()`, s. dort):
    legt zuerst A an (Session danach an A gebunden), dann B (Session danach
    an B gebunden -- `pine_create_editor_template` entbindet vor jeder Neuanlage zuverlaessig,
    unabhaengig vom vorherigen Bindungszustand). Damit steht die geforderte
    Ausgangslage -- Session an ein ANDERES Skript als das Ziel gebunden --
    fest, bevor `pine_bind` ueberhaupt aufgerufen wird."""
    suffix = secrets.token_hex(4)
    name_a = f"zz_test_bind_a_{suffix}"
    name_b = f"zz_test_bind_b_{suffix}"
    marker_a = f"MARKER_A_{suffix}"
    marker_b = f"MARKER_B_{suffix}"
    marker_updated = f"MARKER_UPDATED_{suffix}"

    source_a = f'//@version=6\nindicator("{name_a}")\nplot(close)\n// {marker_a}\n'
    source_b = f'//@version=6\nindicator("{name_b}")\nplot(close)\n// {marker_b}\n'
    source_updated = f'//@version=6\nindicator("{name_a}")\nplot(close)\n// {marker_updated}\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        # Sicher an dieser Stelle (und nur hier): der Testkoerper hat noch
        # nichts angelegt, ein Skip verwirft also keinen echten Fehlschlag.
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        async def setup_scenario() -> tuple[dict, dict, dict, dict, dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure

                new_a, set_a, save_a_created = await _create_cloud_script_via_new_and_save(name_a, source_a)
                new_b, set_b, save_b_created = await _create_cloud_script_via_new_and_save(name_b, source_b)
                # pine_save schliesst den Editor nach jedem Aufruf immer
                # (s. pine_save.py) -- der Bindungszeiger sitzt am
                # Titel-Button, der nur bei offenem Editor im DOM haengt.
                # Vor dem Lesen deshalb selbst wieder oeffnen, statt eine
                # offene Session vorauszusetzen, und den Erfolg pruefen.
                assert await pine_common.ensure_editor_open(client)
                binding_before_bind = await pine_common.get_binding_state(client)

                return new_a, set_a, save_a_created, new_b, set_b, save_b_created, binding_before_bind
            finally:
                await connection.close_all()

        (
            new_a,
            set_a,
            save_a_created,
            new_b,
            set_b,
            save_b_created,
            binding_before_bind,
        ) = asyncio.run(setup_scenario())

        assert new_a["ok"] is True, new_a
        assert set_a["ok"] is True, set_a
        assert save_a_created["ok"] is True and save_a_created["status"] == "saved_new", save_a_created

        assert new_b["ok"] is True, new_b
        assert set_b["ok"] is True, set_b
        assert save_b_created["ok"] is True and save_b_created["status"] == "saved_new", save_b_created

        # Beleg der geforderten Ausgangslage: die Session steht ausdruecklich
        # auf B, einem ANDEREN Skript als dem gleich angesteuerten Ziel A.
        assert binding_before_bind.get("ok") is True and binding_before_bind.get("bound") is True, binding_before_bind
        bound_name_before = (binding_before_bind.get("script_name") or "").strip().lower()
        bound_title_before = (binding_before_bind.get("script_title") or "").strip().lower()
        assert name_b.lower() in (bound_name_before, bound_title_before), binding_before_bind
        assert name_a.lower() not in (bound_name_before, bound_title_before), binding_before_bind

        async def bind_and_update_scenario() -> tuple[dict, dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure

                # ROT: ohne Bindungswechsel ist A nicht erreichbar.
                blocked = await pine_save.pine_save({"name": name_a})

                # GRUEN: der Bindungswechsel ueber TradingViews Oeffnen-Dialog
                # -- funktioniert, OBWOHL die Session gerade an B (ein
                # anderes Skript) gebunden ist.
                bound = await pine_bind.pine_bind({"name": name_a})
                # pine_bind laesst den Editor bei Erfolg offen (anders als
                # pine_save), das ist aber kein zugesicherter Vertrag --
                # die Vorbedingung fuer den Bindungszeiger wird deshalb
                # auch hier selbst hergestellt statt vorausgesetzt.
                assert await pine_common.ensure_editor_open(client)
                binding_after = await pine_common.get_binding_state(client)

                await pine_source.pine_set_editor_source({"source": source_updated})
                save_a_updated = await pine_save.pine_save({"name": name_a})

                return blocked, bound, binding_after, save_a_updated
            finally:
                await connection.close_all()

        blocked, bound, binding_after, save_a_updated = asyncio.run(bind_and_update_scenario())

        # Beleg 1 (rot): derselbe Aufruf scheitert ohne Bindungswechsel --
        # und zwar folgenlos, ohne Tastendruck.
        assert blocked["ok"] is False, blocked
        assert blocked["status"] == "bound_to_different_script", blocked

        # Beleg 2 (gruen): pine_bind stellt den Bindungszeiger um.
        assert bound["ok"] is True, bound
        assert bound["status"] == "bound", bound
        assert bound["data"]["script_id"], bound
        assert (bound["data"]["previous_script_name"] or "").lower() == name_b.lower(), bound
        assert binding_after.get("bound") is True, binding_after
        bound_name = (binding_after.get("script_name") or "").strip().lower()
        bound_title = (binding_after.get("script_title") or "").strip().lower()
        assert name_a.lower() in (bound_name, bound_title), binding_after

        # Beleg 3: derselbe pine_save-Aufruf aktualisiert jetzt das Zielskript.
        assert save_a_updated["ok"] is True, save_a_updated
        assert save_a_updated["status"] == "saved_updated", save_a_updated

        # Beleg 4: die Cloud belegt es -- A traegt den neuen Stand, B nicht.
        async def readback_scenario() -> tuple[dict, dict]:
            try:
                return (
                    await pine_scripts.pine_get_script_source({"name": name_a}),
                    await pine_scripts.pine_get_script_source({"name": name_b}),
                )
            finally:
                await connection.close_all()

        read_a, read_b = asyncio.run(readback_scenario())
        assert read_a["ok"] is True, read_a
        assert read_b["ok"] is True, read_b
        source_in_a = read_a["data"]["source"].replace("\r\n", "\n")
        source_in_b = read_b["data"]["source"].replace("\r\n", "\n")
        assert marker_updated in source_in_a, source_in_a
        assert marker_b not in source_in_a, source_in_a
        # A wurde aktualisiert, NICHT B -- kein Kollateralschaden am zuvor
        # gebundenen Skript.
        assert marker_b in source_in_b, source_in_b
        assert marker_updated not in source_in_b, source_in_b
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_pine_bind_bricht_bei_ungespeicherten_aenderungen_ab(protected_chart_state) -> None:
    """Traegt der Editor ungespeicherte Aenderungen, wird der
    Bindungswechsel gar nicht erst begonnen -- TradingViews Rueckfrage "Das
    Script speichern, bevor Sie ein neues oeffnen?" wird weder mit
    "Speichern" (ueberschreibt ein Cloud-Skript) noch mit "Nicht speichern"
    (verwirft Nutzerarbeit) beantwortet.

    Das Ziel ist ein garantiert NICHT vorhandener Name: der Abbruch muss
    `unsaved_changes_in_editor` melden, nicht `script_not_found` -- das
    belegt, dass er VOR jeder Dialog- und Zeilensuche greift."""
    suffix = secrets.token_hex(4)
    name_c = f"zz_test_bind_c_{suffix}"
    missing_name = f"zz_test_bind_gibt_es_nicht_{suffix}"
    base_source = f'//@version=6\nindicator("{name_c}")\nplot(close)\n'
    changed_source = f'//@version=6\nindicator("{name_c}")\nplot(open)\n// ungespeichert {suffix}\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        # Sicher an dieser Stelle (und nur hier): der Testkoerper hat noch
        # nichts angelegt, ein Skip verwirft also keinen echten Fehlschlag.
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        async def scenario() -> tuple[dict, dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                assert await pine_common.ensure_editor_open(client)

                await pine_source.pine_set_editor_source({"source": base_source})
                bind_c = await _bind_via_rename_menu(client, name_c)

                await pine_source.pine_set_editor_source({"source": changed_source})
                await asyncio.sleep(0.8)

                result = await pine_bind.pine_bind({"name": missing_name})
                binding_after = await pine_common.get_binding_state(client)
                dialog_after = await pine_common.is_unsaved_changes_dialog_open(client)

                return bind_c, result, binding_after, dialog_after
            finally:
                await connection.close_all()

        bind_c, result, binding_after, dialog_after = asyncio.run(scenario())

        assert bind_c["ok"] is True and bind_c["status"] == "saved_new", bind_c

        assert result["ok"] is False, result
        assert result["status"] == "unsaved_changes_in_editor", result
        assert result["warnings"], result

        # Nichts angefasst: die Bindung steht unveraendert auf C ...
        assert binding_after.get("bound") is True, binding_after
        bound_name = (binding_after.get("script_name") or "").strip().lower()
        bound_title = (binding_after.get("script_title") or "").strip().lower()
        assert name_c.lower() in (bound_name, bound_title), binding_after
        # ... und es steht kein Speichern-Dialog offen, den jemand haette
        # beantworten muessen.
        assert dialog_after.get("present") is False, dialog_after
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup
