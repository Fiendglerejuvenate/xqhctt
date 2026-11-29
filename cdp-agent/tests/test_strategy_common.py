# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tools/strategy_common.py` ohne echten Browser.

Kern-Kriterium: Strategie-Erkennung ueber `isTVScriptStrategy`,
NACHGEWIESEN DURCH TEST -- eine Quelle mit `is_price_study:true` aber
`isTVScriptStrategy:false` darf NICHT als Strategie erkannt werden, und
umgekehrt (`test_is_strategy_source_*`). Ob `reportData()` in der echten
Seite genau diese Rohform liefert, beweist die Messung vom 23.07.2026 plus
der Live-Konformitaetslauf.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, ScriptedClient

from tools import strategy_common


# -- _is_strategy_source: das Kern-Kriterium ---------------------------------


def test_is_strategy_source_ignoriert_is_price_study_und_nutzt_isTVScriptStrategy() -> None:
    # is_price_study:true, isTVScriptStrategy:false -- NICHT als Strategie erkannt
    # (Altprojekt-Bugs #48/#173/#181, Praezisierung 2).
    non_strategy = {"is_tv_script_strategy": False, "is_price_study": True, "is_strategy": None}
    assert strategy_common._is_strategy_source(non_strategy) is False

    # Umgekehrt: isTVScriptStrategy:true, is_price_study:false -- ERKANNT.
    strategy = {"is_tv_script_strategy": True, "is_price_study": False, "is_strategy": None}
    assert strategy_common._is_strategy_source(strategy) is True


def test_is_strategy_source_fallback_nur_wenn_isTVScriptStrategy_fehlt() -> None:
    # isTVScriptStrategy fehlt komplett (None == JS-undefined) -- Fallback auf
    # is_strategy greift (bislang nie gemessen, aber gefordert).
    fallback_true = {"is_tv_script_strategy": None, "is_strategy": True}
    assert strategy_common._is_strategy_source(fallback_true) is True

    fallback_false = {"is_tv_script_strategy": None, "is_strategy": None}
    assert strategy_common._is_strategy_source(fallback_false) is False

    # isTVScriptStrategy EXPLIZIT false gewinnt gegen is_strategy:true -- kein
    # Fallback, wenn das primaere Merkmal gesetzt ist.
    explicit_false_wins = {"is_tv_script_strategy": False, "is_strategy": True}
    assert strategy_common._is_strategy_source(explicit_false_wins) is False


# -- resolve_target_strategy --------------------------------------------------

_ONE_STRATEGY = {
    "ok": True,
    "sources": [
        {"id": "BFdZ44", "description": "vwma_v4_dws", "visible": True, "is_tv_script_strategy": True, "is_strategy": None},
        {"id": "abc123", "description": "Volume", "visible": True, "is_tv_script_strategy": False, "is_strategy": None},
    ],
}

_TWO_STRATEGIES = {
    "ok": True,
    "sources": [
        {"id": "aaa", "description": "S1", "visible": True, "is_tv_script_strategy": True, "is_strategy": None},
        {"id": "bbb", "description": "S2", "visible": True, "is_tv_script_strategy": True, "is_strategy": None},
    ],
}

_NO_STRATEGY = {
    "ok": True,
    "sources": [
        {"id": "abc123", "description": "Volume", "visible": True, "is_tv_script_strategy": False, "is_strategy": None},
    ],
}


def test_resolve_target_strategy_auto_auswahl_bei_genau_einer() -> None:
    client = ScriptedClient([_ONE_STRATEGY])
    source, failure = asyncio.run(strategy_common.resolve_target_strategy(client, None))
    assert failure is None
    assert source["id"] == "BFdZ44"


def test_resolve_target_strategy_ambiguous_bei_mehreren() -> None:
    client = ScriptedClient([_TWO_STRATEGIES])
    source, failure = asyncio.run(strategy_common.resolve_target_strategy(client, None))
    assert source is None
    assert failure["reason"] == "ambiguous_study"
    assert set(failure["detail"]) == {"aaa", "bbb"}


def test_resolve_target_strategy_kein_strategie_auf_dem_chart() -> None:
    client = ScriptedClient([_NO_STRATEGY])
    source, failure = asyncio.run(strategy_common.resolve_target_strategy(client, None))
    assert source is None
    assert failure["reason"] == "no_strategy_on_chart"


def test_resolve_target_strategy_explizite_study_id_nicht_gefunden() -> None:
    client = ScriptedClient([_ONE_STRATEGY])
    source, failure = asyncio.run(strategy_common.resolve_target_strategy(client, "nichtvorhanden"))
    assert source is None
    assert failure["reason"] == "study_not_found"


def test_resolve_target_strategy_explizite_study_id_ist_keine_strategie() -> None:
    client = ScriptedClient([_ONE_STRATEGY])
    source, failure = asyncio.run(strategy_common.resolve_target_strategy(client, "abc123"))
    assert source is None
    assert failure["reason"] == "not_a_strategy"


# -- _poll_report: kein fester Sleep, Deckel greift ---------------------------


def test_poll_report_liefert_sofort_bei_erstem_treffer() -> None:
    client = ScriptedClient([{"ok": True, "report": {"trades": []}}])
    sleep = RecordingSleep()
    result = asyncio.run(strategy_common._poll_report(client, "BFdZ44", sleep=sleep))
    assert result["ok"] is True
    assert sleep.calls == []  # kein einziger Poll-Umlauf noetig


def test_poll_report_pollt_bis_deckel_und_gibt_dann_grund_zurueck(monkeypatch) -> None:
    # Deckel klein gehalten, damit der Test nicht 61 Antworten braucht.
    monkeypatch.setattr(strategy_common, "REPORT_POLL_TIMEOUT", 0.3)
    rounds = max(1, int(0.3 / strategy_common.REPORT_POLL_INTERVAL) + 1)
    client = ScriptedClient([{"ok": False, "reason": "report_not_ready"}] * rounds)
    sleep = RecordingSleep()

    result = asyncio.run(strategy_common._poll_report(client, "BFdZ44", sleep=sleep))

    assert result["ok"] is False
    assert result["reason"] == "report_not_ready"
    assert len(sleep.calls) == rounds - 1
    assert all(pause == strategy_common.REPORT_POLL_INTERVAL for pause in sleep.calls)


def test_poll_report_bricht_bei_hartem_fehler_sofort_ab() -> None:
    client = ScriptedClient([{"ok": False, "reason": "study_not_found"}])
    sleep = RecordingSleep()
    result = asyncio.run(strategy_common._poll_report(client, "weg", sleep=sleep))
    assert result["reason"] == "study_not_found"
    assert sleep.calls == []


# -- ensure_strategy_report_ready: Ende-zu-Ende mit gescripteten Antworten ---


def test_ensure_strategy_report_ready_sichtbar_und_panel_schon_offen() -> None:
    client = ScriptedClient(
        [
            _ONE_STRATEGY,  # sources
            {"ok": True, "available": True, "visible": True},  # Panel-Zustand: schon offen
            {"ok": True, "report": {"currency": "USDT", "performance": {"all": {}}, "trades": []}},  # Report
        ]
    )
    prep = asyncio.run(strategy_common.ensure_strategy_report_ready(client, {}, sleep=RecordingSleep()))

    assert prep["ok"] is True
    assert prep["indicator_id"] == "BFdZ44"
    assert prep["unhidden_strategies"] == []
    assert prep["panel_opened"] is False  # war schon offen -- kein Nebenwirkungs-Marker


def test_ensure_strategy_report_ready_blendet_ein_und_oeffnet_panel() -> None:
    hidden_strategy = {
        "ok": True,
        "sources": [
            {"id": "BFdZ44", "description": "vwma_v4_dws", "visible": False, "is_tv_script_strategy": True, "is_strategy": None},
        ],
    }
    client = ScriptedClient(
        [
            hidden_strategy,  # sources
            {"ok": True, "before": False, "after": True},  # sichtbar stellen
            {"ok": True, "available": True, "visible": False},  # Panel-Zustand: zu
            {"ok": True},  # toggle (show)
            {"ok": True, "available": True, "visible": True},  # Panel-Zustand danach: offen
            {"ok": True, "report": {"trades": []}},  # Report
        ]
    )
    prep = asyncio.run(strategy_common.ensure_strategy_report_ready(client, {}, sleep=RecordingSleep()))

    assert prep["ok"] is True
    assert prep["unhidden_strategies"] == ["BFdZ44"]
    assert prep["panel_opened"] is True


def test_ensure_strategy_report_ready_ohne_strategie_meldet_grund_ohne_weiteren_zugriff() -> None:
    client = ScriptedClient([_NO_STRATEGY])
    prep = asyncio.run(strategy_common.ensure_strategy_report_ready(client, {}, sleep=RecordingSleep()))

    assert prep["ok"] is False
    assert prep["reason"] == "no_strategy_on_chart"
    assert prep["unhidden_strategies"] == []
    assert prep["panel_opened"] is False
    assert len(client.expressions) == 1  # kein Unhide-/Panel-/Poll-Versuch ohne Ziel-Strategie


def test_ensure_strategy_report_ready_invalid_study_id() -> None:
    client = ScriptedClient([])
    prep = asyncio.run(strategy_common.ensure_strategy_report_ready(client, {"indicator_id": "   "}, sleep=RecordingSleep()))
    assert prep["ok"] is False
    assert prep["reason"] == "invalid_parameter"
    assert client.expressions == []
