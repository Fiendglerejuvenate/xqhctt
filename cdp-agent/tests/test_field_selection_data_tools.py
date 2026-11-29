"""Feldauswahl von `tv_data_get_indicator_values`,
`tv_data_get_market_depth` und den vier Pine-Graphics-Tools -- gegen die
echte Registry, ohne Browser.

Der Mechanismus selbst (die fuenf Formen, die drei Fehlerfaelle) ist bereits
generisch in `test_field_selection.py` bewiesen; hier steht nur, dass GENAU
DIESE Tools ihn richtig anwenden -- Standard-Set ohne Angabe, `alles`
unveraendert gegen den direkten Aufruf gehalten. Die drei Strategie-Tester-
Tools der Gruppe stehen wegen der 350-Zeilen-Grenze in einer eigenen Datei,
`test_field_selection_strategy_tools.py`.
"""

from __future__ import annotations

import argparse
import asyncio

import pytest
from conftest import ScriptedClient

from tools import data_depth, data_pine_graphics, data_studies
from tools.registry_adapters import build_cli_parser, dispatch_cli


@pytest.fixture
def cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("tv-cdp", "echte Registry")


def _ueber_cli(parser, name: str, fields) -> dict:
    argv = [name]
    if fields is not None:
        argv += ["--fields", *fields]
    return asyncio.run(dispatch_cli(name, parser.parse_args(argv)))


# -- tv_data_get_indicator_values ---------------------------------------------

_STUDY_VALUES_RAW = {
    "ok": True,
    "studies": [
        {
            "study_id": "9MwEkq",
            "visible": True,
            "description": "Volatility Bands Inc",
            "bar_time": 1784678400,
            "plot_ids": ["plot_0", "plot_1"],
            "plot_titles": ["Upper Band", None],
            "values": [67943.57738582659, 1],
        }
    ],
}


def _patch_indicator_values(monkeypatch) -> None:
    client = ScriptedClient([dict(_STUDY_VALUES_RAW)])

    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(data_studies, "resolve_chart_client", fake_resolver)


def test_indicator_values_ohne_angabe_liefert_standard_set_ohne_plot_ids(
    monkeypatch, cli_parser
) -> None:
    _patch_indicator_values(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_indicator_values", None)

    assert ergebnis["ok"] is True
    study = ergebnis["data"]["indicators"][0]
    assert set(study) == {"indicator_id", "description", "visible", "bar_time", "plot_titles", "values"}
    assert ergebnis["data"]["count"] == 1


def test_indicator_values_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(
    monkeypatch, cli_parser
) -> None:
    _patch_indicator_values(monkeypatch)
    direkt = asyncio.run(data_studies.data_get_indicator_values({}))

    _patch_indicator_values(monkeypatch)
    ueber_huelle = _ueber_cli(cli_parser, "tv_data_get_indicator_values", ["alles"])

    assert ueber_huelle == direkt


def test_indicator_values_mit_plus_plot_ids(monkeypatch, cli_parser) -> None:
    _patch_indicator_values(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_indicator_values", ["+plot_ids"])

    assert ergebnis["data"]["indicators"][0]["plot_ids"] == ["plot_0", "plot_1"]


# -- tv_data_get_market_depth --------------------------------------------------

_DEPTH_RAW = {
    "ok": True,
    "bids": [{"price_display": "67.943,50", "size_display": "1,2"}],
    "asks": [{"price_display": "67.944,00", "size_display": "0,8"}],
    "open_attempted": True,
}


def _patch_market_depth(monkeypatch) -> None:
    client = ScriptedClient([dict(_DEPTH_RAW)])

    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(data_depth, "resolve_chart_client", fake_resolver)


def test_market_depth_ohne_angabe_liefert_bids_und_asks_ohne_open_attempted(
    monkeypatch, cli_parser
) -> None:
    _patch_market_depth(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_market_depth", None)

    assert ergebnis["ok"] is True
    assert set(ergebnis["data"]) == {"bids", "asks"}


def test_market_depth_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(
    monkeypatch, cli_parser
) -> None:
    _patch_market_depth(monkeypatch)
    direkt = asyncio.run(data_depth.data_get_market_depth({}))

    _patch_market_depth(monkeypatch)
    ueber_huelle = _ueber_cli(cli_parser, "tv_data_get_market_depth", ["alles"])

    assert ueber_huelle == direkt


def test_market_depth_mit_plus_diagnose_ergaenzt_open_attempted(monkeypatch, cli_parser) -> None:
    _patch_market_depth(monkeypatch)

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_market_depth", ["+diagnose"])

    assert ergebnis["data"]["open_attempted"] is True


# -- Pine-Graphics-Gruppe: gemeinsame Vorbereitung ------------------------------


def _patch_graphics(monkeypatch, raw: dict) -> None:
    client = ScriptedClient([raw])

    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(data_pine_graphics, "resolve_chart_client", fake_resolver)


_LINES_RAW = {
    "ok": True,
    "studies": [
        {
            "study_id": "9MwEkq",
            "description": "Zones",
            "visible": True,
            "lines": [{"y1": 100.0, "y2": 100.0}, {"y1": 200.0, "y2": 200.0}],
        }
    ],
}


def test_pine_lines_ohne_angabe_liefert_bereits_alle_felder(monkeypatch, cli_parser) -> None:
    """`felder_standard` == `felder_abfragbar` fuer dieses Tool (s. die Tool-Uebersicht des Projekts) --
    ohne Angabe kommt bereits die volle Form."""
    _patch_graphics(monkeypatch, dict(_LINES_RAW))
    direkt = asyncio.run(data_pine_graphics.data_get_pine_lines({}))

    _patch_graphics(monkeypatch, dict(_LINES_RAW))
    ergebnis = _ueber_cli(cli_parser, "tv_data_get_pine_lines", None)

    assert ergebnis == direkt


def test_pine_lines_ohne_diagnosefelder_sagt_das_bei_plus_diagnose(monkeypatch, cli_parser) -> None:
    _patch_graphics(monkeypatch, dict(_LINES_RAW))

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_pine_lines", ["+diagnose"])

    assert ergebnis["ok"] is True
    assert any("keine Diagnosefelder" in w for w in ergebnis["warnings"])


_LABELS_RAW = {
    "ok": True,
    "studies": [
        {
            "study_id": "9MwEkq",
            "description": "Marken",
            "visible": True,
            "labels": [{"t": "A", "y": 10.0}, {"t": "B", "y": 20.0}],
        }
    ],
}


def test_pine_labels_ohne_angabe_liefert_standard_set_ohne_showing(monkeypatch, cli_parser) -> None:
    _patch_graphics(monkeypatch, dict(_LABELS_RAW))

    ergebnis = _ueber_cli(cli_parser, "tv_data_get_pine_labels", None)

    indikator = ergebnis["data"]["indicators"][0]
    assert set(indikator) == {"indicator_id", "description", "visible", "total_labels", "labels"}


def test_pine_labels_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch_graphics(monkeypatch, dict(_LABELS_RAW))
    direkt = asyncio.run(data_pine_graphics.data_get_pine_labels({}))

    _patch_graphics(monkeypatch, dict(_LABELS_RAW))
    ueber_huelle = _ueber_cli(cli_parser, "tv_data_get_pine_labels", ["alles"])

    assert ueber_huelle == direkt


_BOXES_RAW = {
    "ok": True,
    "studies": [
        {
            "study_id": "9MwEkq",
            "description": "Zonen",
            "visible": True,
            "boxes": [{"y1": 50.0, "y2": 80.0}],
        }
    ],
}


def test_pine_boxes_ohne_angabe_liefert_bereits_alle_felder(monkeypatch, cli_parser) -> None:
    _patch_graphics(monkeypatch, dict(_BOXES_RAW))
    direkt = asyncio.run(data_pine_graphics.data_get_pine_boxes({}))

    _patch_graphics(monkeypatch, dict(_BOXES_RAW))
    ergebnis = _ueber_cli(cli_parser, "tv_data_get_pine_boxes", None)

    assert ergebnis == direkt


_TABLES_RAW = {
    "ok": True,
    "studies": [
        {
            "study_id": "9MwEkq",
            "description": "Tabelle",
            "visible": True,
            "table_cells": [
                {"tid": 1, "row": 0, "col": 0, "t": "a"},
                {"tid": 1, "row": 0, "col": 1, "t": "b"},
            ],
        }
    ],
}


def test_pine_tables_ohne_angabe_liefert_bereits_alle_felder(monkeypatch, cli_parser) -> None:
    _patch_graphics(monkeypatch, dict(_TABLES_RAW))
    direkt = asyncio.run(data_pine_graphics.data_get_pine_tables({}))

    _patch_graphics(monkeypatch, dict(_TABLES_RAW))
    ergebnis = _ueber_cli(cli_parser, "tv_data_get_pine_tables", None)

    assert ergebnis == direkt
