# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tv_draw_create_drawing` -- Namenspruefung (`type` gegen die Werkzeugliste),
Punktzahlpruefung, `points`-Parsing (JSON-String und bereits geparste Liste),
Kontraktform, Regel 1 (Erfolg wird zurueckgelesen, nicht behauptet) und der
Aufraeumzweig nach einem gemeldeten Fehlschlag -- alles ohne echten Browser.
Ob `createShape()`/`createMultipointShape()` in der echten Seite fuer alle 87
Werkzeuge greifen, beweist erst `tests/test_draw_write_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import draw_write
from tools.contract import has_contract_fields

EMPTY_LIST = {"ok": True, "shapes": []}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(draw_write, "resolve_chart_client", fake_resolver)


def _fail_if_resolved(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(draw_write, "resolve_chart_client", fail_if_called)


# -- Namenspruefung VOR jedem Chart-Zugriff ----------------------------------


def test_draw_shape_lehnt_unbekannten_typ_ohne_browserzugriff_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "kreis", "points": [{"price": 1.0, "time": 1.0}]}))

    assert has_contract_fields(result)
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_draw_shape_lehnt_menuenamen_statt_api_namen_ab(monkeypatch) -> None:
    """`LineToolTrendLine` ist der Menue-Name der Werkzeugleiste, nicht der
    API-Name -- muss ebenso abgelehnt werden wie ein frei erfundener Name."""
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(
        draw_write.draw_create_drawing({"type": "LineToolTrendLine", "points": [{"price": 1.0, "time": 1.0}, {"price": 2.0, "time": 2.0}]})
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- points-Parsing -----------------------------------------------------------


def test_draw_shape_verlangt_points(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "horizontal_line"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_draw_shape_lehnt_ungueltiges_json_in_points_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "horizontal_line", "points": "{nicht valide"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_draw_shape_lehnt_leeres_points_array_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "horizontal_line", "points": "[]"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_draw_shape_lehnt_punkt_ohne_price_oder_time_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "horizontal_line", "points": [{"price": 1.0}]}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_draw_shape_lehnt_nan_ab(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(
        draw_write.draw_create_drawing({"type": "horizontal_line", "points": [{"price": float("nan"), "time": 1.0}]})
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_draw_shape_akzeptiert_points_als_json_string(monkeypatch) -> None:
    """CLI und MCP liefern points als String -- direkte Python-Aufrufer
    (Tests) koennen dieselbe Struktur bereits geparst uebergeben. Beide Wege
    fuehren zum selben Ergebnis (Vorbild `indicator_settings._parse_inputs`)."""
    new_shape = {"id": "shape_neu", "type": "horizontal_line", "points": [{"price": 61234.56, "time": 1735689600}]}
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_neu"},
            {"ok": True, "shapes": [new_shape]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing({"type": "horizontal_line", "points": '[{"price": 61234.56, "time": 1735689600}]'})
    )

    assert result["ok"] is True, result
    assert result["data"]["shape"] == new_shape


# -- Punktzahlpruefung (fest UND beliebig) -----------------------------------


def test_draw_shape_lehnt_falsche_punktzahl_bei_festem_werkzeug_ab(monkeypatch) -> None:
    """head_and_shoulders verlangt genau 7 Punkte -- 12 sind ein
    Aufruferfehler, der den Browser nie erreicht (gemessen: die API legt bei
    dieser Punktzahl sonst eine verstuemmelte Zeichnung an)."""
    _fail_if_resolved(monkeypatch)

    points = [{"price": float(i), "time": float(i)} for i in range(12)]
    result = asyncio.run(draw_write.draw_create_drawing({"type": "head_and_shoulders", "points": points}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_draw_shape_akzeptiert_beliebige_punktzahl_bei_freihaendigem_werkzeug(monkeypatch) -> None:
    """polyline nimmt jede Punktzahl ab eins -- 12 Punkte duerfen die
    Punktzahlpruefung passieren (der eigentliche Browseraufruf ist hier
    Nebensache, geprueft wird nur, dass die Pruefung nicht ablehnt)."""
    points = [{"price": float(i), "time": float(i)} for i in range(12)]
    new_shape = {"id": "shape_poly", "type": "polyline", "points": points}
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_poly"},
            {"ok": True, "shapes": [new_shape]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "polyline", "points": points}))

    assert result["ok"] is True, result
    assert len(result["data"]["shape"]["points"]) == 12


# -- text bleibt Pflicht bei type=text ----------------------------------------


def test_draw_shape_verlangt_text_bei_typ_text(monkeypatch) -> None:
    _fail_if_resolved(monkeypatch)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "text", "points": [{"price": 1.0, "time": 1.0}]}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Erfolgspfad, einpunktig (createShape) -----------------------------------


def test_draw_shape_legt_horizontale_linie_an(monkeypatch) -> None:
    new_shape = {"id": "shape_neu", "type": "horizontal_line", "points": [{"price": 61234.56, "time": 1735689600}]}
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_neu"},
            {"ok": True, "shapes": [new_shape]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing({"type": "horizontal_line", "points": [{"price": 61234.56, "time": 1735689600}]})
    )

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    assert result["data"]["shape"] == new_shape
    assert result["data"]["before_count"] == 0
    assert result["data"]["after_count"] == 1
    assert result["side_effects"] == ["zeichnung_angelegt"]


def test_draw_shape_legt_text_an(monkeypatch) -> None:
    new_shape = {"id": "shape_text", "type": "text", "points": [{"price": 100.0, "time": 1000}]}
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_text"},
            {"ok": True, "shapes": [new_shape]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing({"type": "text", "points": [{"price": 100.0, "time": 1000}], "text": "Hallo"})
    )

    assert result["ok"] is True, result
    assert result["data"]["shape"] == new_shape


# -- Erfolgspfad, mehrpunktig (createMultipointShape) ------------------------


def test_draw_shape_legt_trendlinie_an(monkeypatch) -> None:
    new_shape = {
        "id": "shape_trend",
        "type": "trend_line",
        "points": [{"price": 60000.0, "time": 1000}, {"price": 62000.0, "time": 2000}],
    }
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_trend"},
            {"ok": True, "shapes": [new_shape]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing(
            {"type": "trend_line", "points": [{"price": 60000.0, "time": 1000}, {"price": 62000.0, "time": 2000}]}
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["shape"] == new_shape


def test_draw_shape_legt_siebenpunktiges_kopf_und_schultern_muster_an(monkeypatch) -> None:
    points = [{"price": float(i) * 1000, "time": float(i) * 100} for i in range(7)]
    new_shape = {"id": "shape_hns", "type": "head_and_shoulders", "points": points}
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_hns"},
            {"ok": True, "shapes": [new_shape]},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "head_and_shoulders", "points": points}))

    assert result["ok"] is True, result
    assert len(result["data"]["shape"]["points"]) == 7


# -- Regel 1: API meldet Erfolg, Liste unveraendert => ok:false --------------


def test_draw_shape_meldet_ok_false_wenn_liste_nach_angeblichem_erfolg_unveraendert_ist(
    monkeypatch,
) -> None:
    """Kern von Regel 1: die Promise loest erfolgreich auf (ok:true, sogar mit
    einer ID), aber die Zeichnungsliste zeigt keine neue Zeichnung -- das
    Tool meldet trotzdem ok:false, nie am Rueckgabewert der API entlang."""
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "geist_id"},
            EMPTY_LIST,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing({"type": "horizontal_line", "points": [{"price": 1.0, "time": 1.0}]})
    )

    assert result["ok"] is False
    assert result["status"] == "shape_not_created"
    assert result["data"]["before_count"] == result["data"]["after_count"] == 0


def test_draw_shape_meldet_js_ausnahme(monkeypatch) -> None:
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": False, "reason": "exception", "error": "Error: boom"},
            EMPTY_LIST,  # Aufraeumzweig: Zeichnungsliste nach dem Fehlschlag, keine Reste
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing({"type": "horizontal_line", "points": [{"price": 1.0, "time": 1.0}]})
    )

    assert result["ok"] is False
    assert result["status"] == "create_shape_failed"
    assert result["data"]["cleaned_up"] == []
    assert result["data"]["left_over"] == []


# -- Aufraeumzweig: Fehlschlag hinterlaesst trotzdem eine Zeichnung ----------


def test_draw_shape_raeumt_verstuemmelte_zeichnung_nach_fehlschlag_weg(monkeypatch) -> None:
    """Gemessener Fall: die API meldet einen Fehler, legt aber trotzdem eine
    Zeichnung an (verstuemmelt, mit weniger Punkten als verlangt). Der
    Aufraeumzweig muss sie entfernen -- die Zeichnungsliste ist danach wieder
    wie vorher."""
    before_ids_list = {"ok": True, "shapes": [{"id": "alt", "type": "trend_line", "points": []}]}
    leftover_shape = {"id": "muell", "type": "head_and_shoulders", "points": [{"price": 1, "time": 1}]}
    after_failure_list = {"ok": True, "shapes": [before_ids_list["shapes"][0], leftover_shape]}
    cleaned_list = {"ok": True, "shapes": [before_ids_list["shapes"][0]]}

    client = ScriptedClient(
        [
            before_ids_list,
            {"ok": False, "reason": "exception", "error": "Error: falsche Punktzahl"},
            after_failure_list,  # Aufraeumzweig: Liste nach dem Fehlschlag zeigt die Verstuemmelung
            {"ok": True},  # Rueckgabewert von removeEntity() -- wird nicht ausgewertet
            cleaned_list,  # Aufraeumzweig: Liste nach dem removeEntity()-Aufruf, wieder sauber
        ]
    )
    _patch_resolver(monkeypatch, client)

    points = [{"price": float(i), "time": float(i)} for i in range(7)]
    result = asyncio.run(draw_write.draw_create_drawing({"type": "head_and_shoulders", "points": points}))

    assert result["ok"] is False
    assert result["status"] == "create_shape_failed"
    assert result["data"]["cleaned_up"] == ["muell"]
    assert result["data"]["left_over"] == []
    # chart_draw_remove_one-Baustein wurde fuer genau die verstuemmelte ID aufgerufen
    assert any("muell" in expr for expr in client.expressions)


async def _no_sleep(_seconds: float) -> None:
    """Ersetzt `asyncio.sleep()` in der Gegenprobe -- der Test soll die
    Wartezeit zwischen den Aufraeumrunden nicht real abwarten."""
    return None


def test_draw_shape_meldet_verbleibenden_rest_wenn_entfernen_wirkungslos_bleibt(monkeypatch) -> None:
    """Gegenprobe: bleibt eine Zeichnung trotz Entfernversuchs liegen (z. B.
    weil removeEntity() ueber alle Runden hinweg wirkungslos ist), meldet der
    Aufraeumzweig sie als left_over statt Erfolg zu behaupten."""
    monkeypatch.setattr(draw_write.asyncio, "sleep", _no_sleep)
    leftover_shape = {"id": "hartnaeckig", "type": "gannbox", "points": []}
    after_failure_list = {"ok": True, "shapes": [leftover_shape]}
    still_there = {"ok": True, "shapes": [leftover_shape]}

    responses = [EMPTY_LIST, {"ok": False, "reason": "exception", "error": "boom"}, after_failure_list]
    # Je Runde ein removeEntity()-Rueckgabewert (nicht ausgewertet) + eine erneute Liste
    for _ in range(draw_write._CLEANUP_ROUNDS):
        responses.append({"ok": True})
        responses.append(still_there)
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(draw_write.draw_create_drawing({"type": "gannbox", "points": [{"price": 1.0, "time": 1.0}, {"price": 2.0, "time": 2.0}]}))

    assert result["ok"] is False
    assert result["data"]["left_over"] == ["hartnaeckig"]
    assert result["data"]["cleaned_up"] == []


# -- Geklemmte Zeitpunkte ----------------------------------------------------
# Befund vom 21.08.2026: liegt ein angeforderter Zeitpunkt ausserhalb der
# geladenen Bar-Reihe, zieht TradingView ihn still auf deren Rand. Gemessen
# kamen zwei um 800.000 s auseinanderliegende Punkte BEIDE mit demselben
# Zeitstempel zurueck -- die Zeichnung sass nicht dort, wo sie angefordert war,
# und das Ergebnis meldete ok:true ohne jede Warnung.
#
# Die Grenze zwischen "gewollt gerundet" und "geklemmt" ist eine Bar-Breite:
# das Einrasten auf einen vorhandenen Balken ist normal und darf nicht
# beanstandet werden.

_CHART_STATE_60 = {"ok": True, "symbol": "BINANCE:BTCUSDT", "resolution": "60", "studies": []}


def test_draw_shape_meldet_geklemmte_zeitpunkte_und_entfernt_die_zeichnung(monkeypatch) -> None:
    """Beide Punkte kommen auf demselben Zeitstempel zurueck, obwohl sie weit
    auseinander angefordert wurden -- kein Erfolg, und die Zeichnung bleibt
    nicht an der falschen Stelle liegen."""
    geklemmt = {
        "id": "shape_geklemmt",
        "type": "trend_line",
        "points": [{"price": 100000.0, "time": 1786240800}, {"price": 110000.0, "time": 1786240800}],
    }
    client = ScriptedClient(
        [
            EMPTY_LIST,  # vorher
            {"ok": True, "id": "shape_geklemmt"},  # createMultipointShape
            {"ok": True, "shapes": [geklemmt]},  # nachher
            _CHART_STATE_60,  # read_chart_state -- Aufloesung fuer die Toleranz
            {"ok": True, "shapes": [geklemmt]},  # Aufraeumen: Liste lesen
            {"ok": True},  # removeEntity
            EMPTY_LIST,  # Aufraeumen: Endzustand, nichts mehr uebrig
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing(
            {
                "type": "trend_line",
                "points": [{"price": 100000.0, "time": 1749100000}, {"price": 110000.0, "time": 1749900000}],
            }
        )
    )

    assert result["ok"] is False, result
    assert result["status"] == "points_out_of_range"
    assert has_contract_fields(result)
    assert len(result["data"]["clamped_points"]) == 2
    assert result["data"]["clamped_points"][0]["requested_time"] == 1749100000
    assert result["data"]["clamped_points"][0]["actual_time"] == 1786240800
    assert result["data"]["removed_again"] is True
    assert result["warnings"], "ein geklemmter Punkt muss benannt werden"
    assert result["side_effects"] == [], "eine wieder entfernte Zeichnung ist keine Nebenwirkung"


def test_draw_shape_nimmt_das_einrasten_auf_den_naechsten_balken_hin(monkeypatch) -> None:
    """Gegenprobe: 2400 s Abweichung bei 60-Minuten-Balken (3600 s) ist das
    normale Einrasten auf den naechsten Balken -- ok:true, keine Warnung, keine
    Entfernung. Ohne diese Gegenprobe wuerde eine zu enge Toleranz jede
    korrekte Zeichnung wieder abraeumen."""
    gerundet = {
        "id": "shape_gerundet",
        "type": "trend_line",
        "points": [{"price": 76000.0, "time": 1785297600}, {"price": 79000.0, "time": 1786197600}],
    }
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_gerundet"},
            {"ok": True, "shapes": [gerundet]},
            _CHART_STATE_60,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing(
            {
                "type": "trend_line",
                "points": [{"price": 76000.0, "time": 1785300000}, {"price": 79000.0, "time": 1786200000}],
            }
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["shape"] == gerundet
    assert result["side_effects"] == ["zeichnung_angelegt"]


def test_draw_shape_beanstandet_nichts_wenn_die_aufloesung_unlesbar_ist(monkeypatch) -> None:
    """Ohne Toleranzmass waere jede Beanstandung geraten -- und eine falsche
    Beanstandung entfernte eine korrekte Zeichnung des Nutzers. Im Zweifel
    wird deshalb NICHT beanstandet."""
    abweichend = {
        "id": "shape_x",
        "type": "trend_line",
        "points": [{"price": 100000.0, "time": 1786240800}, {"price": 110000.0, "time": 1786240800}],
    }
    client = ScriptedClient(
        [
            EMPTY_LIST,
            {"ok": True, "id": "shape_x"},
            {"ok": True, "shapes": [abweichend]},
            {"ok": False},  # read_chart_state nicht lesbar
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        draw_write.draw_create_drawing(
            {
                "type": "trend_line",
                "points": [{"price": 100000.0, "time": 1749100000}, {"price": 110000.0, "time": 1749900000}],
            }
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["shape"] == abweichend
