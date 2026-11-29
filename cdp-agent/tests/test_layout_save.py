# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`layout_save` -- Kontraktform und Verweigerungslogik ohne echten Browser.
Ob `_saveChartService.saveExistentChart()` in der echten Seite
greift, beweist erst der Live-Nachweis.

Reihenfolge der `evaluate()`-Aufrufe, die die Tests hier ueber `ScriptedClient`
nachbilden: (1) Bindungszustand lesen, (2) `chart_get_state` (nur wenn die
Bindung passt), (3) der eigentliche Speicher-Aufruf, (4) Bindungszustand
ERNEUT lesen (Wirkungsnachweis -- gemessen 24.07.2026: `layout_list` zeigt
einen stillen Save nicht rechtzeitig an, s. `tools/layout_save.py`-Docstring).
Ein frueher Abbruch (invalid_parameter, binding_state_check_failed,
chart_not_bound_to_layout, bound_to_different_layout) darf NICHTS davon
danach mehr aufrufen -- genau das pruefen die `client.expressions`-Laengen
unten."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import layout_save

BINDING_OK = {
    "ok": True,
    "layout_id": 123456789,
    "slug": "aBcDeFgH",
    "name": "Testlayout",
    "has_changes": True,
}
BINDING_AFTER_SAVED = {
    "ok": True,
    "layout_id": 123456789,
    "slug": "aBcDeFgH",
    "name": "Testlayout",
    "has_changes": False,
}
BINDING_AFTER_STILL_UNSAVED = {
    "ok": True,
    "layout_id": 123456789,
    "slug": "aBcDeFgH",
    "name": "Testlayout",
    "has_changes": True,
}
CHART_STATE_OK = {
    "ok": True,
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [{"id": "nAALGd", "name": "Volume", "visible": True}],
    "bar_count": 300,
    "symbol_resolved": True,
}
SAVE_OK = {"ok": True, "uid": "aBcDeFgH"}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(layout_save, "resolve_chart_client", fake_resolver)


def _fail_if_called(monkeypatch) -> None:
    async def fail(*_args, **_kwargs):
        raise AssertionError("resolve_chart_client haette hier nicht aufgerufen werden duerfen")

    monkeypatch.setattr(layout_save, "resolve_chart_client", fail)


# -- Grundvalidierung ---------------------------------------------------------


def test_save_lehnt_leeren_identifier_ohne_browserzugriff_ab(monkeypatch) -> None:
    _fail_if_called(monkeypatch)

    result = asyncio.run(layout_save.layout_save({"identifier": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Bindungszustand nicht lesbar: im Zweifel nichts anfassen -----------------


def test_save_bricht_ab_wenn_bindungszustand_nicht_lesbar(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "facade_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({}))

    assert result["ok"] is False
    assert result["status"] == "binding_state_check_failed"
    assert len(client.expressions) == 1


# -- Chart ohne Cloud-Bindung: layout_save legt nichts an ---------------------


def test_save_bricht_ab_wenn_chart_an_kein_layout_gebunden_ist(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "layout_id": None, "slug": None, "name": None, "has_changes": True}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({}))

    assert result["ok"] is False
    assert result["status"] == "chart_not_bound_to_layout"
    assert len(client.expressions) == 1


# -- Kernmine: Ziel-Identifier passt nicht zur Bindung -> nichts wird angefasst --


def test_save_bricht_ab_wenn_identifier_nicht_zur_bindung_passt(monkeypatch) -> None:
    """Vorbild `bound_to_different_script`: der Aufrufer erwartet
    ein bestimmtes Layout (hier per Slug), der Chart haengt aber an einem
    ANDEREN -- kein Speichervorgang, kein weiterer evaluate()-Aufruf danach."""
    client = ScriptedClient([BINDING_OK])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({"identifier": "qRsTuVwX"}))

    assert result["ok"] is False
    assert result["status"] == "bound_to_different_layout"
    assert result["data"]["bound_slug"] == "aBcDeFgH"
    assert len(client.expressions) == 1


def test_save_erlaubt_identifier_der_zur_bindung_passt_ueber_slug(monkeypatch) -> None:
    client = ScriptedClient([BINDING_OK, CHART_STATE_OK, SAVE_OK, BINDING_AFTER_SAVED])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({"identifier": "aBcDeFgH"}))

    assert result["ok"] is True, result


def test_save_erlaubt_identifier_der_zur_bindung_passt_ueber_name_case_insensitiv(monkeypatch) -> None:
    client = ScriptedClient([BINDING_OK, CHART_STATE_OK, SAVE_OK, BINDING_AFTER_SAVED])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({"identifier": "TESTLAYOUT"}))

    assert result["ok"] is True, result


# -- chart_get_state schlaegt fehl --------------------------------------------


def test_save_meldet_chart_state_unavailable(monkeypatch) -> None:
    client = ScriptedClient([BINDING_OK, {"ok": False, "error": "keine activeChart"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({}))

    assert result["ok"] is False
    assert result["status"] == "chart_state_unavailable"
    assert len(client.expressions) == 2


# -- Speicher-API meldet selbst einen Fehlschlag ------------------------------


def test_save_meldet_layout_save_failed_wenn_speicher_api_fehlschlaegt(monkeypatch) -> None:
    client = ScriptedClient([BINDING_OK, CHART_STATE_OK, {"ok": False, "error": "save_reported_failure"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({}))

    assert result["ok"] is False
    assert result["status"] == "layout_save_failed"


# -- Erfolgspfad: Wirkung ueber den lokalen Bindungszustand bestaetigt --------


def test_save_erfolgreich_wirkungsnachweis_ueber_bindungszustand(monkeypatch) -> None:
    client = ScriptedClient([BINDING_OK, CHART_STATE_OK, SAVE_OK, BINDING_AFTER_SAVED])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({}))

    assert result["ok"] is True, result
    assert result["data"]["layout"] == {"id": 123456789, "name": "Testlayout", "slug": "aBcDeFgH"}
    assert result["data"]["symbol"] == "BINANCE:BTCUSDT"
    assert result["data"]["resolution"] == "1D"
    assert result["data"]["verified"] is True
    assert result["side_effects"] == ["layout_in_cloud_gespeichert"]


# -- Prinzip: Erfolg wird NICHT am Rueckgabewert der Speicher-API allein festgemacht -------------


def test_save_meldet_nicht_verifiziert_wenn_has_changes_nach_dem_speichern_weiterhin_true_ist(monkeypatch) -> None:
    """Selbst wenn `saveExistentChart` `ok:true` meldet, gilt das Speichern
    erst als bestaetigt, wenn der lokale Bindungszustand `has_changes:false`
    zeigt (wie schon `layout_new_and_activate`: durfte sich nicht auf einen
    Nebeneffekt verlassen, der nichts ueber die tatsaechliche Wirkung sagt)."""
    client = ScriptedClient([BINDING_OK, CHART_STATE_OK, SAVE_OK, BINDING_AFTER_STILL_UNSAVED])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({}))

    assert result["ok"] is False
    assert result["status"] == "layout_save_not_verified"
    assert result["data"]["save_result"]["ok"] is True
    assert result["warnings"]


def test_save_meldet_nicht_verifiziert_wenn_gemeldete_uid_nicht_zum_ziel_passt(monkeypatch) -> None:
    """Zweite Haelfte des Wirkungsnachweises: die vom Erfolgs-Callback
    gemeldete `uid` muss zum VOR dem Speichern gelesenen Ziel-Slug passen --
    ein interner Redirect-Randfall waere sonst ein stiller
    Fehlgriff."""
    client = ScriptedClient([BINDING_OK, CHART_STATE_OK, {"ok": True, "uid": "ANDERER_SLUG"}, BINDING_AFTER_SAVED])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(layout_save.layout_save({}))

    assert result["ok"] is False
    assert result["status"] == "layout_save_not_verified"
