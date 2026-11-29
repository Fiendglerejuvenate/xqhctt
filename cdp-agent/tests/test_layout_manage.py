# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`layout_list`, `layout_switch`, `layout_new_and_activate` -- Kontraktform, Parameterpruefung
und Zielwechsel-Buchhaltung ohne echten Browser. Ob die injizierten
JS-Bausteine in der echten Seite greifen, beweist erst `test_layout_live_smoke.py`
.

`layout_new_and_activate` sitzt seit dem Schnitt in
`tools/layout_new.py` -- die Tests dieser Gruppe patchen deshalb dort.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from conftest import RecordingSleep, ScriptedClient

from tools import layout_manage, layout_new, tab_state

FAKE_CONFIG = SimpleNamespace(debug_port=9222)

READY_PROBE = {"ready_api": True, "loading": False, "symbol": "BATS:AAPL", "bar_count": 300}
CHART_STATE_OK = {
    "ok": True,
    "symbol": "BATS:AAPL",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [],
    "bar_count": 300,
    "symbol_resolved": True,
}

BEFORE_TARGETS = [
    {
        "id": "AAAA1111",
        "type": "page",
        "url": "https://de.tradingview.com/chart/oldslug/",
        "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/AAAA1111",
    }
]
AFTER_TARGETS = BEFORE_TARGETS + [
    {
        "id": "NEWNEWNEW",
        "type": "page",
        "url": "https://de.tradingview.com/chart/newslug/",
        "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/NEWNEWNEW",
    }
]


@pytest.fixture(autouse=True)
def _reset_tab_state():
    tab_state.clear_active_target_id()
    yield
    tab_state.clear_active_target_id()


def _patch_resolver(monkeypatch, client, module=layout_manage) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config or FAKE_CONFIG, None

    monkeypatch.setattr(module, "resolve_chart_client", fake_resolver)


def _fail_if_called(monkeypatch, name: str, module=layout_manage) -> None:
    async def fail(*_args, **_kwargs):
        raise AssertionError(f"{name} haette hier nicht aufgerufen werden duerfen")

    monkeypatch.setattr(module, name, fail)


# -- layout_list ----------------------------------------------------------------


def test_layout_list_liefert_layouts_und_count(monkeypatch) -> None:
    layouts = [
        {"id": 1, "name": "BTC Beispiel", "url": "abc", "resolution": "1D", "favorite": True, "modified": "2026-01-01"},
        {"id": 2, "name": "ETH", "url": "def", "resolution": "1D", "favorite": False, "modified": "2026-01-02"},
    ]
    client = ScriptedClient([{"ok": True, "layouts": layouts}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_manage.layout_list({}))

    assert result["ok"] is True
    assert result["data"]["count"] == 2
    assert result["data"]["layouts"] == layouts


def test_layout_list_meldet_fehlschlag_ohne_ausnahme(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "error": "keine API"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_manage.layout_list({}))

    assert result["ok"] is False
    assert result["status"] == "layout_list_failed"


# -- layout_switch ----------------------------------------------------------------


def test_layout_switch_erfolgreich_liest_zustand_zurueck(monkeypatch) -> None:
    layout_info = {"id": 1, "name": "BTC Beispiel", "url": "abc", "resolution": "1D"}
    client = ScriptedClient(
        [
            {"ok": True, "layout": layout_info},
            READY_PROBE,
            READY_PROBE,
            CHART_STATE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(layout_manage.layout_switch({"identifier": "BTC Beispiel"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["layout"] == layout_info
    assert result["data"]["symbol"] == "BATS:AAPL"
    assert result["side_effects"] == ["layout_gewechselt"]


def test_layout_switch_nicht_gefunden_meldet_layout_not_found(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "error": "not_found", "available_count": 32}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_manage.layout_switch({"identifier": "ZZZ_NICHT_VORHANDEN"}))

    assert result["ok"] is False
    assert result["status"] == "layout_not_found"
    assert result["data"]["requested"] == "ZZZ_NICHT_VORHANDEN"


def test_layout_switch_erholt_sich_von_einer_transienten_cdp_stoerung(monkeypatch) -> None:
    """Gemessen (22.07.2026, langer Live-Testlauf): `Runtime.evaluate(awaitPromise)`
    kann mit "Promise was collected" scheitern, ohne dass die Seite wirklich
    kaputt ist -- ein Retry rettet den Aufruf."""
    layout_info = {"id": 1, "name": "BTC Beispiel", "url": "abc", "resolution": "1D"}

    class FlakyOnceClient:
        def __init__(self) -> None:
            self.attempts = 0
            self._remaining = [
                {"ok": True, "layout": layout_info},
                READY_PROBE,
                READY_PROBE,
                CHART_STATE_OK,
            ]

        async def evaluate(self, _expression, **_kwargs):
            self.attempts += 1
            if self.attempts == 1:
                from cdp.errors import CdpProtocolError

                raise CdpProtocolError("Runtime.evaluate: Promise was collected (Code -32000)")
            return self._remaining.pop(0)

        async def call(self, *_args, **_kwargs):
            return {}

    client = FlakyOnceClient()
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(layout_manage.layout_switch({"identifier": "BTC Beispiel"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["layout"] == layout_info
    # Der Retry pausiert 1.0s -- die weiteren, kuerzeren Pausen stammen vom
    # normalen `wait_for_chart_ready`-Poller danach.
    assert 1.0 in sleep.calls


def test_layout_switch_meldet_layout_switch_disrupted_nach_dauerhafter_stoerung(monkeypatch) -> None:
    class AlwaysFlakyClient:
        async def evaluate(self, _expression, **_kwargs):
            from cdp.errors import CdpTimeoutError

            raise CdpTimeoutError("Keine Antwort auf Runtime.evaluate")

        async def call(self, *_args, **_kwargs):
            return {}

    client = AlwaysFlakyClient()
    _patch_resolver(monkeypatch, client)
    sleep = RecordingSleep()

    result = asyncio.run(layout_manage.layout_switch({"identifier": "BTC Beispiel"}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "layout_switch_disrupted"


def test_layout_switch_lehnt_leeren_identifier_ohne_browserzugriff_ab(monkeypatch) -> None:
    _fail_if_called(monkeypatch, "resolve_chart_client")

    result = asyncio.run(layout_manage.layout_switch({"identifier": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- layout_new_and_activate -------------------------------------------------------------------


def test_layout_new_lehnt_leeren_namen_ohne_browserzugriff_ab(monkeypatch) -> None:
    _fail_if_called(monkeypatch, "resolve_chart_client", module=layout_new)

    result = asyncio.run(layout_new.layout_new_and_activate({"name": ""}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_layout_new_dialog_open_failed(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "error": "_saveChartService.createEmptyChart nicht verfuegbar"}])
    _patch_resolver(monkeypatch, client, module=layout_new)

    result = asyncio.run(layout_new.layout_new_and_activate({"name": "Mein Layout"}))

    assert result["ok"] is False
    assert result["status"] == "dialog_open_failed"
    assert len(client.expressions) == 1


def test_layout_new_type_failed_bricht_nach_retries_ueber_cancel_ab(monkeypatch) -> None:
    """`layout_new_and_activate` wiederholt das Tippen wie der Indikator-Dialog --
    erst nach `TYPE_NAME_RETRY_ATTEMPTS` erfolglosen Versuchen bricht es ab."""
    responses = [{"ok": True}]  # open_dialog
    responses += [{"ok": False, "reason": "dialog_not_open"}] * layout_new.TYPE_NAME_RETRY_ATTEMPTS
    responses += [{"ok": True, "closed": "clicked"}]  # cancel
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client, module=layout_new)
    sleep = RecordingSleep()

    result = asyncio.run(layout_new.layout_new_and_activate({"name": "Mein Layout"}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "dialog_type_failed"
    assert len(client.expressions) == 1 + layout_new.TYPE_NAME_RETRY_ATTEMPTS + 1
    assert len(sleep.calls) == layout_new.TYPE_NAME_RETRY_ATTEMPTS - 1


LAYOUTS_BEFORE = {
    "ok": True,
    "layouts": [
        {"id": 1, "name": "BTC Beispiel", "url": "abc", "resolution": "1D", "favorite": True, "modified": "2026-01-01"},
    ],
}


def _layouts_after(new_id, new_name, new_slug) -> dict:
    return {
        "ok": True,
        "layouts": LAYOUTS_BEFORE["layouts"]
        + [
            {
                "id": new_id,
                "name": new_name,
                "url": new_slug,
                "symbol": "BATS:AAPL",
                "resolution": "1D",
                "favorite": False,
                "modified": "2026-07-24",
            }
        ],
    }


def test_layout_new_erfolgreich_wechselt_aktives_ziel_auf_neuen_tab(monkeypatch) -> None:
    """Erfolgspfad (tatsaechliches Anlegen) NUR im Mock -- kein verlaesslicher
    Loeschweg fuer angelegte Cloud-Layouts gefunden. Live
    bricht der gleichnamige Test unmittelbar vor dem Bestaetigen ab.
    Der Wirkungsnachweis laeuft ueber `layout_list` (hier: ueber den neuen
    Tab-Client), nicht mehr allein ueber das Auftauchen des neuen Tabs."""
    dialog_client = ScriptedClient(
        [
            {"ok": True},  # open_dialog
            {"ok": True},  # type_name
            LAYOUTS_BEFORE,  # layout_list VOR dem Absenden
            {"ok": True},  # submit
        ]
    )
    new_tab_client = ScriptedClient(
        [
            _layouts_after(99, "Mein Layout", "newslug"),  # layout_list NACH dem Absenden
            READY_PROBE,
            READY_PROBE,
            CHART_STATE_OK,
        ]
    )

    _patch_resolver(monkeypatch, dialog_client, module=layout_new)

    fetch_calls = {"count": 0}

    async def fake_fetch_targets(_port, **_kwargs):
        fetch_calls["count"] += 1
        return BEFORE_TARGETS if fetch_calls["count"] == 1 else AFTER_TARGETS

    monkeypatch.setattr(layout_new.discovery, "fetch_targets", fake_fetch_targets)

    async def fake_get_client(_ws_url, **_kwargs):
        return new_tab_client

    monkeypatch.setattr(layout_new.connection, "get_client", fake_get_client)

    sleep = RecordingSleep()
    result = asyncio.run(layout_new.layout_new_and_activate({"name": "Mein Layout"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["target_id"] == "NEWNEWNEW"
    assert result["data"]["symbol"] == "BATS:AAPL"
    assert result["data"]["slug"] == "newslug"
    assert result["data"]["layout_id"] == 99
    assert result["data"]["new_tab_opened"] is True
    assert set(result["side_effects"]) == {
        "layout_angelegt_in_cloud",
        "neuer_tab_geoeffnet",
        "aktives_ziel_gewechselt",
    }
    assert tab_state.get_active_target_id() == "NEWNEWNEW"


def test_layout_new_ohne_neuen_tab_aber_layout_in_liste_meldet_erfolg(monkeypatch) -> None:
    """Der hier zentrale Kernfall, live gemessen am zweiten Testlayout/`qRsTuVwX`
    (24.07.2026): TradingView legt das Layout an, OHNE ein neues Tab zu
    oeffnen. `layout_new_and_activate` darf das nicht mehr als Misserfolg melden -- der
    Wirkungsnachweis (Layout ist per Diff NEU in `layout_list`) traegt
    allein.

    Seit 21.08.2026 wird in genau diesem Fall das neue Layout jetzt im
    laufenden Tab GELADEN. Vorher endete der Aufruf hier mit ok:true, waehrend
    der Chart weiter am alten Layout hing (gemessen: Layout TN0N6BNm angelegt,
    chart_get_state zeigte unveraendert das Testlayout) -- der Name sagt
    "and_activate" zu, und ein anschliessender Schreibzugriff traf das alte
    Layout des Nutzers."""
    client = ScriptedClient(
        [
            {"ok": True},  # open_dialog
            {"ok": True},  # type_name
            LAYOUTS_BEFORE,  # layout_list VOR dem Absenden
            {"ok": True},  # submit
            _layouts_after(42, "Mein Layout", "kein_neuer_tab_slug"),  # layout_list NACH dem Absenden
            # Aktivierung im laufenden Tab -- derselbe interne Weg wie layout_switch
            {"ok": True, "layout": {"id": 42, "name": "Mein Layout", "url": "kein_neuer_tab_slug"}},
            READY_PROBE,
            READY_PROBE,
            CHART_STATE_OK,
        ]
    )
    _patch_resolver(monkeypatch, client, module=layout_new)

    async def fake_fetch_targets(_port, **_kwargs):
        return BEFORE_TARGETS  # niemals ein neuer Tab

    monkeypatch.setattr(layout_new.discovery, "fetch_targets", fake_fetch_targets)

    sleep = RecordingSleep()
    result = asyncio.run(layout_new.layout_new_and_activate({"name": "Mein Layout"}, sleep=sleep))

    assert result["ok"] is True, result
    assert result["data"]["new_tab_opened"] is False
    assert result["data"]["slug"] == "kein_neuer_tab_slug"
    assert result["data"]["layout_id"] == 42
    assert result["data"]["target_id"] is None
    assert result["data"]["activated"] is True
    assert result["data"]["symbol"] == "BATS:AAPL"
    assert result["side_effects"] == ["layout_angelegt_in_cloud", "layout_gewechselt"]
    assert result["warnings"] == []
    assert tab_state.get_active_target_id() is None


def test_layout_new_meldet_das_anlegen_auch_wenn_das_laden_scheitert(monkeypatch) -> None:
    """Ein Fehlschlag beim Laden kippt das Anlegen NICHT: das Layout steht dann
    in der Cloud, und es gibt keinen Loeschweg -- ein ok:false waere fuer den
    Aufrufer irrefuehrend. Stattdessen sagt `activated: False` plus Warnung,
    was offen ist."""
    client = ScriptedClient(
        [
            {"ok": True},  # open_dialog
            {"ok": True},  # type_name
            LAYOUTS_BEFORE,
            {"ok": True},  # submit
            _layouts_after(42, "Mein Layout", "kein_neuer_tab_slug"),
            {"ok": False, "error": "not_found"},  # Aktivierung scheitert
        ]
    )
    _patch_resolver(monkeypatch, client, module=layout_new)

    async def fake_fetch_targets(_port, **_kwargs):
        return BEFORE_TARGETS

    monkeypatch.setattr(layout_new.discovery, "fetch_targets", fake_fetch_targets)

    result = asyncio.run(layout_new.layout_new_and_activate({"name": "Mein Layout"}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert result["data"]["activated"] is False
    assert result["data"]["layout_id"] == 42
    assert result["side_effects"] == ["layout_angelegt_in_cloud"]
    assert any("tv_layout_switch" in w for w in result["warnings"]), result["warnings"]


def test_layout_new_layout_nicht_in_liste_meldet_ok_false_gemessen(monkeypatch) -> None:
    """Den echten Misserfolgspfad (Layout tatsaechlich nicht angelegt) kann ein
    Live-Lauf nicht gezielt erzwingen -- hier gemockt: `layout_list` liefert
    nach dem Absenden KEIN neu dazugekommenes Layout mit dem angeforderten
    Namen. `ok:false` mit einem Status, der das gemessene Ergebnis benennt,
    keine "ggf."-Vermutung mehr."""
    responses = [
        {"ok": True},  # open_dialog
        {"ok": True},  # type_name
        LAYOUTS_BEFORE,  # layout_list VOR dem Absenden
        {"ok": True},  # submit
    ]
    responses += [LAYOUTS_BEFORE] * layout_new.LAYOUT_VERIFY_RETRY_ATTEMPTS  # nie neu dazugekommen
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client, module=layout_new)

    async def fake_fetch_targets(_port, **_kwargs):
        return BEFORE_TARGETS  # niemals ein neuer Tab

    monkeypatch.setattr(layout_new.discovery, "fetch_targets", fake_fetch_targets)

    sleep = RecordingSleep()
    result = asyncio.run(layout_new.layout_new_and_activate({"name": "Mein Layout"}, sleep=sleep))

    assert result["ok"] is False
    assert result["status"] == "layout_creation_not_verified"
    assert result["warnings"]
    assert "ggf." not in result["warnings"][0]
    assert result["side_effects"] == []
    assert tab_state.get_active_target_id() is None
