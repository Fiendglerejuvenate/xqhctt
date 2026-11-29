# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_draw_remove_drawings` / `tv_draw_remove_all_drawings` -- Parameterpruefung, Kontraktform
und Regel 1 (Erfolg wird zurueckgelesen, nicht behauptet), ohne echten
Browser. Ob `removeEntity()`/`removeAllShapes()` in der echten Seite greifen,
beweist erst `tests/test_draw_live_smoke.py`.

Deckt beide Aufrufformen von `drawing_id` ab: eine einzelne ID (heutige
Rueckgabeform unveraendert) und ein JSON-Array mehrerer (gestaffelte
Rueckgabe, Vorbild `test_watchlist_remove.py`).
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import draw_remove
from tools.contract import has_contract_fields

TWO_SHAPES = {
    "ok": True,
    "shapes": [
        {"id": "shape_1", "type": "horizontal_line", "points": [{"price": 100.0, "time": 1000}]},
        {"id": "shape_2", "type": "text", "points": [{"price": 200.0, "time": 2000}]},
    ],
}
EMPTY_LIST = {"ok": True, "shapes": []}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(draw_remove, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(draw_remove, "resolve_chart_client", fail_if_called)


# -- tv_draw_remove_drawings, eine ID (heutige Rueckgabeform) ------------------


def test_remove_drawings_verlangt_drawing_id(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_remove.draw_remove_drawings({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_remove_drawings_meldet_shape_not_found_ohne_removeentity_aufruf(monkeypatch) -> None:
    client = ScriptedClient([TWO_SHAPES])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_drawings({"drawing_id": "NICHT_VORHANDEN"}))

    assert result["ok"] is False
    assert result["status"] == "shape_not_found"
    assert len(client.expressions) == 1  # nur die Liste, kein removeEntity() ins Leere


def test_remove_drawings_entfernt_zeichnung_und_belaesst_die_uebrigen(monkeypatch) -> None:
    after_list = {"ok": True, "shapes": [TWO_SHAPES["shapes"][1]]}
    client = ScriptedClient(
        [
            TWO_SHAPES,
            {"ok": True},
            after_list,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_drawings({"drawing_id": "shape_1"}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["drawing_id"] == "shape_1"
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 1
    assert result["side_effects"] == ["zeichnung_entfernt"]


def test_remove_drawings_meldet_ok_false_wenn_liste_nach_angeblichem_erfolg_unveraendert_ist(
    monkeypatch,
) -> None:
    """Kern von Regel 1 UND der gemessene stille No-op von removeEntity():
    die JS-Seite meldet ok:true, keine Ausnahme -- aber die Zeichnung ist
    danach immer noch da. Das Tool meldet trotzdem ok:false."""
    client = ScriptedClient(
        [
            TWO_SHAPES,
            {"ok": True},
            TWO_SHAPES,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_drawings({"drawing_id": "shape_1"}))

    assert result["ok"] is False
    assert result["status"] == "remove_failed"


def test_remove_drawings_meldet_ok_false_wenn_eine_andere_zeichnung_mitverschwindet(monkeypatch) -> None:
    after_list = EMPTY_LIST  # beide weg statt nur "shape_1"
    client = ScriptedClient([TWO_SHAPES, {"ok": True}, after_list])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_drawings({"drawing_id": "shape_1"}))

    assert result["ok"] is False
    assert result["status"] == "remove_failed"


# -- tv_draw_remove_drawings, mehrere IDs (gestaffelte Rueckgabe) --------------


def test_remove_drawings_entfernt_mehrere_ueber_json_array(monkeypatch) -> None:
    """Ein JSON-Array beider vorhandenen IDs -- beide werden entfernt,
    data.removed traegt beide, data.not_found ist leer."""
    client = ScriptedClient(
        [
            TWO_SHAPES,  # before
            {"ok": True},  # removeEntity shape_1
            {"ok": True},  # removeEntity shape_2
            EMPTY_LIST,  # after
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_drawings({"drawing_id": '["shape_1", "shape_2"]'}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert sorted(result["data"]["removed"]) == ["shape_1", "shape_2"]
    assert result["data"]["not_found"] == []
    assert result["data"]["not_removed"] == []
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 0
    assert result["side_effects"] == ["zeichnungen_entfernt"]


def test_remove_drawings_array_mit_gueltiger_und_erfundener_id_entfernt_nur_die_gueltige(
    monkeypatch,
) -> None:
    """Randbedingung: eine unbekannte ID im Array entfernt nichts anderes --
    die gueltige ID verschwindet, die erfundene landet in data.not_found,
    "shape_2" bleibt unberuehrt stehen."""
    after_list = {"ok": True, "shapes": [TWO_SHAPES["shapes"][1]]}  # nur noch shape_2
    client = ScriptedClient(
        [
            TWO_SHAPES,  # before
            {"ok": True},  # removeEntity shape_1 -- die erfundene ID loest keinen Aufruf aus
            after_list,  # after
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_remove.draw_remove_drawings({"drawing_id": '["shape_1", "ERFUNDENE_ID_XYZ"]'})
    )

    assert result["ok"] is True, result
    assert result["data"]["removed"] == ["shape_1"]
    assert result["data"]["not_found"] == ["ERFUNDENE_ID_XYZ"]
    assert result["data"]["not_removed"] == []
    assert result["data"]["after_count"] == 1
    # genau ein removeEntity()-Aufruf -- die erfundene ID ist nie an die JS-Seite gegangen
    assert sum(1 for expr in client.expressions if "shape_1" in expr) == 1
    assert not any("ERFUNDENE_ID_XYZ" in expr for expr in client.expressions)


# -- tv_draw_remove_all_drawings -------------------------------------------------------------


def test_clear_verweigert_ohne_confirm_und_ruehrt_den_browser_nicht_an(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_remove.draw_remove_all_drawings({}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "confirm_required"
    assert "confirm" in result["data"]["detail"]


def test_clear_verweigert_wenn_confirm_false_ist(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_remove.draw_remove_all_drawings({"confirm": False}))

    assert result["ok"] is False
    assert result["status"] == "confirm_required"


def test_clear_entfernt_alle_zeichnungen_mit_confirm(monkeypatch) -> None:
    client = ScriptedClient([TWO_SHAPES, {"ok": True}, EMPTY_LIST])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_all_drawings({"confirm": True}))

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["removed_count"] == 2
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 0
    assert result["side_effects"] == ["alle_zeichnungen_entfernt"]


def test_clear_auf_bereits_leerem_chart_ist_ok_true_ohne_nebenwirkung(monkeypatch) -> None:
    client = ScriptedClient([EMPTY_LIST, {"ok": True}, EMPTY_LIST])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_all_drawings({"confirm": True}))

    assert result["ok"] is True, result
    assert result["data"]["removed_count"] == 0
    assert result["side_effects"] == []


def test_clear_meldet_ok_false_wenn_nach_angeblichem_erfolg_noch_zeichnungen_da_sind(
    monkeypatch,
) -> None:
    """Kern von Regel 1: removeAllShapes() wirft nicht (ok:true), aber die
    Liste ist danach nicht leer -- kein Erfolg."""
    client = ScriptedClient([TWO_SHAPES, {"ok": True}, TWO_SHAPES])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_remove.draw_remove_all_drawings({"confirm": True}))

    assert result["ok"] is False
    assert result["status"] == "clear_failed"
