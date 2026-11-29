# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Beobachtungsliste gegen einen echten
Windows-Browser im Entwicklungskonto (Free-Plan).

`get`, `add`, `remove` und `clear` laufen auf der aktiven, vorhandenen Liste
des Entwicklungskontos (`active_dev_watchlist`, s. `watchlist_state_guard.py`)
-- der Free-Plan laesst keine weitere Liste zu (gemessen 16.09.2026). Was eine
eigene Liste braucht (`new`, `delete`, der Rot-Nachweis des Listen-Waechters),
ist hier nicht herstellbar und ueberspringt sich mit Grund; gemessen wird es
nur auf ausdrueckliche Freigabe am Produktionsprofil.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann:
dass der React-Fiber-Lese-Weg (`watchlist_tree_symbols.js`) in der echten
Seite tatsächlich greift, dass Hinzufügen/Entfernen/Leeren/Löschen/
Anlegen über die echte Oberfläche wirken, UND dass der Testlisten-
Zustandsschutz selbst in beide Richtungen funktioniert (rot->grün-Nachweis,
Vorbild `test_chart_state_guard_live.py`).

Ein zweiter Block (`test_live_grosse_liste_...`) belegt zusätzlich den
React-Fiber-Entfernweg (`watchlist_remove_symbol_fiber.js`) an einer Liste,
die deutlich über der virtualisierten DOM-Fenstergröße liegt -- ein Symbol
aus dem hinteren Drittel wird gezielt außerhalb des gerenderten Ausschnitts
gehalten (Baum an den Anfang gescrollt), bevor es entfernt wird.

Ein normaler Testlauf überspringt diese Datei. Manuell anstoßen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_watchlist_live_smoke.py
"""

from __future__ import annotations

import asyncio
import json

import pytest

import watchlist_state_guard
from cdp import connection
from tools import (
    watchlist_clear,
    watchlist_delete,
    watchlist_get,
    watchlist_manage,
    watchlist_remove,
    watchlist_write,
)
from tools.chart_common import resolve_chart_client

pytestmark = pytest.mark.live

TEST_NAME = watchlist_state_guard.TEST_WATCHLIST_NAME

_BRAUCHT_EIGENE_LISTE = pytest.mark.skip(
    reason=(
        "braucht eine eigene Beobachtungsliste -- im Free-Plan des Entwicklungskontos nicht "
        "anlegbar; Messung nur auf ausdrueckliche Freigabe am Produktionsprofil"
    )
)

# Seit 04.08.2026: von 68 auf 40 aktive Binance-USDT-Paare gekürzt
# (Laufzeit -- jedes Symbol geht einzeln über den Oberflächenweg hinein).
# Die Liste muss über den Zeilen bleiben, die gleichzeitig im virtualisierten
# Baum stehen, damit ein Symbol aus dem hinteren Drittel außerhalb des
# gerenderten Ausschnitts liegt, sobald der Baum an den Anfang gescrollt ist.
# Gemessen am 04.08.2026: rund 33 gerenderte Zeilen. Der Test braucht die
# Reserve ZWEIMAL hintereinander (Einzel-Entfernen, danach die gemischte
# Mehrfachauswahl) -- mit 34 lief der zweite Durchgang leer (StopIteration in
# der Kandidatensuche), 40 lässt dafür rund sieben Symbole Luft. Rendert
# TradingView den Baum künftig höher, ist diese Zahl die erste Stelle, die
# nachgezogen werden muss (der Test meldet das über "kein nicht gerendertes
# Symbol im hinteren Drittel").
_LARGE_LIST_TICKERS = (
    "BTC", "ETH", "BNB", "XRP", "ADA", "SOL", "DOGE", "DOT", "TRX", "LTC",
    "BCH", "LINK", "ATOM", "XLM", "ETC", "FIL", "APT", "ARB", "OP", "NEAR",
    "INJ", "SUI", "SEI", "TIA", "RUNE", "AAVE", "UNI", "SNX", "CRV", "COMP",
    "YFI", "SUSHI", "ZRX", "BAT", "ENJ", "MANA", "SAND", "AXS", "GALA", "CHZ",
)


def _large_list_symbols() -> list[str]:
    return [f"BINANCE:{ticker}USDT" for ticker in _LARGE_LIST_TICKERS]


_RENDERED_TREE_SYMBOLS_JS = (
    '(() => {'
    '  const tree = document.querySelector(\'[data-name="tree"]\');'
    '  if (!tree) return {ok: false};'
    '  const rows = tree.querySelectorAll("[data-symbol-full]");'
    '  const symbols = [];'
    '  for (let i = 0; i < rows.length; i++) symbols.push(rows[i].getAttribute("data-symbol-full"));'
    '  return {ok: true, symbols: symbols};'
    "})();"
)

# Ein reines Setzen von `scrollTop` löst kein Re-Render der Virtualisierung
# aus (gemessen) -- erst ein zusätzliches `scroll`-Event tut das.
_SCROLL_TREE_TO_TOP_JS = (
    '(() => {'
    '  const tree = document.querySelector(\'[data-name="tree"]\');'
    '  if (!tree) return {ok: false};'
    '  const widget = tree.closest(".widgetbar-widget");'
    '  const scrollable = widget && widget.querySelector(\'[class*="listContainer-"]\');'
    '  if (!scrollable) return {ok: false};'
    "  scrollable.scrollTop = 0;"
    '  scrollable.dispatchEvent(new Event("scroll", {bubbles: true}));'
    "  return {ok: true};"
    "})();"
)


async def _read_rendered_tree_symbols() -> list[str]:
    """Liest NUR die aktuell im (virtualisierten) DOM stehenden Zeilen --
    Gegenprobe zum vollständigen Fiber-Read, um zu belegen, dass ein
    Zielsymbol wirklich außerhalb des gerenderten Ausschnitts liegt."""
    client, _config, failure = await resolve_chart_client({})
    if failure is not None:
        pytest.skip(f"Chart-Client nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
    try:
        await client.evaluate(_SCROLL_TREE_TO_TOP_JS)
        result = await client.evaluate(_RENDERED_TREE_SYMBOLS_JS)
        return result.get("symbols", []) if result.get("ok") else []
    finally:
        await connection.close_all()


def test_live_watchlist_get_add_remove_clear_auf_vorhandener_liste(active_dev_watchlist) -> None:
    """Der Funktionsdurchlauf von `get`, `add`, `remove` und `clear` auf der
    aktiven Liste des Entwicklungskontos (zu Beginn geleert).
    `tv_watchlist_add` läuft einmal mit einem einzelnen Symbol-String, einmal
    mit einem JSON-Array -- beide liefern dieselbe je-Symbol-Aufschlüsselung
    (added/already_contained/not_found)."""
    list_name = active_dev_watchlist

    async def scenario() -> dict:
        protokoll: dict = {}

        get_empty = await watchlist_get.watchlist_get_active_list_symbols({})
        assert get_empty["ok"] is True, get_empty
        assert get_empty["data"]["symbols"] == [], get_empty
        assert get_empty["data"]["list_name"] == list_name, get_empty

        add_result = await watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT"})
        assert add_result["ok"] is True, add_result
        assert add_result["data"]["added"] == ["BINANCE:BTCUSDT"], add_result
        assert add_result["data"]["already_contained"] == [], add_result
        assert add_result["data"]["list_name"] == list_name, add_result

        add_again = await watchlist_write.watchlist_add({"symbol": "BINANCE:BTCUSDT"})
        assert add_again["ok"] is True, add_again
        assert add_again["data"]["already_contained"] == ["BINANCE:BTCUSDT"], add_again

        get_after_add = await watchlist_get.watchlist_get_active_list_symbols({})
        assert get_after_add["data"]["symbols"] == ["BINANCE:BTCUSDT"], get_after_add
        protokoll["after_add"] = get_after_add["data"]["symbols"]

        array_result = await watchlist_write.watchlist_add(
            {"symbol": '["BINANCE:ETHUSDT","XYZNOTAREALSYMBOL999"]'}
        )
        # Das zweite Symbol gibt es absichtlich nicht -- ein verlangtes Symbol
        # fehlt danach, also ok=false. Das erste kam trotzdem durch (kein
        # pauschaler Abbruch), das steht in added.
        assert array_result["ok"] is False, array_result
        assert array_result["status"] == "symbols_not_found", array_result
        assert array_result["data"]["added"] == ["BINANCE:ETHUSDT"], array_result
        assert array_result["data"]["not_found"] == ["XYZNOTAREALSYMBOL999"], array_result
        protokoll["add_array"] = array_result["data"]

        get_after_array = await watchlist_get.watchlist_get_active_list_symbols({})
        assert set(get_after_array["data"]["symbols"]) == {"BINANCE:BTCUSDT", "BINANCE:ETHUSDT"}, get_after_array

        remove_result = await watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT"})
        assert remove_result["ok"] is True, remove_result
        assert remove_result["data"]["list_name"] == list_name, remove_result

        remove_missing = await watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:BTCUSDT"})
        assert remove_missing["ok"] is False, remove_missing
        assert remove_missing["status"] == "symbol_not_found"

        get_after_remove = await watchlist_get.watchlist_get_active_list_symbols({})
        assert get_after_remove["data"]["symbols"] == ["BINANCE:ETHUSDT"], get_after_remove
        protokoll["after_remove"] = get_after_remove["data"]["symbols"]

        clear_no_confirm = await watchlist_clear.watchlist_remove_all_symbols({"name": list_name})
        assert clear_no_confirm["ok"] is False, clear_no_confirm
        assert clear_no_confirm["status"] == "confirm_required"

        get_unchanged = await watchlist_get.watchlist_get_active_list_symbols({})
        assert get_unchanged["data"]["symbols"] == ["BINANCE:ETHUSDT"], get_unchanged

        clear_result = await watchlist_clear.watchlist_remove_all_symbols({"name": list_name, "confirm": True})
        assert clear_result["ok"] is True, clear_result
        assert clear_result["data"]["after_count"] == 0, clear_result
        assert clear_result["data"]["still_in_inventory"] is True, clear_result
        assert clear_result["data"]["name"] == list_name, clear_result
        protokoll["clear"] = clear_result["data"]

        get_after_clear = await watchlist_get.watchlist_get_active_list_symbols({})
        assert get_after_clear["data"]["symbols"] == [], get_after_clear

        return protokoll

    protokoll = asyncio.run(scenario())
    assert protokoll["clear"]["name"] == list_name


@_BRAUCHT_EIGENE_LISTE
def test_live_watchlist_new_und_delete(protected_test_watchlist) -> None:
    """Anlegen und Löschen einer eigenen Liste `zz_test_watchlist`, inklusive
    der Bestätigungspflicht und des zweiten Löschversuchs."""

    async def scenario() -> dict:
        new_result = await watchlist_manage.watchlist_new({"name": TEST_NAME})
        assert new_result["ok"] is True, new_result

        delete_no_confirm = await watchlist_delete.watchlist_delete_entire_list({"name": TEST_NAME})
        assert delete_no_confirm["ok"] is False, delete_no_confirm
        assert delete_no_confirm["status"] == "confirm_required"

        delete_result = await watchlist_delete.watchlist_delete_entire_list({"name": TEST_NAME, "confirm": True})
        assert delete_result["ok"] is True, delete_result

        delete_again = await watchlist_delete.watchlist_delete_entire_list({"name": TEST_NAME, "confirm": True})
        assert delete_again["ok"] is False, delete_again
        assert delete_again["status"] == "watchlist_not_found"

        return {"new": new_result["data"], "delete": delete_result["data"]}

    protokoll = asyncio.run(scenario())
    assert protokoll["new"]["name"] == TEST_NAME
    assert protokoll["delete"]["name"] == TEST_NAME


@pytest.mark.skip(
    reason=(
        "braucht mehr Symbole, als der virtualisierte Baum gleichzeitig rendert (rund 33) -- "
        "der Free-Plan des Entwicklungskontos erlaubt 30 je Liste (gemessen 16.09.2026); "
        "Messung nur auf ausdrueckliche Freigabe am Produktionsprofil"
    )
)
def test_live_grosse_liste_entfernt_nicht_gerendertes_symbol_und_gemischte_mehrfachauswahl(
    active_dev_watchlist,
) -> None:
    """Der React-Fiber-Entfernweg erreicht auch ein Symbol, dessen Zeile
    gerade nicht im virtualisierten DOM steht -- an einer Liste, deutlich
    über der Fenstergröße der Virtualisierung. Belegt außerdem: die
    Reihenfolge der übrigen Symbole bleibt unverändert, eine gemischte
    Mehrfachauswahl (sichtbar + nicht sichtbar) trifft beide Ziele einzeln,
    und ein wirklich nicht enthaltenes Symbol bleibt `ok:false`."""

    async def scenario() -> dict:
        protokoll: dict = {}

        array_result = await watchlist_write.watchlist_add({"symbol": json.dumps(_large_list_symbols())})
        assert array_result["ok"] is True, array_result
        added = array_result["data"]["added"]
        assert len(added) > 32, ("Testliste zu klein für einen Virtualisierungs-Nachweis", len(added))
        protokoll["added_count"] = len(added)

        before_all = (await watchlist_get.watchlist_get_active_list_symbols({}))["data"]["symbols"]
        assert before_all == added, "Reihenfolge weicht von der Einfügereihenfolge ab"

        rendered = await _read_rendered_tree_symbols()
        assert 0 < len(rendered) < len(before_all), (
            "Virtualisierung nicht wie erwartet -- entweder alles oder nichts gerendert",
            len(rendered),
            len(before_all),
        )
        protokoll["rendered_count"] = len(rendered)

        back_third_start = (len(before_all) * 2) // 3
        back_third = before_all[back_third_start:]
        target_candidates = [s for s in back_third if s not in rendered]
        assert target_candidates, ("kein nicht gerendertes Symbol im hinteren Drittel gefunden", back_third, rendered)
        target = target_candidates[0]
        protokoll["target"] = target

        remove_result = await watchlist_remove.watchlist_remove_symbols({"symbol": target})
        assert remove_result["ok"] is True, remove_result
        assert remove_result["data"]["before_count"] == len(before_all)
        assert remove_result["data"]["after_count"] == len(before_all) - 1

        after_single = (await watchlist_get.watchlist_get_active_list_symbols({}))["data"]["symbols"]
        assert target not in after_single
        assert after_single == [s for s in before_all if s != target], "Reihenfolge nach Einzel-Entfernen verändert"
        protokoll["after_single_count"] = len(after_single)

        # Gemischte Mehrfachauswahl: ein sichtbares Symbol (aktuell gerendert)
        # und ein zweites, nicht gerendertes Symbol aus dem hinteren Drittel.
        rendered_now = await _read_rendered_tree_symbols()
        visible_target = next(s for s in rendered_now if s in after_single)
        back_third_now = after_single[back_third_start:]
        invisible_target = next(s for s in back_third_now if s not in rendered_now and s != visible_target)

        multi_result = await watchlist_remove.watchlist_remove_symbols(
            {"symbol": json.dumps([visible_target, invisible_target])}
        )
        assert multi_result["ok"] is True, multi_result
        assert multi_result["data"]["removed"] == [visible_target, invisible_target], multi_result
        assert multi_result["data"]["not_contained"] == []
        assert multi_result["data"]["not_removed"] == []

        after_multi = (await watchlist_get.watchlist_get_active_list_symbols({}))["data"]["symbols"]
        assert visible_target not in after_multi
        assert invisible_target not in after_multi
        assert len(after_multi) == len(after_single) - 2
        assert after_multi == [s for s in after_single if s not in (visible_target, invisible_target)], (
            "Reihenfolge nach Mehrfach-Entfernen verändert"
        )
        protokoll["after_multi_count"] = len(after_multi)

        # Ein wirklich nicht enthaltenes Symbol bleibt ok:false, unterscheidbar
        # vom "nicht gerendert"-Fall, den es nicht mehr gibt.
        fake_result = await watchlist_remove.watchlist_remove_symbols({"symbol": "BINANCE:ZZZFAKEUSDT999"})
        assert fake_result["ok"] is False, fake_result
        assert fake_result["status"] == "symbol_not_found", fake_result

        unchanged_after_fake = (await watchlist_get.watchlist_get_active_list_symbols({}))["data"]["symbols"]
        assert unchanged_after_fake == after_multi, "no-op-Fehlschlag hat die Liste dennoch verändert"

        return protokoll

    protokoll = asyncio.run(scenario())
    assert protokoll["rendered_count"] < protokoll["added_count"]
    assert protokoll["after_multi_count"] == protokoll["after_single_count"] - 2


# -- Zustandsschutz der Testliste, beide Richtungen -----------------------


@_BRAUCHT_EIGENE_LISTE
def test_live_waechter_entfernt_testliste_auch_bei_erzwungenem_fehlschlag_und_lässt_fremde_listen_in_ruhe(
    pytester,
) -> None:
    """Rot->Grün-Nachweis für `watchlist_state_guard.protected_test_
    watchlist` selbst -- isolierte, aber echte Pytest-Session (Vorbild
    `test_chart_state_guard_live.py`): ein generierter Test benutzt die
    ECHTE Fixture, legt `zz_test_watchlist` an und wirft danach absichtlich
    eine Ausnahme. Die äußere Assertion sieht dessen Fehlschlag -- das ist
    der Beweis, dass wirklich mitten im Test abgebrochen wurde, keine
    Attrappe. Danach wird UNABHÄNGIG gemessen, dass (a) die Testliste
    wieder weg ist und (b) alle übrigen Listen exakt dem Vorher-Bild
    entsprechen."""

    async def _inventory():
        return await watchlist_state_guard._snapshot_cycle()

    before_rows = asyncio.run(_inventory())
    assert before_rows is not None, "Watchlist-Inventar vor dem Nachweis nicht lesbar"
    assert not any(
        (r.get("title") or "").strip().lower() == TEST_NAME.lower() for r in before_rows
    ), f"'{TEST_NAME}' stand schon vor diesem Nachweis im Inventar -- Nachweis wäre nicht sauber"
    before_other = watchlist_state_guard.other_lists(before_rows)

    pytester.makepyfile(
        f"""
        import asyncio
        from watchlist_state_guard import protected_test_watchlist
        from tools import watchlist_manage

        def test_erzwungener_fehlschlag_nach_watchlist_anlegen(protected_test_watchlist):
            result = asyncio.run(watchlist_manage.watchlist_new({{"name": {TEST_NAME!r}}}))
            assert result["ok"] is True, result
            raise RuntimeError("erzwungener Fehlschlag nach dem Anlegen der Testliste")
        """
    )

    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")
    result.assert_outcomes(failed=1)

    after_rows = asyncio.run(_inventory())
    assert after_rows is not None, "Watchlist-Inventar nach dem Nachweis nicht lesbar"

    # Richtung (a): die selbst angelegte Testliste ist trotz erzwungenem
    # Fehlschlag wieder weg.
    assert not any(
        (r.get("title") or "").strip().lower() == TEST_NAME.lower() for r in after_rows
    ), ("Testliste nach erzwungenem Fehlschlag NICHT entfernt", after_rows)

    # Richtung (b): alle übrigen Listen sind unangetastet geblieben.
    after_other = watchlist_state_guard.other_lists(after_rows)
    assert after_other == before_other, (
        "Fremde Watchlists wurden durch den Rot-Nachweis verändert",
        before_other,
        after_other,
    )
