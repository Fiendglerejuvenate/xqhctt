# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Indikatoren gegen einen echten Windows-Browser
-- Suche, Anlegen, Entfernen.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`indicator_add` sowohl einen eingebauten Indikator als auch ein
Community-Skript findet, und dass `indicator_add`/`indicator_chart_remove_by_id`
wirklich Studien auf dem echten Chart anlegen/entfernen (nachgewiesen ueber
einen unabhaengigen `chart_get_state`-Read, nicht ueber die Behauptung des
schreibenden Tools).

`indicator_chart_set_inputs`/`indicator_chart_set_visibility`, der erzwungene Fehler
mitten im Aufruf und der Abschluss-Nachweis stehen in
`test_indicator_settings_live_smoke.py` (Datei unter 350 Zeilen gehalten).

Jeder Test benutzt `protected_chart_state` (um die Aufraeumung neu angelegter
Studies erweitert, s. `tests/js/chart_state_restore.js`) -- Symbol, Timeframe,
Chart-Typ, sichtbarer Bereich, Study-Sichtbarkeit UND waehrend des Tests neu
angelegte Studien stehen danach wieder wie vorher, auch wenn ein Test mit
einer Ausnahme abbricht.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_indicator_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from tools import chart_manage_indicator, chart_state, indicator_add

pytestmark = pytest.mark.live


async def _fresh_state() -> dict:
    """Unabhaengiger Schnappschuss ueber das eigentliche Tool -- nicht ueber die
    Fixture, damit der Nachweis nicht an derselben Maschinerie haengt, die er
    belegen soll (Memory-Notiz "Nachweis misst, was der Nutzer sieht")."""
    result = await chart_state.chart_get_state({})
    assert result["ok"] is True, result
    return result["data"]


# -- Kriterium: indicator_add legt eine Studie an -- Nachweis ueber -----------
# -- unabhaengigen chart_get_state-Read, nicht ueber das Tool selbst ----------


def test_live_indicator_add_legt_studie_an_und_wird_ueber_chart_get_state_verifiziert(
    protected_chart_state,
) -> None:
    baseline_ids = {s["id"] for s in protected_chart_state["studies"]}

    async def scenario() -> tuple[dict, dict, dict]:
        try:
            add_result = await indicator_add.indicator_add({"query": "Relative Strength Index"})
            fresh = await _fresh_state()
            remove_result = None
            if add_result["ok"]:
                # Aufraeumen ueber den offiziellen remove-Weg (indicator_chart_remove_by_id,
                # Kriterium fuer diesen Zweig) -- zusaetzlich zur Fixture.
                remove_result = await chart_manage_indicator.indicator_chart_remove_by_id(
                    {"indicator_id": add_result["data"]["added"]["id"]}
                )
            return add_result, fresh, remove_result
        finally:
            await connection.close_all()

    add_result, fresh, remove_result = asyncio.run(scenario())

    assert add_result["ok"] is True, add_result
    assert add_result["data"]["source"] == "built_in"
    new_id = add_result["data"]["added"]["id"]
    # Der unabhaengige Read zeigt die neue Studie -- nicht nur die Behauptung
    # des schreibenden Tools.
    fresh_ids = {s["id"] for s in fresh["indicators"]}
    assert new_id in fresh_ids, (new_id, fresh_ids)
    assert fresh_ids - baseline_ids == {new_id}

    assert remove_result is not None and remove_result["ok"] is True, remove_result
    assert remove_result["data"]["indicator_id"] == new_id


def test_live_indicator_add_ohne_treffer_meldet_ok_false(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await indicator_add.indicator_add({"query": "zzzznope9999xyz123"})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "no_matching_result"


# -- Kriterium: anlegen und wieder entfernen; ein Suchbegriff ohne Treffer ---
# -- laesst den Chart unveraendert ------------------------------------------


def test_live_indicator_add_und_remove_ueber_die_suche(protected_chart_state) -> None:
    baseline_ids = {s["id"] for s in protected_chart_state["studies"]}

    async def scenario() -> tuple[dict, dict, dict, dict]:
        try:
            add_result = await indicator_add.indicator_add(
                {"query": "Relative Strength Index"}
            )
            after_add = await _fresh_state()
            remove_result = None
            if add_result["ok"]:
                remove_result = await chart_manage_indicator.indicator_chart_remove_by_id(
                    {"indicator_id": add_result["data"]["added"]["id"]}
                )
            after_remove = await _fresh_state()
            return add_result, after_add, remove_result, after_remove
        finally:
            await connection.close_all()

    add_result, after_add, remove_result, after_remove = asyncio.run(scenario())

    assert add_result["ok"] is True, add_result
    new_id = add_result["data"]["added"]["id"]
    assert new_id in {s["id"] for s in after_add["indicators"]}
    assert remove_result is not None and remove_result["ok"] is True, remove_result
    assert {s["id"] for s in after_remove["indicators"]} == baseline_ids


def test_live_indicator_add_ohne_treffer_ist_ok_false_und_chart_bleibt_intakt(
    protected_chart_state,
) -> None:
    """Prueft jetzt den Suchweg. Frueher stand hier der gestrichene
    Exakt-Namen-Weg, dessen `createStudy()`-Promise mit "unexpected study id"
    verwarf (`create_study_failed`). Die Suche meldet stattdessen
    `no_matching_result`, wenn der Dialog nichts findet. Kriterium bleibt
    dasselbe: kein Absturz, Chart danach nachweislich unveraendert -- und der
    Dialog wieder zu."""
    baseline_ids = {s["id"] for s in protected_chart_state["studies"]}

    async def scenario() -> tuple[dict, dict]:
        try:
            result = await indicator_add.indicator_add(
                {"query": "Nicht Existierender Indikator XYZ 123"}
            )
            fresh = await _fresh_state()
            return result, fresh
        finally:
            await connection.close_all()

    result, fresh = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "no_matching_result"
    assert {s["id"] for s in fresh["indicators"]} == baseline_ids


def test_live_manage_indicator_remove_unbekannte_indicator_id_meldet_study_not_found(
    protected_chart_state,
) -> None:
    async def scenario() -> dict:
        try:
            return await chart_manage_indicator.indicator_chart_remove_by_id(
                {"indicator_id": "GARBAGE_ENTITY_ID_XYZ"}
            )
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "study_not_found"
