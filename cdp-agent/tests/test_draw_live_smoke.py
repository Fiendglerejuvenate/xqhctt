# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Zeichnen (lesender Teil) gegen einen echten
Windows-Browser -- `tv_draw_list_drawings` / `tv_draw_get_properties`.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`chart.getAllShapes()`/`chart.getShapeById(id)` in der echten TradingView-
Seite tatsaechlich greifen, dass eine unbekannte ID wirft statt `null` zu
liefern, und dass ein Preis mit Nachkommastellen als Zahl zurueckkommt, nicht
als lokalisierter String (`"62.609,80"`).

Ein Produkt-Tool zum Anlegen von Zeichnungen gibt es noch nicht (das kommt
mit der naechsten Ausbaustufe) -- der Test legt seine drei Zeichnungen
deshalb per direkter JS-Injektion selbst an
(`chart.createShape()`/`chart.createMultipointShape()`, beide liefern ein
Promise, keine synchrone ID -- `await_promise=True` UND `await` in der
JS-IIFE sind beide noetig, sonst kommt `{}` statt einer ID zurueck) und raeumt
sie ueber `chart.removeEntity()` wieder ab, auch wenn der Test mit einer
Ausnahme abbricht (try/finally).

Jeder Test benutzt `protected_chart_state` als allgemeinen Zustandsschutz
(Symbol/Aufloesung/... stehen danach wieder wie vorher). Der Waechter kennt
inzwischen auch Zeichnungen (`tests/draw_state_guard.py`) und raeumt eine
liegen gebliebene ohnehin auf -- das eigene try/finally dieses Tests bleibt
trotzdem die primaere Aufraeumroutine, nicht dieses Sicherheitsnetz.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_draw_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from cdp.sanitize import safe_string
from tools import draw_read
from tools.chart_common import resolve_chart_client

pytestmark = pytest.mark.live

_CREATE_SHAPES_EXPRESSION = """
(async function () {
  try {
    var api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    var chart = api.activeChart();
    var range = chart.getVisibleRange();
    var span = range.to - range.from;
    var t1 = Math.round(range.from + span * 0.3);
    var t2 = Math.round(range.from + span * 0.6);
    var lineId = await chart.createShape(
      { time: t1, price: 61234.56 },
      { shape: "horizontal_line" }
    );
    var trendId = await chart.createMultipointShape(
      [
        { time: t1, price: 60000.12 },
        { time: t2, price: 62000.34 }
      ],
      { shape: "trend_line" }
    );
    var rectId = await chart.createMultipointShape(
      [
        { time: t1, price: 58000.0 },
        { time: t2, price: 64000.0 }
      ],
      { shape: "rectangle" }
    );
    return { ok: true, ids: { horizontal_line: lineId, trend_line: trendId, rectangle: rectId } };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
"""


async def _all_shape_ids(client) -> set:
    result = await draw_read.draw_list_drawings({})
    assert result["ok"] is True, result
    return {shape["id"] for shape in result["data"]["shapes"]}


def test_live_draw_list_und_get_properties_gegen_selbst_angelegte_zeichnungen(
    protected_chart_state,
) -> None:
    async def scenario() -> dict:
        protokoll: dict = {}
        client, _config, failure = await resolve_chart_client({})
        assert failure is None, failure

        vorher_ids = await _all_shape_ids(client)
        protokoll["vorher_count"] = len(vorher_ids)

        created_ids: list = []
        try:
            create_result = await client.evaluate(_CREATE_SHAPES_EXPRESSION, await_promise=True)
            assert create_result.get("ok") is True, create_result
            ids_by_type = create_result["ids"]
            created_ids = list(ids_by_type.values())
            assert all(created_ids), (
                "createShape()/createMultipointShape() lieferten eine leere ID",
                create_result,
            )

            # -- tv_draw_list_drawings enthaelt alle drei mit Typ und Punkten ------------
            list_result = await draw_read.draw_list_drawings({})
            assert list_result["ok"] is True, list_result
            by_id = {shape["id"]: shape for shape in list_result["data"]["shapes"]}
            for shape_type, shape_id in ids_by_type.items():
                assert shape_id in by_id, (shape_id, by_id)
                gefunden = by_id[shape_id]
                assert gefunden["type"] == shape_type, gefunden
                assert gefunden["points"], gefunden
            protokoll["alle_drei_gelistet"] = True

            # -- tv_draw_get_properties liest eine davon per ID -----------------
            line_id = ids_by_type["horizontal_line"]
            props_result = await draw_read.draw_get_properties({"drawing_id": line_id})
            assert props_result["ok"] is True, props_result
            assert props_result["data"]["id"] == line_id
            assert props_result["data"]["properties"], props_result
            protokoll["properties_keys"] = sorted(props_result["data"]["properties"].keys())

            # -- Preis mit Nachkommastellen kommt als Zahl, kein lokalisierter --
            # -- String zurueck ---------------------------------------------------
            price = props_result["data"]["points"][0]["price"]
            assert isinstance(price, (int, float)) and not isinstance(price, bool), price
            assert not isinstance(price, str), price
            protokoll["price_type"] = type(price).__name__
            protokoll["price_value"] = price

            # -- eine erfundene ID gibt ok:false mit Grund -----------------------
            unbekannt_result = await draw_read.draw_get_properties(
                {"drawing_id": "GARBAGE_ENTITY_ID_XYZ_046"}
            )
            assert unbekannt_result["ok"] is False, unbekannt_result
            assert unbekannt_result["status"], unbekannt_result
            protokoll["unbekannte_id_status"] = unbekannt_result["status"]
        finally:
            for shape_id in created_ids:
                try:
                    await client.evaluate(
                        f"window.TradingViewApi.activeChart().removeEntity({safe_string(shape_id)});"
                    )
                except Exception:  # noqa: BLE001 -- best-effort Aufraeumen
                    pass

        nachher_ids = await _all_shape_ids(client)
        protokoll["nachher_count"] = len(nachher_ids)
        protokoll["chart_unveraendert"] = nachher_ids == vorher_ids
        return protokoll

    try:
        protokoll = asyncio.run(scenario())
    finally:
        asyncio.run(connection.close_all())

    assert protokoll["alle_drei_gelistet"] is True, protokoll
    assert protokoll["price_type"] in ("int", "float"), protokoll
    assert protokoll["price_value"] == 61234.56, protokoll
    assert protokoll["unbekannte_id_status"], protokoll
    assert protokoll["chart_unveraendert"] is True, (
        "Der Chart traegt nach dem Test nicht mehr dieselben Zeichnungen wie vorher",
        protokoll,
    )
    assert protokoll["nachher_count"] == protokoll["vorher_count"], protokoll


def test_live_draw_list_auf_chart_ohne_zeichnungen_dieses_tests_ist_ok_true(
    protected_chart_state,
) -> None:
    """Kein eigener Aufbau noetig -- dieser Test prueft nur, dass der reguläre
    Listenaufruf selbst bei (aus seiner Sicht) leerer/fremder Kulisse
    `ok: true` mit einer Liste liefert, keine Ausnahme wirft."""

    async def scenario() -> dict:
        try:
            return await draw_read.draw_list_drawings({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert isinstance(result["data"]["shapes"], list)
