# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Zeichnen (schreibender Teil) gegen einen
echten Windows-Browser -- `tv_draw_create_drawing` (alle 87 Werkzeuge der
Werkzeugliste ueber `points`) / `tv_draw_remove_drawings` / `tv_draw_remove_all_drawings`.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`chart.createShape()`/`chart.createMultipointShape()` in der echten
TradingView-Seite fuer verschiedene Punktzahlen (1 bis 7, sowie beliebig viele
bei einem freihaendigen Werkzeug) tatsaechlich eine Zeichnung anlegen, die
`tv_draw_list_drawings` danach mit dem erwarteten Typ und den erwarteten Punkten
findet; dass ein unbekannter `type` -- ob Menue-Name oder frei erfunden --
NICHTS zeichnet (insbesondere keine `flag`); dass eine falsche Punktzahl
keinen Rest hinterlaesst; und dass `tv_draw_remove_drawings`/`tv_draw_remove_all_drawings` wie
gehabt arbeiten.

Der Zustandswaechter der Live-Suite (`protected_chart_state`) kennt
inzwischen auch Zeichnungen (`tests/draw_state_guard.py`) und raeumt eine
liegen gebliebene ohnehin auf -- das eigene try/finally dieses Tests bleibt
trotzdem die primaere Aufraeumroutine.

Der destruktive Teil (`tv_draw_remove_all_drawings` MIT `confirm=True`) laeuft nur, wenn
das Testlayout beim Start dieses Tests bereits leer ist -- sonst gaebe es
keinen verlaesslichen Weg, fremde Zeichnungen mit ihren Original-Eigenschaften
wiederherzustellen (nur Typ/Punkte sind bekannt, nicht Farbe/Stil/Text). Ein
nicht-leerer Ausgangszustand laesst den Test bewusst laut fehlschlagen statt
still zu ueberspringen.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_draw_write_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from tools import draw_read, draw_remove, draw_write
from tools.chart_common import resolve_chart_client
from tools.chart_range import chart_get_visible_range

pytestmark = pytest.mark.live


async def _shapes() -> list:
    result = await draw_read.draw_list_drawings({})
    assert result["ok"] is True, result
    return result["data"]["shapes"]


async def _shape_ids() -> set:
    return {shape["id"] for shape in await _shapes()}


def _points(t1: float, t2: float, count: int, base_price: float) -> list[dict]:
    """Baut `count` Punkte, Zeit gleichmaessig zwischen `t1`/`t2` verteilt,
    Preis je Punkt versetzt -- reicht als geometrisch beliebige, aber
    gueltige Eingabe fuer jede feste Punktzahl der Werkzeugliste."""
    if count == 1:
        return [{"price": base_price, "time": t1}]
    step_t = (t2 - t1) / (count - 1)
    return [
        {"price": base_price + i * 111.11, "time": round(t1 + i * step_t)}
        for i in range(count)
    ]


def test_live_draw_shape_remove_clear(protected_chart_state) -> None:
    async def scenario() -> dict:
        protokoll: dict = {}
        client, _config, failure = await resolve_chart_client({})
        assert failure is None, failure

        vorher_ids = await _shape_ids()
        protokoll["vorher_count"] = len(vorher_ids)

        range_result = await chart_get_visible_range({})
        assert range_result["ok"] is True, range_result
        visible = range_result["data"]["visible_range"]
        span = visible["to"] - visible["from"]
        t1 = round(visible["from"] + span * 0.3)
        t2 = round(visible["from"] + span * 0.6)

        created_ids: list = []
        try:
            # -- alle vier Bestandstypen anlegen, je Typ ueber tv_draw_list_drawings wiederfinden --
            line_result = await draw_write.draw_create_drawing(
                {"type": "horizontal_line", "points": [{"price": 61234.56, "time": t1}]}
            )
            assert line_result["ok"] is True, line_result
            line_id = line_result["data"]["shape"]["id"]
            created_ids.append(line_id)

            trend_result = await draw_write.draw_create_drawing(
                {
                    "type": "trend_line",
                    "points": [{"price": 60000.12, "time": t1}, {"price": 62000.34, "time": t2}],
                }
            )
            assert trend_result["ok"] is True, trend_result
            trend_id = trend_result["data"]["shape"]["id"]
            created_ids.append(trend_id)

            rect_result = await draw_write.draw_create_drawing(
                {
                    "type": "rectangle",
                    "points": [{"price": 58000.0, "time": t1}, {"price": 64000.0, "time": t2}],
                }
            )
            assert rect_result["ok"] is True, rect_result
            rect_id = rect_result["data"]["shape"]["id"]
            created_ids.append(rect_id)

            text_result = await draw_write.draw_create_drawing(
                {
                    "type": "text",
                    "points": [{"price": 63000.0, "time": t1}],
                    "text": "Automatischer Testtext",
                }
            )
            assert text_result["ok"] is True, text_result
            text_id = text_result["data"]["shape"]["id"]
            created_ids.append(text_id)

            assert all(created_ids), created_ids
            assert len(set(created_ids)) == 4, created_ids

            by_id = {shape["id"]: shape for shape in await _shapes()}
            for shape_id, expected_type, expected_point_count in (
                (line_id, "horizontal_line", 1),
                (trend_id, "trend_line", 2),
                (rect_id, "rectangle", 2),
                (text_id, "text", 1),
            ):
                assert shape_id in by_id, (shape_id, by_id)
                gefunden = by_id[shape_id]
                assert gefunden["type"] == expected_type, gefunden
                assert len(gefunden["points"]) == expected_point_count, gefunden
            protokoll["alle_vier_gelistet"] = True

            # -- Preis mit Nachkommastellen kommt bitgleich zurueck ------------
            line_price = by_id[line_id]["points"][0]["price"]
            assert isinstance(line_price, (int, float)) and not isinstance(line_price, bool)
            assert line_price == 61234.56, line_price
            protokoll["price_value"] = line_price

            # -- tv_draw_remove_drawings mit erfundener ID: ok:false, Rest unveraendert
            vor_fehlschlag_ids = await _shape_ids()
            unbekannt_result = await draw_remove.draw_remove_drawings(
                {"drawing_id": "GARBAGE_ENTITY_ID_XYZ_DRAW_WRITE"}
            )
            assert unbekannt_result["ok"] is False, unbekannt_result
            assert unbekannt_result["status"] == "shape_not_found", unbekannt_result
            nach_fehlschlag_ids = await _shape_ids()
            protokoll["remove_unbekannt_unveraendert"] = vor_fehlschlag_ids == nach_fehlschlag_ids

            # -- tv_draw_remove_all_drawings ohne confirm: Verweigerungszweig -----------------
            vor_verweigerung_ids = await _shape_ids()
            verweigert_result = await draw_remove.draw_remove_all_drawings({})
            assert verweigert_result["ok"] is False, verweigert_result
            assert verweigert_result["status"] == "confirm_required", verweigert_result
            nach_verweigerung_ids = await _shape_ids()
            protokoll["clear_verweigert_unveraendert"] = vor_verweigerung_ids == nach_verweigerung_ids
            protokoll["clear_verweigerung_grund_benannt"] = bool(
                verweigert_result["data"].get("detail")
            )

            # -- tv_draw_remove_drawings entfernt echte eigene Zeichnungen einzeln ---
            for shape_id in (trend_id, rect_id, text_id):
                remove_result = await draw_remove.draw_remove_drawings({"drawing_id": shape_id})
                assert remove_result["ok"] is True, remove_result
                created_ids.remove(shape_id)
            protokoll["einzelentfernen_ok"] = True

            # -- tv_draw_remove_all_drawings MIT confirm: entfernt tatsaechlich alles ---------
            # Nur sicher, wenn das Testlayout zu Testbeginn leer war (s. Modulkopf) --
            # sonst wuerden hier fremde Zeichnungen unwiderruflich verschwinden.
            assert not vorher_ids, (
                "Das Testlayout trug beim Start bereits Zeichnungen -- der destruktive "
                "confirm=True-Teil dieses Tests kann sie nicht wiederherstellen "
                "und wird deshalb nicht ausgefuehrt. Manuell aufraeumen.",
                vorher_ids,
            )
            clear_result = await draw_remove.draw_remove_all_drawings({"confirm": True})
            assert clear_result["ok"] is True, clear_result
            created_ids = []  # tv_draw_remove_all_drawings hat auch die letzte (line_id) entfernt
            protokoll["clear_bestaetigt_entfernt_alles"] = clear_result["data"]["after_count"] == 0
            protokoll["clear_removed_count"] = clear_result["data"]["removed_count"]
        finally:
            # Best-effort: was noch uebrig ist (z. B. bei einem Abbruch vor
            # tv_draw_remove_all_drawings), einzeln per removeEntity abraeumen.
            for shape_id in created_ids:
                try:
                    await draw_remove.draw_remove_drawings({"drawing_id": shape_id})
                except Exception:  # noqa: BLE001 -- best-effort Aufraeumen
                    pass

        nachher_ids = await _shape_ids()
        protokoll["nachher_count"] = len(nachher_ids)
        protokoll["chart_unveraendert"] = nachher_ids == vorher_ids
        return protokoll

    try:
        protokoll = asyncio.run(scenario())
    finally:
        asyncio.run(connection.close_all())

    assert protokoll["alle_vier_gelistet"] is True, protokoll
    assert protokoll["price_value"] == 61234.56, protokoll
    assert protokoll["remove_unbekannt_unveraendert"] is True, protokoll
    assert protokoll["clear_verweigert_unveraendert"] is True, (
        "tv_draw_remove_all_drawings ohne confirm hat die Zeichnungsliste veraendert",
        protokoll,
    )
    assert protokoll["clear_verweigerung_grund_benannt"] is True, protokoll
    assert protokoll["einzelentfernen_ok"] is True, protokoll
    assert protokoll["clear_bestaetigt_entfernt_alles"] is True, protokoll
    assert protokoll["clear_removed_count"] == 1, protokoll
    assert protokoll["chart_unveraendert"] is True, (
        "Der Chart traegt nach dem Test nicht mehr dieselben Zeichnungen wie vorher",
        protokoll,
    )


def test_live_draw_shape_deckt_punktzahlen_eins_bis_sieben_ab(protected_chart_state) -> None:
    """Ein Werkzeug je Punktzahl 1 bis 7 -- nach jedem Aufruf steht die
    Zeichnung mit dem erwarteten Typ UND der erwarteten Punktzahl in
    `tv_draw_list_drawings`."""

    async def scenario() -> dict:
        protokoll: dict = {}
        vorher_ids = await _shape_ids()
        protokoll["vorher_count"] = len(vorher_ids)

        range_result = await chart_get_visible_range({})
        assert range_result["ok"] is True, range_result
        visible = range_result["data"]["visible_range"]
        span = visible["to"] - visible["from"]
        t1 = round(visible["from"] + span * 0.2)
        t2 = round(visible["from"] + span * 0.8)

        cases = (
            ("horizontal_line", 1),
            ("trend_line", 2),
            ("pitchfork", 3),
            ("abcd_pattern", 4),
            ("xabcd_pattern", 5),
            ("elliott_impulse_wave", 6),
            ("head_and_shoulders", 7),
        )

        created_ids: list = []
        try:
            for shape_type, count in cases:
                points = _points(t1, t2, count, base_price=60000.0)
                result = await draw_write.draw_create_drawing({"type": shape_type, "points": points})
                assert result["ok"] is True, (shape_type, count, result)
                shape = result["data"]["shape"]
                assert shape["type"] == shape_type, shape
                assert len(shape["points"]) == count, shape
                created_ids.append(shape["id"])
            protokoll["alle_punktzahlen_ok"] = True
        finally:
            for shape_id in created_ids:
                try:
                    await draw_remove.draw_remove_drawings({"drawing_id": shape_id})
                except Exception:  # noqa: BLE001 -- best-effort Aufraeumen
                    pass

        nachher_ids = await _shape_ids()
        protokoll["chart_unveraendert"] = nachher_ids == vorher_ids
        return protokoll

    try:
        protokoll = asyncio.run(scenario())
    finally:
        asyncio.run(connection.close_all())

    assert protokoll["alle_punktzahlen_ok"] is True, protokoll
    assert protokoll["chart_unveraendert"] is True, protokoll


def test_live_draw_shape_freihaendiges_werkzeug_nimmt_beliebige_punktzahl(protected_chart_state) -> None:
    """polyline mit mindestens 12 Punkten -- alle uebergebenen Punkte stehen
    hinterher in der Zeichnung."""

    async def scenario() -> dict:
        protokoll: dict = {}
        vorher_ids = await _shape_ids()
        protokoll["vorher_count"] = len(vorher_ids)

        range_result = await chart_get_visible_range({})
        assert range_result["ok"] is True, range_result
        visible = range_result["data"]["visible_range"]
        span = visible["to"] - visible["from"]
        t1 = round(visible["from"] + span * 0.1)
        t2 = round(visible["from"] + span * 0.9)

        points = _points(t1, t2, 12, base_price=59000.0)
        shape_id = None
        try:
            result = await draw_write.draw_create_drawing({"type": "polyline", "points": points})
            assert result["ok"] is True, result
            shape = result["data"]["shape"]
            shape_id = shape["id"]
            assert shape["type"] == "polyline", shape
            assert len(shape["points"]) == 12, shape
            protokoll["alle_12_punkte_vorhanden"] = len(shape["points"]) == len(points)
        finally:
            if shape_id is not None:
                try:
                    await draw_remove.draw_remove_drawings({"drawing_id": shape_id})
                except Exception:  # noqa: BLE001 -- best-effort Aufraeumen
                    pass

        nachher_ids = await _shape_ids()
        protokoll["chart_unveraendert"] = nachher_ids == vorher_ids
        return protokoll

    try:
        protokoll = asyncio.run(scenario())
    finally:
        asyncio.run(connection.close_all())

    assert protokoll["alle_12_punkte_vorhanden"] is True, protokoll
    assert protokoll["chart_unveraendert"] is True, protokoll


def test_live_draw_shape_unbekannter_typ_zeichnet_nichts(protected_chart_state) -> None:
    """Weder ein Menue-Name (`LineToolTrendLine`) noch ein frei erfundener
    Name erzeugen eine Zeichnung -- insbesondere entsteht KEINE `flag`
    (der gemessene stille Fallback bei einem unbekannten `type`)."""

    async def scenario() -> dict:
        protokoll: dict = {}
        vorher_ids = await _shape_ids()
        protokoll["vorher_count"] = len(vorher_ids)
        vorher_shapes = await _shapes()

        menu_result = await draw_write.draw_create_drawing(
            {"type": "LineToolTrendLine", "points": [{"price": 1.0, "time": 1.0}, {"price": 2.0, "time": 2.0}]}
        )
        assert menu_result["ok"] is False, menu_result
        protokoll["menuename_status"] = menu_result["status"]

        erfunden_result = await draw_write.draw_create_drawing(
            {"type": "QUATSCH_XYZ_GIBT_ES_NICHT", "points": [{"price": 1.0, "time": 1.0}]}
        )
        assert erfunden_result["ok"] is False, erfunden_result
        protokoll["erfunden_status"] = erfunden_result["status"]

        nachher_ids = await _shape_ids()
        nachher_shapes = await _shapes()
        protokoll["liste_unveraendert"] = nachher_ids == vorher_ids
        vorher_flag_count = sum(1 for shape in vorher_shapes if shape["type"] == "flag")
        nachher_flag_count = sum(1 for shape in nachher_shapes if shape["type"] == "flag")
        protokoll["keine_flag_entstanden"] = nachher_flag_count == vorher_flag_count
        return protokoll

    try:
        protokoll = asyncio.run(scenario())
    finally:
        asyncio.run(connection.close_all())

    assert protokoll["menuename_status"] == "invalid_parameter", protokoll
    assert protokoll["erfunden_status"] == "invalid_parameter", protokoll
    assert protokoll["liste_unveraendert"] is True, protokoll
    assert protokoll["keine_flag_entstanden"] is True, protokoll


def test_live_draw_shape_falsche_punktzahl_hinterlaesst_keinen_rest(protected_chart_state) -> None:
    """head_and_shoulders mit 12 statt 7 Punkten: ok:false, Zeichnungsliste
    vorher/nachher identisch -- der Fall, in dem ohne Punktzahlpruefung eine
    verstuemmelte Zeichnung liegen bleibt (gemessen 27.07.2026)."""

    async def scenario() -> dict:
        protokoll: dict = {}
        vorher_ids = await _shape_ids()
        protokoll["vorher_count"] = len(vorher_ids)

        range_result = await chart_get_visible_range({})
        assert range_result["ok"] is True, range_result
        visible = range_result["data"]["visible_range"]
        span = visible["to"] - visible["from"]
        t1 = round(visible["from"] + span * 0.2)
        t2 = round(visible["from"] + span * 0.8)
        points = _points(t1, t2, 12, base_price=60000.0)

        result = await draw_write.draw_create_drawing({"type": "head_and_shoulders", "points": points})
        protokoll["result_ok"] = result["ok"]
        protokoll["result_status"] = result.get("status")

        nachher_ids = await _shape_ids()
        protokoll["liste_unveraendert"] = nachher_ids == vorher_ids
        return protokoll

    try:
        protokoll = asyncio.run(scenario())
    finally:
        asyncio.run(connection.close_all())

    assert protokoll["result_ok"] is False, protokoll
    assert protokoll["result_status"] == "invalid_parameter", protokoll
    assert protokoll["liste_unveraendert"] is True, protokoll
