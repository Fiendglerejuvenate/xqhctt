# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_draw_list_drawings` -- Parsen der Rueckgabe und Kontraktform, ohne echten Browser.

Ob `getAllShapes()`/`getShapeById()` in der echten Seite greifen, beweist erst
`test_draw_live_smoke.py`.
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


def test_draw_list_liefert_shapes_mit_typ_und_punkten(monkeypatch) -> None:
    js_result = {
        "ok": True,
        "shapes": [
            {
                "id": "shape_1",
                "type": "horizontal_line",
                "points": [{"price": 61234.56, "time": 1735689600}],
            },
            {
                "id": "shape_2",
                "type": "trend_line",
                "points": [
                    {"price": 60000.0, "time": 1735689600},
                    {"price": 62000.0, "time": 1735776000},
                ],
            },
        ],
    }
    client = ScriptedClient([js_result])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_read.draw_list_drawings({}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["shapes"] == js_result["shapes"]


def test_draw_list_leerer_chart_liefert_leere_liste_ohne_fehler(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "shapes": []}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_read.draw_list_drawings({}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["shapes"] == []


def test_draw_list_preis_mit_nachkommastellen_bleibt_zahl(monkeypatch) -> None:
    """Locale-Nachweis auf Mock-Ebene: das Tool reicht durch, was die JS-Seite
    liefert -- keine eigene Umformatierung, die aus einer Zahl einen
    lokalisierten String machen koennte."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "shapes": [
                    {
                        "id": "shape_1",
                        "type": "horizontal_line",
                        "points": [{"price": 61234.56, "time": 1735689600}],
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_read.draw_list_drawings({}))

    price = result["data"]["shapes"][0]["points"][0]["price"]
    assert isinstance(price, float)
    assert price == 61234.56


def test_draw_list_meldet_js_ausnahme_als_ok_false(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "exception", "error": "Error: boom"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_read.draw_list_drawings({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "exception"
    assert result["data"]["detail"] == "Error: boom"
