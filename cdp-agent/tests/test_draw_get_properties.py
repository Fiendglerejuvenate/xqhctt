"""`tv_draw_get_properties` -- Parsen der Rueckgabe und Kontraktform, ohne
echten Browser. Ob `getShapeById()` in der echten Seite greift und bei einer
unbekannten ID wirklich wirft, beweist erst `test_draw_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import draw_read
from tools.contract import has_contract_fields


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(draw_read, "resolve_chart_client", fake_resolver)


def test_get_properties_liefert_eigenschaften_und_punkte(monkeypatch) -> None:
    js_result = {
        "ok": True,
        "id": "shape_1",
        "properties": {"linecolor": "#2196f3", "linewidth": 2, "visible": True},
        "points": [{"price": 61234.56, "time": 1735689600}],
    }
    client = ScriptedClient([js_result])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_read.draw_get_properties({"drawing_id": "shape_1"}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["id"] == "shape_1"
    assert result["data"]["properties"] == js_result["properties"]
    assert result["data"]["points"] == js_result["points"]


def test_get_properties_preis_mit_nachkommastellen_bleibt_zahl(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "id": "shape_1",
                "properties": {},
                "points": [{"price": 61234.56, "time": 1735689600}],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_read.draw_get_properties({"drawing_id": "shape_1"}))

    price = result["data"]["points"][0]["price"]
    assert isinstance(price, float)
    assert price == 61234.56


def test_get_properties_unbekannte_id_meldet_ok_false_mit_grund(monkeypatch) -> None:
    """Gemessen (26.07.2026): `getShapeById()` wirft bei unbekannter ID
    ("There is no such shape") -- der JS-Baustein faengt das ab und meldet
    `shape_not_found`, kein leerer Erfolg."""
    client = ScriptedClient(
        [{"ok": False, "reason": "shape_not_found", "error": "Error: There is no such shape"}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_read.draw_get_properties({"drawing_id": "GARBAGE_ID"}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "shape_not_found"
    assert result["data"]["drawing_id"] == "GARBAGE_ID"


def test_get_properties_verlangt_drawing_id(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(draw_read, "resolve_chart_client", fail_if_called)

    result = asyncio.run(draw_read.draw_get_properties({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
