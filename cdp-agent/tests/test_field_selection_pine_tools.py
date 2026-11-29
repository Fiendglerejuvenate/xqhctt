"""Feldauswahl der sechs Pine-Script-Tools -- gegen die echte
Registry, ohne Browser.

Der Mechanismus selbst (die fuenf Formen, die drei Fehlerfaelle) ist bereits
generisch in `test_field_selection.py` bewiesen; hier steht nur, dass GENAU
DIESE Tools ihn richtig anwenden -- Standard-Set ohne Angabe, `alles`
unveraendert gegen den direkten Aufruf gehalten. Die ScriptedClient-Folgen
sind aus den bestehenden Mock-Tests der jeweiligen Module uebernommen
(`test_pine_source.py`, `test_pine_compile.py`, `test_pine_runtime_errors.py`,
`test_pine_save.py`, `test_pine_scripts.py`), nicht neu erfunden."""

from __future__ import annotations

import argparse
import asyncio

import pytest
from conftest import ScriptedClient

from tools import pine_compile, pine_runtime_errors, pine_save, pine_scripts, pine_source
from tools.registry_adapters import build_cli_parser, dispatch_cli


@pytest.fixture
def cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("tv-cdp", "echte Registry")


def _ueber_cli(parser, tool_name: str, fields, **flags) -> dict:
    argv = [tool_name]
    for flag, value in flags.items():
        argv += [f"--{flag.replace('_', '-')}", value]
    if fields is not None:
        argv += ["--fields", *fields]
    return asyncio.run(dispatch_cli(tool_name, parser.parse_args(argv)))


def _patch(monkeypatch, module, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(module, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


# -- tv_pine_set_editor_source --------------------------------------------------

_UMLAUT_SOURCE = '//@version=6\nindicator("Ümläut")\nplot(close)'


def _set_source_client() -> ScriptedClient:
    return ScriptedClient([{"ok": True, "open": True}, {"ok": True, "source": _UMLAUT_SOURCE}])


def test_set_editor_source_ohne_angabe_liefert_standard_set_ohne_source(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_source, _set_source_client())

    ergebnis = _ueber_cli(cli_parser, "tv_pine_set_editor_source", None, source=_UMLAUT_SOURCE)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"length", "line_count"}


def test_set_editor_source_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_source, _set_source_client())
    direkt = asyncio.run(pine_source.pine_set_editor_source({"source": _UMLAUT_SOURCE}))

    _patch(monkeypatch, pine_source, _set_source_client())
    ueber_huelle = _ueber_cli(cli_parser, "tv_pine_set_editor_source", ["alles"], source=_UMLAUT_SOURCE)

    assert ueber_huelle == direkt


# -- tv_pine_compile_and_add_to_chart --------------------------------------------

_STUDIES = [{"id": "9MwEkq", "name": "Volatility Bands Inc", "visible": True}]


def _compile_client() -> ScriptedClient:
    return ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "studies": _STUDIES},  # before_state
            # get_binding_state -- ungebunden, deshalb wird die Cloud-Bibliothek
            # gar nicht erst gelesen und `cloud_saved` bleibt null.
            {"ok": True, "bound": False, "script_id": None, "script_name": None},
            {"ok": True, "clicked": True},  # click_compile
            {"ok": True, "present": False},  # is_unsaved_changes_dialog_open
            {"ok": True, "markers": [{"line": 1, "column": 1, "message": "veraltet", "severity": 4}]},  # get_markers
            {"ok": True, "studies": _STUDIES},  # after_state
        ]
    )


def test_compile_ohne_angabe_liefert_standard_set_ohne_warnings(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_compile, _compile_client())

    ergebnis = _ueber_cli(cli_parser, "tv_pine_compile_and_add_to_chart", None)

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {
        "clicked", "chart_effect", "added_indicator_ids", "updated_indicator_ids",
        "has_errors", "error_count", "warning_count", "errors", "cloud_saved",
    }


def test_compile_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_compile, _compile_client())
    direkt = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    _patch(monkeypatch, pine_compile, _compile_client())
    ueber_huelle = _ueber_cli(cli_parser, "tv_pine_compile_and_add_to_chart", ["alles"])

    assert ueber_huelle == direkt


# -- tv_pine_get_runtime_errors ---------------------------------------------------

_RUNTIME_STUDIES_RAW = {
    "ok": True,
    "studies": [{"study_id": "BFdZ44", "description": "vwma_v4_dws", "visible": True, "status": {"type": 2}}],
}


def test_runtime_errors_ohne_angabe_liefert_standard_set_ohne_raw(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_runtime_errors, ScriptedClient([dict(_RUNTIME_STUDIES_RAW)]))

    ergebnis = _ueber_cli(cli_parser, "tv_pine_get_runtime_errors", None)

    assert ergebnis["ok"] is True, ergebnis
    indikator = ergebnis["data"]["indicators"][0]
    assert set(indikator) == {"indicator_id", "description", "visible", "has_runtime_error", "code", "message", "line"}


def test_runtime_errors_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_runtime_errors, ScriptedClient([dict(_RUNTIME_STUDIES_RAW)]))
    direkt = asyncio.run(pine_runtime_errors.pine_get_runtime_errors({}))

    _patch(monkeypatch, pine_runtime_errors, ScriptedClient([dict(_RUNTIME_STUDIES_RAW)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_pine_get_runtime_errors", ["alles"])

    assert ueber_huelle == direkt


# -- tv_pine_save ------------------------------------------------------------------


def _listing(version: str) -> dict:
    """Antwort der pine-facade-Liste -- der Wirkungsnachweis des direkten
    Speicherpfades (s. `pine_save._read_revision`)."""
    return {
        "ok": True,
        "scripts": [
            {
                "id": "USER;x",
                "editor_name": "zz_test_bound_script",
                "code_name": "zz_test_code",
                "version": version,
                "modified": f"2026-08-20T10:00:0{version[0]}",
            }
        ],
    }


def _save_client() -> ScriptedClient:
    """Direkt-Speichern-Pfad (Session bereits an 'name' gebunden), identische
    Folge wie `test_pine_save.py::test_save_direkt_wenn_gebunden_und_name_passt`."""
    return ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # pre_existing_dialog
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;x",
                "script_name": "zz_test_bound_script",
                "script_title": "zz_test_bound_script",
            },
            _listing("3.0"),  # Vorher-Stand aus der Bibliothek, VOR dem Ctrl+S
            # save_state VOR dem Ctrl+S: "unsaved" heisst, es gibt etwas zu
            # speichern -- sonst meldete das Tool already_saved ohne Tastendruck.
            {"ok": True, "unsaved": True, "dialog_open": False, "title": None},
            {"ok": True, "x": 500.0, "y": 400.0},  # container_rect
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "zz_test_bound_script"},  # save_state
            _listing("4.0"),  # Nachher: Version gestiegen -> gespeichert
            {"ok": True, "bound": True, "script_id": "USER;x", "script_name": "zz_test_bound_script", "script_title": "zz_test_code"},
            {"ok": True, "source": '//@version=6\nindicator("zz_test_code")\nplot(close)\n'},
        ]
    )


def test_save_ohne_angabe_liefert_standard_set(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_save, _save_client())

    ergebnis = _ueber_cli(cli_parser, "tv_pine_save", None, name="zz_test_bound_script")

    assert ergebnis["ok"] is True, ergebnis
    # Der direkte Pfad traegt jetzt zusaetzlich `version` (die
    # Cloud-Version, an der er seinen Erfolg belegt) -- als DIAGNOSEfeld, das
    # ohne Angabe also nicht mitkommt. Das Standard-Set bleibt unveraendert.
    assert set(ergebnis["data"]) == {"name", "saved", "editor_name", "code_name"}


def test_save_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_save, _save_client())
    direkt = asyncio.run(pine_save.pine_save({"name": "zz_test_bound_script"}, sleep=_no_sleep))

    _patch(monkeypatch, pine_save, _save_client())
    ueber_huelle = _ueber_cli(cli_parser, "tv_pine_save", ["alles"], name="zz_test_bound_script")

    assert ueber_huelle == direkt


# -- tv_pine_get_script_source ------------------------------------------------


def _get_script_source_client() -> ScriptedClient:
    # Keine `is_editor_open`-Antwort mehr -- das Tool oeffnet den
    # Editor nicht und fasst ihn ueberhaupt nicht an.
    return ScriptedClient(
        [
            {
                "ok": True,
                "editor_name": "Mein Skript",
                "code_name": "Mein Titel",
                "matched_by": "editor_name",
                "script_id": "abc123",
                "source": "//@version=6\nindicator(1)",
            },
        ]
    )


def test_get_script_source_ohne_angabe_liefert_standard_set_mit_source(monkeypatch, cli_parser) -> None:
    """`source` ist seit dem Umbau zum reinen Lese-Tool der ZWECK
    des Aufrufs und gehoert damit ins Standard-Set -- vorher stand der Text
    danach ohnehin im Editor und kam nur auf Anforderung mit."""
    _patch(monkeypatch, pine_scripts, _get_script_source_client())

    ergebnis = _ueber_cli(cli_parser, "tv_pine_get_script_source", None, name="Mein Skript")

    assert ergebnis["ok"] is True, ergebnis
    # KORRIGIERT (Querschnitt A): `matched_by` ist Diagnose, nicht
    # Standard-Set -- s. Bericht.
    assert set(ergebnis["data"]) == {"editor_name", "code_name", "script_id", "source"}


def test_get_script_source_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_scripts, _get_script_source_client())
    direkt = asyncio.run(pine_scripts.pine_get_script_source({"name": "Mein Skript"}))

    _patch(monkeypatch, pine_scripts, _get_script_source_client())
    ueber_huelle = _ueber_cli(cli_parser, "tv_pine_get_script_source", ["alles"], name="Mein Skript")

    assert ueber_huelle == direkt


def test_get_script_source_mit_plus_diagnose_ergaenzt_matched_by(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_scripts, _get_script_source_client())

    ergebnis = _ueber_cli(cli_parser, "tv_pine_get_script_source", ["+diagnose"], name="Mein Skript")

    assert ergebnis["data"]["matched_by"] == "editor_name"


def test_get_script_source_mit_out_file_tauscht_source_gegen_pfad_und_laenge(monkeypatch, cli_parser, tmp_path) -> None:
    """Ueber die Huelle gegengeprueft: bei gesetztem out_file traegt das
    Standard-Set out_file und length statt source."""
    _patch(monkeypatch, pine_scripts, _get_script_source_client())
    ziel = tmp_path / "skript.pine"

    ergebnis = _ueber_cli(
        cli_parser, "tv_pine_get_script_source", None, name="Mein Skript", out_file=str(ziel)
    )

    assert ergebnis["ok"] is True, ergebnis
    assert set(ergebnis["data"]) == {"editor_name", "code_name", "script_id", "out_file", "length"}
    assert ergebnis["data"]["out_file"] == str(ziel)


def test_get_script_source_mit_out_file_und_plus_source_liefert_den_text_dennoch(
    monkeypatch, cli_parser, tmp_path
) -> None:
    _patch(monkeypatch, pine_scripts, _get_script_source_client())
    ziel = tmp_path / "skript.pine"

    ergebnis = _ueber_cli(
        cli_parser, "tv_pine_get_script_source", ["+source"], name="Mein Skript", out_file=str(ziel)
    )

    assert ergebnis["ok"] is True, ergebnis
    assert ergebnis["data"]["source"] == "//@version=6\nindicator(1)"


# -- tv_pine_list_scripts -----------------------------------------------------------

_SCRIPTS_RAW = {
    "ok": True,
    "scripts": [
        {"id": "a1", "editor_name": "Skript A", "code_name": "Titel A", "version": 3, "modified": 123},
        {"id": "a2", "editor_name": None, "code_name": "Nur ein Titel", "version": 1, "modified": 456},
    ],
}


def test_list_scripts_ohne_angabe_liefert_standard_set_ohne_code_name_und_version(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_scripts, ScriptedClient([dict(_SCRIPTS_RAW)]))

    ergebnis = _ueber_cli(cli_parser, "tv_pine_list_scripts", None)

    assert ergebnis["ok"] is True, ergebnis
    eintrag = ergebnis["data"]["scripts"][0]
    assert set(eintrag) == {"id", "editor_name", "modified"}
    assert ergebnis["data"]["count"] == 2


def test_list_scripts_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_scripts, ScriptedClient([dict(_SCRIPTS_RAW)]))
    direkt = asyncio.run(pine_scripts.pine_list_scripts({}))

    _patch(monkeypatch, pine_scripts, ScriptedClient([dict(_SCRIPTS_RAW)]))
    ueber_huelle = _ueber_cli(cli_parser, "tv_pine_list_scripts", ["alles"])

    assert ueber_huelle == direkt


def test_list_scripts_mit_plus_code_name(monkeypatch, cli_parser) -> None:
    _patch(monkeypatch, pine_scripts, ScriptedClient([dict(_SCRIPTS_RAW)]))

    ergebnis = _ueber_cli(cli_parser, "tv_pine_list_scripts", ["+code_name"])

    assert ergebnis["data"]["scripts"][0]["code_name"] == "Titel A"
    assert "version" not in ergebnis["data"]["scripts"][0]
