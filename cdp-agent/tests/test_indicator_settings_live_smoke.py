# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Indikatoren gegen einen echten Windows-Browser
-- Einstellungen, Sichtbarkeit, erzwungener Fehler.

Fortsetzung von `test_indicator_live_smoke.py` (Datei unter 350 Zeilen
gehalten). Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen
kann: dass `indicator_chart_set_inputs` einen numerischen UND einen Auswahl-Input
tatsaechlich setzt (Gegenprobe ueber `indicator_chart_get_inputs`), dass
`indicator_chart_set_visibility` verifiziert vor/nach umschaltet, dass der
Indikator-Dialog auch nach einem erzwungenen Fehler mitten im Aufruf wieder
zu ist -- gemessen am DOM (`[data-name="indicators-dialog"]`), nicht an
einer Hilfsvariable des Tests --, und dass der Chart nach der gesamten
Gruppe wieder genau die urspruenglichen Studies mit derselben Sichtbarkeit
traegt.

Jeder Test benutzt `protected_chart_state` (um die Aufraeumung neu angelegter
Studies erweitert, s. `tests/js/chart_state_restore.js`).

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_indicator_settings_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from tools import chart_manage_indicator, chart_state, data_studies, indicator_add, indicator_settings
from tools.chart_common import resolve_chart_client

pytestmark = pytest.mark.live


async def _fresh_state() -> dict:
    """Unabhaengiger Schnappschuss ueber das eigentliche Tool -- nicht ueber die
    Fixture, damit der Nachweis nicht an derselben Maschinerie haengt, die er
    belegen soll (Memory-Notiz "Nachweis misst, was der Nutzer sieht")."""
    result = await chart_state.chart_get_state({})
    assert result["ok"] is True, result
    return result["data"]


# -- Kriterium: indicator_chart_set_inputs -- numerisch UND Auswahl, Gegenprobe ----
# -- ueber indicator_chart_get_inputs -------------------------------------------------

# Keine festverdrahtete Input-Kennung mehr. Der
# eingebaute RSI fuehrt seine Eingaben seit einem TradingView-Umbau als
# `in_0`...`in_7` statt als `length`/`source` (gemessen 02.08.2026) -- eine
# feste Kennung prueft damit die Namenskonvention von TradingView, nicht das
# Tool. Der Test liest die Kennungen zur Laufzeit aus
# `indicator_chart_get_inputs` und waehlt ueber den Typ aus.

# Typkennungen aus `study.inputs()` -- das sind Typen, KEINE Input-Kennungen.
_NUMERIC_INPUT_TYPES = ("integer", "float")
_SELECTION_INPUT_TYPE = "source"
# Auswahlwerte einer Preisquellen-Eingabe. Der Test nimmt den ersten, der nicht
# ohnehin schon gesetzt ist -- ein unveraenderter Wert bewiese nichts.
_SELECTION_CANDIDATES = ("close", "open", "high", "low", "hl2", "hlc3", "ohlc4")


def _typed_inputs(inputs: dict) -> dict:
    """Nur die gewrappten Eingaben `{v, t}`. `study.inputs()` liefert daneben
    ungewrappte Felder (`pineId`, `pineVersion`) und je nach Skript-Typ auch
    rohe Werte ohne Typangabe -- die taugen zur typbasierten Auswahl nicht."""
    return {
        key: entry
        for key, entry in inputs.items()
        if isinstance(entry, dict) and "t" in entry and "v" in entry
    }


def _input_value(entry) -> object:
    """Wert einer Eingabe, gewrappt (`{v, t}`) wie ungewrappt."""
    return entry["v"] if isinstance(entry, dict) and "v" in entry else entry


def _pick_numeric_input(typed: dict) -> tuple[str, float] | None:
    """Erste numerische Eingabe mit ihrem aktuellen Wert."""
    for key, entry in typed.items():
        value = entry["v"]
        if entry.get("t") in _NUMERIC_INPUT_TYPES and isinstance(value, (int, float)) and not isinstance(value, bool):
            return key, value
    return None


def _pick_selection_input(typed: dict) -> tuple[str, str] | None:
    """Erste Auswahl-Eingabe mit einem Zielwert, der vom aktuellen abweicht."""
    for key, entry in typed.items():
        value = entry["v"]
        if entry.get("t") != _SELECTION_INPUT_TYPE or not isinstance(value, str):
            continue
        for candidate in _SELECTION_CANDIDATES:
            if candidate != value:
                return key, candidate
    return None


async def _measure_set_inputs(indicator_id: str) -> dict:
    """Kennungen zur Laufzeit lesen, setzen, zurueckmessen."""
    before = await data_studies.indicator_chart_get_inputs({"indicator_id": indicator_id})
    assert before["ok"] is True, before
    typed = _typed_inputs(before["data"]["inputs"])

    numeric = _pick_numeric_input(typed)
    selection = _pick_selection_input(typed)
    if numeric is None or selection is None:
        return {
            "skip_reason": (
                "kein verwendbares Eingabepaar in dieser Studie -- gebraucht wird eine Eingabe "
                f"vom Typ {_NUMERIC_INPUT_TYPES} und eine vom Typ '{_SELECTION_INPUT_TYPE}'; "
                f"vorhandene Typen: {sorted({str(e.get('t')) for e in typed.values()})}"
            )
        }

    numeric_key, numeric_before = numeric
    selection_key, selection_target = selection
    numeric_target = numeric_before + 1

    set_result = await indicator_settings.indicator_chart_set_inputs(
        {
            "indicator_id": indicator_id,
            "inputs": {numeric_key: numeric_target, selection_key: selection_target},
        }
    )
    gegenprobe = await data_studies.indicator_chart_get_inputs({"indicator_id": indicator_id})
    return {
        "numeric_key": numeric_key,
        "numeric_target": numeric_target,
        "selection_key": selection_key,
        "selection_target": selection_target,
        "set_result": set_result,
        "gegenprobe": gegenprobe,
    }


def test_live_set_inputs_numerisch_und_auswahl_verifiziert_ueber_indicator_chart_get_inputs(
    protected_chart_state,
) -> None:
    async def scenario() -> dict:
        try:
            add_result = await indicator_add.indicator_add(
                {"query": "Relative Strength Index"}
            )
            assert add_result["ok"] is True, add_result
            indicator_id = add_result["data"]["added"]["id"]

            try:
                measured = await _measure_set_inputs(indicator_id)
            finally:
                # Auch der Skip-Weg raeumt die selbst angelegte Studie ab.
                remove_result = await chart_manage_indicator.indicator_chart_remove_by_id(
                    {"indicator_id": indicator_id}
                )
            measured["remove_result"] = remove_result
            return measured
        finally:
            await connection.close_all()

    measured = asyncio.run(scenario())

    if "skip_reason" in measured:
        pytest.skip(measured["skip_reason"])

    numeric_key = measured["numeric_key"]
    selection_key = measured["selection_key"]

    set_result = measured["set_result"]
    assert set_result["ok"] is True, set_result
    assert set_result["data"]["unknown_inputs"] == []
    assert set_result["data"]["confirmed"][numeric_key] == measured["numeric_target"]  # numerischer Input
    assert set_result["data"]["confirmed"][selection_key] == measured["selection_target"]  # Auswahl-Input

    # Gegenprobe: unabhaengiges Tool (indicator_chart_get_inputs) sieht dieselben Werte.
    gegenprobe = measured["gegenprobe"]
    assert gegenprobe["ok"] is True, gegenprobe
    gegen_inputs = gegenprobe["data"]["inputs"]
    assert _input_value(gegen_inputs[numeric_key]) == measured["numeric_target"]
    assert _input_value(gegen_inputs[selection_key]) == measured["selection_target"]

    assert measured["remove_result"]["ok"] is True, measured["remove_result"]


def test_live_set_inputs_unbekannte_study_id_meldet_study_not_found(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            # Die Kennung ist hier gleichgueltig -- das Tool bricht schon an der
            # unbekannten Study ab, bevor es Eingaben ansieht.
            return await indicator_settings.indicator_chart_set_inputs(
                {"indicator_id": "GARBAGE_ENTITY_ID_XYZ", "inputs": {"ignored_input": 5}}
            )
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "study_not_found"


# -- Kriterium: indicator_chart_set_visibility -- verifiziert vor/nach ----------


def test_live_set_visibility_blendet_ausgeblendete_study_ein_und_zurueck(
    protected_chart_state,
) -> None:
    async def scenario() -> tuple[dict, dict, dict, dict, dict]:
        try:
            add_result = await indicator_add.indicator_add(
                {"query": "Relative Strength Index"}
            )
            assert add_result["ok"] is True, add_result
            indicator_id = add_result["data"]["added"]["id"]

            # Voraussetzung selbst herstellen (Grundsatz "Auf dem
            # Testlayout arbeiten"): der Test haengt sich nicht an eine
            # zufaellig ausgeblendete Study eines fremden Layouts, sondern
            # legt sie an und blendet sie aus -- das ist die hergestellte
            # Voraussetzung, noch nicht der eigentliche Nachweis.
            setup_result = await indicator_settings.indicator_chart_set_visibility(
                {"indicator_id": indicator_id, "visible": False}
            )
            assert setup_result["ok"] is True, setup_result

            show_result = await indicator_settings.indicator_chart_set_visibility(
                {"indicator_id": indicator_id, "visible": True}
            )
            fresh = await _fresh_state()
            hide_result = await indicator_settings.indicator_chart_set_visibility(
                {"indicator_id": indicator_id, "visible": False}
            )
            remove_result = await chart_manage_indicator.indicator_chart_remove_by_id(
                {"indicator_id": indicator_id}
            )
            return add_result, show_result, fresh, hide_result, remove_result
        finally:
            await connection.close_all()

    add_result, show_result, fresh, hide_result, remove_result = asyncio.run(scenario())
    indicator_id = add_result["data"]["added"]["id"]

    assert show_result["ok"] is True, show_result
    assert show_result["data"] == {"indicator_id": indicator_id, "before": False, "after": True}
    fresh_study = next(s for s in fresh["indicators"] if s["id"] == indicator_id)
    assert fresh_study["visible"] is True

    assert hide_result["ok"] is True, hide_result
    assert hide_result["data"]["after"] is False

    assert remove_result["ok"] is True, remove_result


# -- Kriterium: Dialog ist nach einem erzwungenen Fehler wieder zu -----------
# -- gemessen am DOM, nicht an einer Hilfsvariable des Tests -----------------


def test_live_erzwungener_fehler_mitten_im_indicator_add_schliesst_dialog_trotzdem(
    protected_chart_state,
) -> None:
    baseline_ids = {s["id"] for s in protected_chart_state["studies"]}

    async def scenario() -> tuple[dict, bool, dict]:
        try:
            client, config, failure = await resolve_chart_client({})
            assert failure is None, failure
            original_evaluate = client.evaluate

            call_count = {"n": 0}

            async def flaky_evaluate(expression, **kwargs):
                # Bricht ERST NACH dem Dialog-Oeffnen ab (beim Tippen des
                # Suchbegriffs) -- ein Abbruch VOR dem Oeffnen wuerde nichts
                # ueber das Schliessen beweisen.
                if "indicators-dialog-search-input" in expression:
                    call_count["n"] += 1
                    raise RuntimeError("erzwungener Fehler mitten im Aufruf (Live-Test)")
                return await original_evaluate(expression, **kwargs)

            client.evaluate = flaky_evaluate
            try:
                await indicator_add.indicator_add({"query": "RSI"}, config=config)
            except RuntimeError:
                pass  # der erzwungene Fehler ist erwartet -- Kriterium ist das Schliessen danach

            client.evaluate = original_evaluate
            # DOM-Nachweis direkt, keine Hilfsvariable des Tools: der Dialog
            # ist tatsaechlich verschwunden.
            dialog_probe = await client.evaluate(
                '(function(){return !!document.querySelector(\'[data-name="indicators-dialog"]\');})();'
            )
            fresh = await _fresh_state()
            return {"forced_calls": call_count["n"]}, dialog_probe, fresh
        finally:
            await connection.close_all()

    forced, dialog_still_open, fresh = asyncio.run(scenario())

    assert forced["forced_calls"] >= 1, "der erzwungene Fehler wurde nie ausgeloest -- Nachweis wertlos"
    assert dialog_still_open is False, "Indikator-Dialog ist nach dem erzwungenen Fehler noch offen"
    assert {s["id"] for s in fresh["indicators"]} == baseline_ids


# -- Abschluss-Kriterium: Chart traegt danach wieder genau die urspruenglichen -
# -- Studies mit derselben Sichtbarkeit (geprueft ueber die Fixture selbst) ----


def test_live_chart_traegt_nach_der_gesamten_gruppe_wieder_die_urspruenglichen_studies(
    protected_chart_state,
) -> None:
    """Kein eigener Eingriff -- dieser Test liest nur nach, dass die Fixture
    (bzw. die vorherigen Tests dieser Datei ueber ihren eigenen remove-Weg)
    den Chart bereits im Ausgangszustand haelt, BEVOR ihr eigener Teardown
    laeuft."""

    async def scenario() -> dict:
        try:
            return await _fresh_state()
        finally:
            await connection.close_all()

    fresh = asyncio.run(scenario())

    baseline_by_id = {s["id"]: s["visible"] for s in protected_chart_state["studies"]}
    fresh_by_id = {s["id"]: s["visible"] for s in fresh["indicators"]}
    assert fresh_by_id == baseline_by_id, (fresh_by_id, baseline_by_id)
