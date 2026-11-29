# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`pine_get_editor_source`, `pine_set_editor_source` ohne echten Browser.

Ob Monaco in der echten Seite tatsaechlich Umlaute/Sonderzeichen zeichengleich
zurueckliefert, beweist erst `test_pine_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_source


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_source, "resolve_chart_client", fake_resolver)


# -- pine_get_editor_source -----------------------------------------------------------


def test_get_source_liest_bei_bereits_offenem_editor(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "source": '//@version=6\nindicator("x")', "length": 26, "line_count": 2},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_source.pine_get_editor_source({}))

    assert result["ok"] is True, result
    assert result["data"]["source"] == '//@version=6\nindicator("x")'
    assert result["side_effects"] == ["pine_editor_geoeffnet"]


async def _no_sleep(_seconds: float) -> None:
    return None


def test_get_source_oeffnet_editor_falls_geschlossen(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": False},  # is_editor_open (ensure_editor_open Start)
            {"ok": True},  # open_click
            {"ok": True, "open": True},  # Poll-Runde 1 -- sofort erfolgreich
            {"ok": True, "source": "code", "length": 4, "line_count": 1},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_source.pine_get_editor_source({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["source"] == "code"


def test_get_source_meldet_editor_not_available_bei_dauerhaft_geschlossenem_editor(monkeypatch) -> None:
    from tools import pine_common

    monkeypatch.setattr(pine_common, "OPEN_POLL_ATTEMPTS", 3)
    responses = [{"ok": True, "open": False}, {"ok": True}]
    responses += [{"ok": True, "open": False}] * 5
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_source.pine_get_editor_source({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "editor_not_available"


# -- pine_set_editor_source -------------------------------------------------------------


def test_set_source_schreibt_und_verifiziert_zeichengleiche_ruecklesung(monkeypatch) -> None:
    umlaut_source = '//@version=6\nindicator("Ümläut äöüß €")\nplot(close)'
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "source": umlaut_source},  # set_source (JS liest selbst zurueck)
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_source.pine_set_editor_source({"source": umlaut_source}))

    assert result["ok"] is True, result
    assert result["data"]["source"] == umlaut_source
    assert result["side_effects"] == ["pine_editor_inhalt_ersetzt"]


def test_set_source_meldet_readback_mismatch_statt_falschen_erfolg_zu_behaupten(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "source": "ANDERER INHALT"},  # Monaco hat etwas anderes uebernommen
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_source.pine_set_editor_source({"source": "gewuenschter inhalt"}))

    assert result["ok"] is False
    assert result["status"] == "readback_mismatch"


def test_set_source_lehnt_nicht_string_ab(monkeypatch) -> None:
    result = asyncio.run(pine_source.pine_set_editor_source({"source": 123}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
