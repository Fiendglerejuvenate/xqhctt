"""Live-Regressionstests: Phantom-Bindung + Hydration-Race.

Eigenes Modul statt Anbau an `test_pine_live_smoke.py` (auf dessen bereits
1260 Zeilen abgesprochen) -- beide gemessenen Befunde
gehoeren inhaltlich zusammen und sind eigenstaendig genug fuer eine eigene
Datei, ohne die bestehende Sammlung weiter aufzublaehen.

**Befund 1 (Hydration-Race, gemessen 25.07.2026, Streuung nachgemessen in
Kontrollrunde 1):** ein GERADE ERST per `tab_open_new_and_activate` geoeffneter Tab kann
`get_binding_state()` DIREKT NACH einem erfolgreichen `ensure_editor_open()`
einmalig VERALTET liefern (`bound:false`), obwohl die Session tatsaechlich
bereits an ein Cloud-Skript gebunden ist -- ein Hydration-Race der
PineFacade/Redux-Anbindung, nicht des Monaco-Editors selbst. Ueber 10
unabhaengige frische Tab-Aufbauten gemessen: 0.058s bis 0.228s bis zur ersten
korrekten `bound:true`-Lesung, keine ok:false-Lesungen nach erfolgreichem
`ensure_editor_open()`. `pine_common.get_binding_state_stable()`
schliesst das ASYMMETRISCH: `bound:true` sofort verlaesslich, `bound:false`
erst nach dem vollen 2.0s-Poll-Fenster (nicht nach einem blossen
Wertvergleich zweier Lesungen -- der haette zwei fruehe, zufaellig
uebereinstimmende `false`-Werte faelschlich als stabil durchgehen lassen, s.
`pine_common.py`-Docstring). Dieser Test belegt live, dass ein frischer Tab
denselben Bindungszustand wie sein Ursprungstab meldet, sobald
`get_binding_state_stable()` fertig ist -- ohne Race-Fenster.

**Befund 2 (Loeschen einer gebundenen Session, gemessen 25.07.2026):** ZWEI
gezielte Reproduktionsversuche (Loeschen im selben Tab; Loeschen ueber einen
zweiten Tab mit Rueckwechsel zum ersten) zeigten beide Mal, dass TradingView
den Redux-Bindungszeiger beim Loeschen zuverlaessig zuruecksetzt
(`bound:false` danach) -- KEIN Phantom in beiden reproduzierten Faellen. Ein
`pine_save`-Aufruf mit dem vormaligen Namen nimmt danach korrekt den
UNGEBUNDENEN Zweig und legt ehrlich ein NEUES Skript an (`saved_new`), statt
faelschlich `saved_updated` zu melden. Der Altmechanismus, der die
einmalige Phantom-Bindung (`TV_MCP_LIVE_TEST_DIALOGCHECK_
28c05e37`) erzeugt hat, blieb trotz beider Versuche unreproduziert -- offen
dokumentiert, NICHT stillschweigend als erledigt behandelt. Dieser Test belegt
den REPRODUZIERBAREN, sicheren Teil als Regressionsschutz.

Ausschliesslich eigene `zz_test_`-Skripte auf dem Testlayout (aBcDeFgH), nie
ein Bestandsskript. Ein normaler Testlauf ueberspringt diese Datei. Manuell
anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_pine_binding_live_smoke.py

**Nacharbeit (25.07.2026, nach einem Fehlschlag im vollen `-m live`-Lauf):**
die urspruengliche Fassung stellte die JEWEILS EIGENE Ausgangsbindung ueber
ein plain `pine_save({"name": test_name})` her -- das setzt voraus, dass die
Session zu diesem Zeitpunkt UNGEBUNDEN ist. In einem vollen Lauf (viele
vorangegangene Pine-Tests in derselben warmen Sitzung) ist das NICHT der
Regelfall (s. `test_pine_live_smoke.py`-Moduldocstring: "JEDER Testlauf nach
dem ersten... trifft zuverlaessig genau diesen Sicherheitspfad") -- die
Session war bereits an ein FREMDES Skript (Rest eines vorangegangenen Tests)
gebunden, `pine_save` brach dadurch korrekt (!) mit `bound_to_different_
script` ab, bevor der eigentliche Testkoerper ueberhaupt begann. Kein Bug in
`pine_save` -- ein Bug in der Testvorbereitung dieses Moduls.
Behoben nach demselben, bereits in `test_pine_live_smoke.py` bewaehrten
Muster: `_bind_via_rename_menu()` bindet die Session DETERMINISTISCH an das
selbst gewaehlte Ziel, UNABHAENGIG vom aktuellen Bindungszustand (umgeht
`pine_save.py`s Ctrl+S-Sicherheitspruefung ueber TradingViews eigenen
"Umbenennen..."-Menuepunkt, s. dortiger Docstring) -- genutzt fuer den
JEWEILS ERSTEN Bindungsschritt beider Tests unten, der eigentliche
`pine_save`-Aufruf (die Kernmessung) bleibt unveraendert der reguläre
Produktweg."""

from __future__ import annotations

import asyncio
import secrets

import pytest

from cdp import connection
from tools import pine_common, pine_save, pine_scripts, pine_source, tab_manage
from tools.chart_common import resolve_chart_client

from pine_scripts_state_guard import (
    OPEN_TITLE_MENU_EXPRESSION as _OPEN_TITLE_MENU_EXPRESSION,
    _delete_test_script_by_exact_name,
    cleanup_new_test_scripts_now,
    snapshot_ids_now,
)
from test_pine_live_smoke import _MENU_ITEM_COUNT_EXPRESSION, _bind_via_rename_menu

pytestmark = pytest.mark.live

# Derselbe Menuepunkt-Zugriff wie `_bind_via_rename_menu()`, nur
# fuer "Kopie erstellen" -- der Weg, der eine GEBUNDENE Session mit leerem
# `created` hinterlaesst (s. Testdocstring unten). Kein `data-name`/`data-qa-id`
# am Menuepunkt vorhanden (gemessen 25.07.2026), deshalb Textanker wie beim
# Umbenennen-Helfer.
_CLICK_COPY_MENU_ITEM_EXPRESSION = """
(function () {
  var items = document.querySelectorAll('[role="menuitem"]');
  for (var i = 0; i < items.length; i++) {
    if ((items[i].textContent || "").indexOf("Kopie erstellen") !== -1) {
      if (items[i].getAttribute("aria-disabled") === "true") {
        return { ok: false, reason: "copy_item_disabled" };
      }
      items[i].click();
      return { ok: true };
    }
  }
  return { ok: false, reason: "copy_item_not_found" };
})();
"""


async def _copy_via_menu(client, name: str, *, sleep=None) -> dict:
    """Legt ueber TradingViews Menuepunkt "Kopie erstellen" ein NEUES
    Cloud-Skript unter `name` an und bindet die Session daran.

    Wie `_bind_via_rename_menu()` ein reiner Testaufbau ueber TradingViews
    eigene Oberflaeche -- er fasst nie ein Bestandsskript an, sondern legt
    ausschliesslich das selbst benannte Ziel an. Gebraucht wird genau dieser
    Weg, weil er als einziger den gemessenen Zustand herstellt, um den es
    hier geht: gebundene Session mit LEEREM `created`.

    "Kopie erstellen" ist nur bei GESPEICHERTEM Editor-Stand anklickbar
    (gemessen 25.07.2026: bei ungespeicherten Aenderungen `aria-disabled=
    "true"`) -- der Aufrufer bindet deshalb vorher ueber
    `_bind_via_rename_menu()`, das mit einem Speichervorgang endet."""
    sleeper = sleep or asyncio.sleep

    menu_state = await client.evaluate(_MENU_ITEM_COUNT_EXPRESSION)
    if not menu_state.get("ok"):
        return {"ok": False, "reason": "menu_state_check_failed", "detail": menu_state}
    if menu_state.get("count", 0) == 0:
        opened = await client.evaluate(_OPEN_TITLE_MENU_EXPRESSION)
        if not opened.get("ok"):
            return opened
        await sleeper(0.8)

    clicked = await client.evaluate(_CLICK_COPY_MENU_ITEM_EXPRESSION)
    if not clicked.get("ok"):
        return clicked

    dialog_state = {"ok": True, "present": False}
    for _attempt in range(pine_save.POST_CTRL_S_POLL_ATTEMPTS):
        await sleeper(pine_save.POST_CTRL_S_POLL_INTERVAL)
        dialog_state = await client.evaluate(pine_save.DIALOG_STATE_EXPRESSION)
        if not dialog_state.get("ok"):
            return {"ok": False, "reason": "copy_dialog_check_failed", "detail": dialog_state}
        if dialog_state.get("present"):
            break
    if not dialog_state.get("present"):
        return {"ok": False, "reason": "copy_dialog_did_not_open"}

    return await pine_save.complete_naming_dialog(client, name, sleep=sleep)


def test_live_binding_state_stable_ueberlebt_hydration_race_auf_frischem_tab(
    protected_chart_state,
) -> None:
    """Befund 1: ein frischer `tab_open_new_and_activate`-Tab meldet ueber
    `get_binding_state_stable()` denselben Bindungszustand wie der
    Ursprungstab -- kein veralteter `bound:false`-Zwischenwert nach
    `ensure_editor_open()`."""
    test_name = f"zz_test_hydration_{secrets.token_hex(4)}"
    source = f'//@version=6\nindicator("{test_name}")\nplot(close)\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        # Sicher an dieser Stelle (und nur hier): der Testkoerper hat noch
        # nichts angelegt, ein Skip verwirft also keinen echten Fehlschlag.
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")
    tab2_id: str | None = None

    try:
        async def bind_tab1() -> dict:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                await pine_common.ensure_editor_open(client)
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": source})
                # `_bind_via_rename_menu()`, NICHT plain `pine_save()`: in
                # einem vollen Live-Lauf ist die Session zu diesem Zeitpunkt
                # bereits an EIN FREMDES Skript eines vorangegangenen Tests
                # gebunden (Regelfall, s. Modulkommentar) -- ein plain
                # `pine_save` wuerde dort korrekt (!) mit
                # `bound_to_different_script` abbrechen. Diese Bindungs-
                # herstellung ist nicht die Kernmessung dieses Tests, deshalb
                # der bereits bewaehrte, bindungszustand-unabhaengige Weg.
                bind_result = await _bind_via_rename_menu(client, test_name)
                return bind_result
            finally:
                await connection.close_all()

        save_result = asyncio.run(bind_tab1())
        assert save_result["ok"] is True and save_result["status"] == "saved_new", save_result

        async def hydration_scenario() -> tuple[dict, dict, dict]:
            try:
                new_tab = await tab_manage.tab_open_new_and_activate({})
                assert new_tab["ok"] is True, new_tab
                tab2_target_id = new_tab["data"]["target_id"]

                client2, _cfg2, failure2 = await resolve_chart_client({})
                assert failure2 is None, failure2

                opened = await pine_common.ensure_editor_open(client2)
                assert opened is True

                # KERNMESSUNG: die STABILE Variante MUSS den korrekten,
                # bereits auf Tab 1 gesetzten Bindungszustand liefern -- kein
                # roher Erstwert, der noch mitten im Hydration-Race steckt.
                binding = await pine_common.get_binding_state_stable(client2)

                close_result = await tab_manage.tab_close({"tab_index": _index_of(await tab_manage.tab_list({}), tab2_target_id)})
                return binding, close_result, new_tab
            finally:
                await connection.close_all()

        binding, close_result, new_tab = asyncio.run(hydration_scenario())
        tab2_id = new_tab["data"]["target_id"]

        assert binding.get("ok") is True, binding
        assert binding.get("bound") is True, binding
        bound_name = (binding.get("script_name") or "").strip().lower()
        bound_title = (binding.get("script_title") or "").strip().lower()
        assert test_name.lower() in (bound_name, bound_title), binding
        assert close_result.get("ok") is True, close_result
        tab2_id = None  # bereits sauber geschlossen
    finally:
        if tab2_id is not None:
            async def force_close_tab2() -> None:
                try:
                    tabs = await tab_manage.tab_list({})
                    index = _index_of(tabs, tab2_id)
                    if index is not None:
                        await tab_manage.tab_close({"tab_index": index})
                finally:
                    await connection.close_all()

            asyncio.run(force_close_tab2())

        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def _index_of(tab_list_result: dict, target_id: str) -> int | None:
    for entry in tab_list_result["data"]["tabs"]:
        if entry["id"] == target_id:
            return entry["tab_index"]
    return None


def test_live_pine_save_nach_geloeschtem_skript_nimmt_sicheren_unbound_zweig(
    protected_chart_state,
) -> None:
    """Befund 2: nach dem Loeschen des vormals gebundenen
    Skripts ueber `pine_save`s eigenen Kanal (Ctrl+O-Dialog, derselbe Tab)
    nimmt ein erneuter `pine_save`-Aufruf MIT DEMSELBEN Namen korrekt den
    UNGEBUNDENEN Zweig -- ehrlich `saved_new` (ein frisches Cloud-Skript
    unter dem alten Namen), NIEMALS ein irrefuehrendes `saved_updated` fuer
    ein Ziel, das es nicht mehr gibt."""
    test_name = f"zz_test_postdelete_{secrets.token_hex(4)}"
    marker_initial = f"MARKER_INITIAL_{secrets.token_hex(4)}"
    marker_after = f"MARKER_AFTER_DELETE_{secrets.token_hex(4)}"
    source_initial = f'//@version=6\nindicator("{test_name}")\nplot(close)\n// {marker_initial}\n'
    source_after = f'//@version=6\nindicator("{test_name}")\nplot(close)\n// {marker_after}\n'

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

                await pine_common.ensure_editor_open(client)
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": source_initial})
                # `_bind_via_rename_menu()` statt plain `pine_save()` fuer die
                # AUSGANGSBINDUNG -- s. Modulkommentar: in einem vollen Lauf
                # ist die Session zu diesem Zeitpunkt bereits an ein fremdes
                # Skript gebunden, ein plain `pine_save` wuerde dort korrekt
                # mit `bound_to_different_script` abbrechen, bevor der
                # eigentliche Testkoerper (Loeschen + zweiter `pine_save`-
                # Aufruf, die Kernmessung) ueberhaupt beginnt.
                save_result = await _bind_via_rename_menu(client, test_name)

                delete_result = await _delete_test_script_by_exact_name(
                    client, test_name, before_ids=scripts_before
                )

                binding_after_delete = await pine_common.get_binding_state_stable(client)

                # Editor-Inhalt fuer den zweiten Speicherversuch neu setzen --
                # das Loeschen selbst aendert den sichtbaren Editor-Inhalt
                # (Reset auf ein leeres Template, gemessen), nicht nur die Bindung.
                await pine_source.pine_set_editor_source({"source": source_after})
                second_save_result = await pine_save.pine_save({"name": test_name})

                return save_result, delete_result, binding_after_delete, second_save_result
            finally:
                await connection.close_all()

        save_result, delete_result, binding_after_delete, second_save_result = asyncio.run(scenario())

        assert save_result["ok"] is True and save_result["status"] == "saved_new", save_result
        assert delete_result.get("ok") is True, delete_result

        # Beleg: die Bindung ist nach dem Loeschen ZURUECKGESETZT (kein Phantom
        # in diesem reproduzierten Fall) -- s. Moduldocstring, Befund 2.
        assert binding_after_delete.get("ok") is True, binding_after_delete
        assert binding_after_delete.get("bound") is False, binding_after_delete

        # KERNMESSUNG: ehrlich saved_new, NIEMALS saved_updated fuer ein Ziel,
        # das gar nicht mehr existiert.
        assert second_save_result["ok"] is True, second_save_result
        assert second_save_result["status"] == "saved_new", second_save_result

        async def readback_scenario() -> dict:
            try:
                return await pine_scripts.pine_get_script_source({"name": test_name})
            finally:
                await connection.close_all()

        open_result = asyncio.run(readback_scenario())
        assert open_result["ok"] is True, open_result
        read_source = open_result["data"]["source"].replace("\r\n", "\n")
        assert marker_after in read_source, (marker_after, read_source)
        assert marker_initial not in read_source, (marker_initial, read_source)
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_kopie_erstellen_bleibt_gebunden_und_pine_save_schreibt_nicht_hinein(
    protected_chart_state,
) -> None:
    """Nach TradingViews Menuepunkt "Kopie erstellen" ist die
    Editor-Session an das neu angelegte Cloud-Skript GEBUNDEN, obwohl der
    Redux-Zustand `created` LEER laesst.

    **Der Schaden, live reproduziert (25.07.2026) und mit diesem Test dauerhaft
    ausgeschlossen:** solange `get_binding_state()` seine Bindung allein an
    `created !== ""` festmachte, meldete es hier `bound:false` -- stabil, ueber
    Minuten und ueber mehrere Prozesse hinweg, also KEIN Hydration-Race.
    `pine_save` nahm daraufhin den ungebundenen Zweig, drueckte Ctrl+S, schrieb
    damit live in das gebundene Skript und meldete
    `ok:false`/`saved_without_naming_dialog` -- exakt der bereits geschlossene
    Datenverlustpfad (gespeichert, aber als Misserfolg gemeldet). Inzwischen
    fuehrt `scriptIdPart` das Merkmal, `created` zaehlt nur noch zusaetzlich
    (s. Kopfkommentar von `cdp/js/pine_editor_binding_state.js` samt
    Gegenmessung an einer tatsaechlich ungebundenen Session).

    Zwei Aussagen werden geprueft: der Bindungszustand meldet die Bindung
    (`bound:true` mit `script_id`), UND `pine_save` mit einem ABWEICHENDEN
    Zielnamen bricht folgenlos ab (`bound_to_different_script`), ohne dass
    der Marker im gebundenen Cloud-Skript landet."""
    base_name = f"zz_test_binding_base_{secrets.token_hex(4)}"
    copy_name = f"zz_test_binding_copy_{secrets.token_hex(4)}"
    other_name = f"zz_test_binding_other_{secrets.token_hex(4)}"
    marker = f"MARKER_DARF_NICHT_LANDEN_{secrets.token_hex(4)}"
    base_source = f'//@version=6\nindicator("{base_name}")\nplot(close)\n'
    marker_source = f'//@version=6\nindicator("{base_name}")\nplot(close)\n// {marker}\n'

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

                await pine_common.ensure_editor_open(client)
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": base_source})
                # Ausgangsbindung bindungszustand-unabhaengig herstellen
                # (s. Modulkommentar) -- endet mit einem Speichervorgang und
                # macht damit "Kopie erstellen" ueberhaupt erst anklickbar.
                bind_result = await _bind_via_rename_menu(client, base_name)

                copy_result = await _copy_via_menu(client, copy_name)
                binding_after_copy = await pine_common.get_binding_state_stable(client)

                # KERNMESSUNG: ein Speicherversuch auf ein ANDERES Ziel darf
                # die bestehende Bindung nicht anfassen.
                await pine_source.pine_set_editor_source({"source": marker_source})
                save_result = await pine_save.pine_save({"name": other_name})

                return bind_result, copy_result, binding_after_copy, save_result
            finally:
                await connection.close_all()

        bind_result, copy_result, binding_after_copy, save_result = asyncio.run(scenario())

        assert bind_result["ok"] is True and bind_result["status"] == "saved_new", bind_result
        assert copy_result["ok"] is True and copy_result["status"] == "saved_new", copy_result

        # Beleg 1: die Bindung wird ueberhaupt erkannt.
        assert binding_after_copy.get("ok") is True, binding_after_copy
        assert binding_after_copy.get("bound") is True, binding_after_copy
        assert binding_after_copy.get("script_id"), binding_after_copy
        bound_name = (binding_after_copy.get("script_name") or "").strip().lower()
        bound_title = (binding_after_copy.get("script_title") or "").strip().lower()
        assert copy_name.lower() in (bound_name, bound_title), binding_after_copy

        # Beleg 2: pine_save bricht folgenlos ab, statt in die Bindung zu
        # schreiben -- kein Tastendruck, kein neues Skript.
        assert save_result["ok"] is False, save_result
        assert save_result["status"] == "bound_to_different_script", save_result

        async def readback_scenario() -> dict:
            try:
                return await pine_scripts.pine_get_script_source({"name": copy_name})
            finally:
                await connection.close_all()

        open_result = asyncio.run(readback_scenario())
        assert open_result["ok"] is True, open_result
        assert marker not in open_result["data"]["source"], open_result["data"]["source"]
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup
