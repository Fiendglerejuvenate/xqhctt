# free signals: https://194-242-56-10.sslip.io/m/gh
"""`indicator_add` -- Auswahlregel, Vorher/Nachher-Diff, Dialog-Lebenszyklus
ohne echten Browser. Ob der Dialog-Klick in der echten Seite
eine Studie anlegt, beweist erst `test_indicator_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient

from tools import indicator_add

BEFORE_STATE = {
    "ok": True,
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [{"id": "9MwEkq", "name": "Volatility Bands Inc", "visible": True}],
    "bar_count": 784,
    "symbol_resolved": True,
}


def _after_state_with(new_study: dict) -> dict:
    state = dict(BEFORE_STATE)
    state["studies"] = BEFORE_STATE["studies"] + [new_study]
    return state


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(indicator_add, "resolve_chart_client", fake_resolver)


def test_indicator_add_fuegt_treffer_hinzu_und_weist_differenz_aus(monkeypatch) -> None:
    new_study = {"id": "abcXYZ", "name": "Relative Strength Index", "visible": True}
    client = ScriptedClient(
        [
            BEFORE_STATE,  # read_chart_state vor dem Eingriff
            {"ok": True, "opened": "clicked"},  # open_dialog
            {"ok": True},  # type_query
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},  # Bestaetigungs-Lesung
            {"ok": True},  # click_result
            _after_state_with(new_study),  # erste Polling-Runde: neue Studie schon da
            {"ok": False, "reason": "dialog_not_open"},  # close_dialog
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(indicator_add.indicator_add({"query": "Relative Strength Index"}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert result["data"]["added"] == new_study
    assert result["data"]["matched_title"] == "Relative Strength Index"
    assert result["data"]["source"] == "built_in"
    assert result["data"]["before_count"] == 1
    assert result["data"]["after_count"] == 2
    assert result["side_effects"] == ["indikator_hinzugefuegt"]
    assert len(client.calls) == 2  # Dialog per Escape geschlossen


def test_indicator_add_waehlt_exakten_titel_vor_teiltreffer(monkeypatch) -> None:
    items = [
        {"id": "PUB;longtitle", "title": "RSI Divergence Indicator strategy"},
        {"id": "STD;RSI", "title": "Relative Strength Index"},
        {"id": "PUB;rsi_exact", "title": "RSI"},
    ]
    new_study = {"id": "zzz111", "name": "RSI", "visible": True}
    client = ScriptedClient(
        [
            BEFORE_STATE,
            {"ok": True, "opened": "clicked"},
            {"ok": True},
            {"ok": True, "count": len(items), "items": items},
            {"ok": True, "count": len(items), "items": items},
            {"ok": True, "count": len(items), "items": items},  # Bestaetigungs-Lesung
            {"ok": True},  # click_result
            _after_state_with(new_study),
            {"ok": False, "reason": "dialog_not_open"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(indicator_add.indicator_add({"query": "RSI"}, sleep=RecordingSleep()))

    assert result["ok"] is True, result
    assert result["data"]["matched_title"] == "RSI"  # exakter Treffer, nicht der erste Teiltreffer
    # Der Klick muss die ID des exakten Treffers adressieren.
    click_expression = client.expressions[6]
    assert "rsi_exact" in click_expression


def test_indicator_add_ohne_treffer_meldet_ok_false(monkeypatch) -> None:
    client = ScriptedClient(
        [
            BEFORE_STATE,
            {"ok": True, "opened": "clicked"},
            {"ok": True},
            {"ok": True, "count": 0, "items": []},
            {"ok": True, "count": 0, "items": []},
            {"ok": True, "count": 0, "items": []},  # Bestaetigungs-Lesung
            {"ok": False, "reason": "dialog_not_open"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(indicator_add.indicator_add({"query": "zzzznope123"}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "no_matching_result"
    assert len(client.calls) == 2  # Dialog trotzdem geschlossen


def test_indicator_add_schliesst_dialog_wenn_klick_fehlschlaegt(monkeypatch) -> None:
    client = ScriptedClient(
        [
            BEFORE_STATE,
            {"ok": True, "opened": "clicked"},
            {"ok": True},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},  # Bestaetigungs-Lesung
            {"ok": False, "reason": "row_not_found"},  # click_result scheitert
            {"ok": False, "reason": "dialog_not_open"},  # close_dialog
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(indicator_add.indicator_add({"query": "Relative Strength Index"}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "click_failed"
    assert len(client.calls) == 2


def test_indicator_add_keine_neue_studie_trotz_klick_meldet_ok_false(monkeypatch) -> None:
    """Der Klick meldet Erfolg, aber die Studie taucht nie auf (z. B. defektes
    Community-Skript) -- kein stiller Erfolg, sondern ein ausgewiesener
    Fehlschlag mit vollstaendiger Vorher/Nachher-Zaehlung."""
    rounds = max(1, int(indicator_add.ADD_POLL_TIMEOUT / indicator_add.ADD_POLL_INTERVAL) + 1)
    client = ScriptedClient(
        [
            BEFORE_STATE,
            {"ok": True, "opened": "clicked"},
            {"ok": True},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},
            {"ok": True, "count": 1, "items": [{"id": "STD;RSI", "title": "Relative Strength Index"}]},  # Bestaetigungs-Lesung
            {"ok": True},  # click_result
            *([BEFORE_STATE] * rounds),  # Polling: nie eine neue Studie
            {"ok": False, "reason": "dialog_not_open"},  # close_dialog
            BEFORE_STATE,  # frischer Read nach dem Timeout (Fallback)
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(indicator_add.indicator_add({"query": "Relative Strength Index"}, sleep=RecordingSleep()))

    assert result["ok"] is False
    assert result["status"] == "indicator_not_added"
    assert result["data"]["before_count"] == 1
    assert result["data"]["after_count"] == 1


def test_indicator_add_lehnt_leeren_suchbegriff_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(indicator_add, "resolve_chart_client", fail_if_called)

    result = asyncio.run(indicator_add.indicator_add({"query": ""}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
