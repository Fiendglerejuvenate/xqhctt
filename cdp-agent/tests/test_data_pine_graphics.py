# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`data_get_pine_lines/labels/boxes/tables` ohne echten Browser.

Ob `_graphics._primitivesCollection` in der echten Seite genau diese Rohform
liefert, beweist erst `test_pine_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import data_pine_graphics as dpg


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(dpg, "resolve_chart_client", fake_resolver)


# -- _lines_summary: nur horizontale Linien zaehlen, dedupliziert, sortiert --


def test_lines_summary_dedupliziert_horizontale_linien_und_sortiert_absteigend() -> None:
    raw = [
        {"id": 1, "x1": 0, "y1": 100.0, "x2": 5, "y2": 100.0},  # horizontal
        {"id": 2, "x1": 0, "y1": 100.0, "x2": 5, "y2": 100.0},  # Duplikat desselben Levels
        {"id": 3, "x1": 0, "y1": 200.0, "x2": 5, "y2": 200.0},  # horizontal, hoeher
        {"id": 4, "x1": 0, "y1": 50.0, "x2": 5, "y2": 90.0},  # diagonal -- zaehlt NICHT als Level
    ]

    summary = dpg._lines_summary(raw)

    assert summary["total_lines"] == 4
    assert summary["horizontal_levels"] == [200.0, 100.0]  # dedupliziert + absteigend


def test_lines_summary_leere_liste() -> None:
    summary = dpg._lines_summary([])
    assert summary == {"total_lines": 0, "horizontal_levels": []}


# -- _labels_summary: Text+Preis, leere verworfen, auf max_labels gekappt ----


def test_labels_summary_verwirft_leere_eintraege() -> None:
    raw = [
        {"t": "A", "y": 10.0},
        {"t": "", "y": None},  # weder Text noch Preis -- verworfen
        {"t": "B", "y": 20.0},
    ]

    summary = dpg._labels_summary(raw, max_labels=50)

    assert summary["total_labels"] == 2
    assert summary["labels"] == [{"text": "A", "price": 10.0}, {"text": "B", "price": 20.0}]


def test_labels_summary_kappt_auf_die_letzten_max_labels() -> None:
    raw = [{"t": f"L{i}", "y": float(i)} for i in range(10)]

    summary = dpg._labels_summary(raw, max_labels=3)

    assert summary["total_labels"] == 10
    assert summary["showing"] == 3
    assert [entry["text"] for entry in summary["labels"]] == ["L7", "L8", "L9"]  # letzte drei


# -- _boxes_summary: {high, low}, dedupliziert, absteigend nach high --------


def test_boxes_summary_dedupliziert_und_sortiert() -> None:
    raw = [
        {"y1": 100.0, "y2": 90.0},  # high=100, low=90
        {"y1": 90.0, "y2": 100.0},  # gleiches Paar, vertauscht -- Duplikat
        {"y1": 200.0, "y2": 180.0},
    ]

    summary = dpg._boxes_summary(raw)

    assert summary["total_boxes"] == 3
    assert summary["zones"] == [{"high": 200.0, "low": 180.0}, {"high": 100.0, "low": 90.0}]


# -- _tables_summary: Zellen nach tid/row/col gruppiert, "a | b" ------------


def test_tables_summary_baut_zeilen_aus_zellen() -> None:
    raw = [
        {"tid": 1, "row": 0, "col": 0, "t": "A"},
        {"tid": 1, "row": 0, "col": 1, "t": "B"},
        {"tid": 1, "row": 1, "col": 0, "t": "C"},
        {"tid": 1, "row": 1, "col": 1, "t": "D"},
    ]

    summary = dpg._tables_summary(raw)

    assert summary["tables"] == [{"rows": ["A | B", "C | D"]}]


def test_tables_summary_mehrere_tabellen_getrennt() -> None:
    raw = [
        {"tid": 1, "row": 0, "col": 0, "t": "X"},
        {"tid": 2, "row": 0, "col": 0, "t": "Y"},
    ]

    summary = dpg._tables_summary(raw)

    assert summary["tables"] == [{"rows": ["X"]}, {"rows": ["Y"]}]


def test_tables_summary_leere_zeile_entfaellt() -> None:
    raw = [{"tid": 1, "row": 0, "col": 0, "t": ""}]
    summary = dpg._tables_summary(raw)
    assert summary["tables"] == [{"rows": []}]


# -- Tool-Kontrakt (je einmal) -------------------------------------------------


def test_get_pine_lines_kontrakt(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "yZaBcD",
                        "description": "Smart Money Concepts [LuxAlgo]",
                        "visible": True,
                        "lines": [{"y1": 100.0, "y2": 100.0}],
                        "boxes": [],
                        "labels": [],
                        "tables": [],
                        "table_cells": [],
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(dpg.data_get_pine_lines({}))

    assert result["ok"] is True, result
    assert result["data"]["count"] == 1
    assert result["data"]["indicators"][0]["horizontal_levels"] == [100.0]


def test_get_pine_labels_kontrakt_mit_max_labels(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "yZaBcD",
                        "description": "x",
                        "visible": True,
                        "lines": [],
                        "boxes": [],
                        "labels": [{"t": "A", "y": 1.0}, {"t": "B", "y": 2.0}],
                        "tables": [],
                        "table_cells": [],
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(dpg.data_get_pine_labels({"max_labels": 1}))

    assert result["ok"] is True, result
    assert result["data"]["indicators"][0]["showing"] == 1


def test_get_pine_boxes_kontrakt(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "x",
                        "description": "x",
                        "visible": True,
                        "lines": [],
                        "boxes": [{"y1": 10.0, "y2": 5.0}],
                        "labels": [],
                        "tables": [],
                        "table_cells": [],
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(dpg.data_get_pine_boxes({}))

    assert result["ok"] is True, result
    assert result["data"]["indicators"][0]["zones"] == [{"high": 10.0, "low": 5.0}]


def test_get_pine_tables_kontrakt(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "x",
                        "description": "x",
                        "visible": True,
                        "lines": [],
                        "boxes": [],
                        "labels": [],
                        "tables": [],
                        "table_cells": [{"tid": 1, "row": 0, "col": 0, "t": "A"}],
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(dpg.data_get_pine_tables({}))

    assert result["ok"] is True, result
    assert result["data"]["indicators"][0]["tables"] == [{"rows": ["A"]}]


def test_study_id_ohne_treffer_meldet_study_not_found(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "studies": []}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(dpg.data_get_pine_lines({"indicator_id": "ZZZ"}))

    assert result["ok"] is False
    assert result["status"] == "study_not_found"


def test_ungueltige_study_id_wird_abgelehnt() -> None:
    result = asyncio.run(dpg.data_get_pine_lines({"indicator_id": "  "}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_graphics_unavailable_wird_durchgereicht(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "no_api"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(dpg.data_get_pine_boxes({}))

    assert result["ok"] is False
    assert result["status"] == "no_api"
