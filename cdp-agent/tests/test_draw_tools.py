# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_draw_list_available_tools` -- reine Datenausgabe, kein Chart-Zugriff. Prueft
Kontraktform, den Gruppenfilter (ohne Angabe nur die sechs
Gruppennamen mit Anzahl, mit group deren Werkzeuge, group='alles' die
vollstaendige Tabelle, unbekannte Gruppe ok:false), und dass `alles` unveraendert
`draw_tools_table.DRAW_TOOLS` entspricht (keine zweite Liste)."""

from __future__ import annotations

import asyncio

from tools import draw_read, draw_write
from tools.contract import has_contract_fields
from tools.draw_tools_table import DRAW_TOOLS

_GROUP_ORDER = tuple(dict.fromkeys(entry.group for entry in DRAW_TOOLS))


# -- ohne Angabe: nur die sechs Gruppennamen mit Anzahl -----------------------


def test_draw_tools_ohne_group_liefert_nur_die_sechs_gruppen() -> None:
    result = asyncio.run(draw_read.draw_list_available_tools({}))

    assert has_contract_fields(result)
    assert result["ok"] is True
    assert result["status"] == "ok"
    groups = result["data"]["groups"]
    assert len(groups) == 6
    assert set(groups[0].keys()) == {"group", "count"}
    assert "tools" not in result["data"]


def test_draw_tools_gruppen_summe_ergibt_87() -> None:
    result = asyncio.run(draw_read.draw_list_available_tools({}))

    groups = result["data"]["groups"]
    assert sum(entry["count"] for entry in groups) == 87
    assert {entry["group"] for entry in groups} == set(_GROUP_ORDER)


# -- mit einer bekannten Gruppe: deren Werkzeuge ------------------------------


def test_draw_tools_mit_gruppe_gann_und_fibonacci_liefert_15_eintraege() -> None:
    result = asyncio.run(draw_read.draw_list_available_tools({"group": "Gann und Fibonacci"}))

    assert result["ok"] is True
    assert result["data"]["count"] == 15
    assert len(result["data"]["tools"]) == 15
    assert all(entry["group"] == "Gann und Fibonacci" for entry in result["data"]["tools"])


def test_draw_tools_mit_gruppe_traegt_group_label_type_punkte() -> None:
    result = asyncio.run(draw_read.draw_list_available_tools({"group": "Muster"}))

    for entry in result["data"]["tools"]:
        assert set(entry.keys()) == {"group", "label", "type", "points"}


# -- unbekannte Gruppe: ok:false, nennt die sechs gueltigen Namen -------------


def test_draw_tools_unbekannte_gruppe_meldet_ok_false_mit_gueltigen_namen() -> None:
    result = asyncio.run(draw_read.draw_list_available_tools({"group": "Nicht-Existent"}))

    assert result["ok"] is False
    assert result["status"] == "unknown_group"
    detail = result["data"]["detail"]
    # Jeder Name steht einzeln in Anfuehrungszeichen -- sonst verschluckt sich
    # der Name "Linien, Kanaele, Pitchforks" selbst im Komma-Aufzaehlung und
    # liest sich wie mehrere Namen statt einem.
    for name in _GROUP_ORDER:
        assert repr(name) in detail
    assert result["data"]["known_groups"] == list(_GROUP_ORDER)


# -- group='alles': unveraendert die vollstaendige Tabelle --------------------


def test_draw_tools_alles_liefert_alle_87_werkzeuge() -> None:
    result = asyncio.run(draw_read.draw_list_available_tools({"group": "alles"}))

    assert result["ok"] is True
    assert result["data"]["count"] == 87
    assert len(result["data"]["tools"]) == 87


def test_draw_tools_alles_liest_dieselbe_quelle_wie_draw_shape() -> None:
    """`tv_draw_list_available_tools` gibt DRAW_TOOLS bei group='alles' unveraendert
    aus -- keine zweite Liste, die aus dem Takt geraten koennte."""
    result = asyncio.run(draw_read.draw_list_available_tools({"group": "alles"}))

    expected = [
        {"group": t.group, "label": t.label, "type": t.type, "points": t.points} for t in DRAW_TOOLS
    ]
    assert result["data"]["tools"] == expected


def test_draw_tools_alles_enthaelt_bekannte_werkzeuge_mit_erwarteter_punktzahl() -> None:
    result = asyncio.run(draw_read.draw_list_available_tools({"group": "alles"}))
    by_type = {entry["type"]: entry for entry in result["data"]["tools"]}

    assert by_type["horizontal_line"]["points"] == 1
    assert by_type["trend_line"]["points"] == 2
    assert by_type["pitchfork"]["points"] == 3
    assert by_type["abcd_pattern"]["points"] == 4
    assert by_type["xabcd_pattern"]["points"] == 5
    assert by_type["elliott_impulse_wave"]["points"] == 6
    assert by_type["head_and_shoulders"]["points"] == 7
    assert by_type["polyline"]["points"] == "beliebig"
    assert by_type["path"]["points"] == "beliebig"
    assert by_type["brush"]["points"] == "beliebig"
    assert by_type["highlighter"]["points"] == "beliebig"
    assert by_type["ghost_feed"]["points"] == "beliebig"
    # Gegenlaeufige Schiff-Pitchfork-Namen (Notiz in projekt.md) -- wer sie
    # "korrigiert", baut den gemessenen Fehler wieder ein.
    assert "schiff_pitchfork_modified" in by_type
    assert "schiff_pitchfork" in by_type


# -- tv_draw_create_drawing prueft type unveraendert gegen DRAW_TOOLS_BY_TYPE --


def test_draw_create_drawing_prueft_type_weiterhin_gegen_draw_tools_by_type() -> None:
    """Der Gruppenfilter aendert nichts an `DRAW_TOOLS`/`DRAW_TOOLS_BY_TYPE` selbst --
    `tv_draw_create_drawing` lehnt einen unbekannten `type` weiterhin ohne
    Browserzugriff ab."""
    result = asyncio.run(
        draw_write.draw_create_drawing(
            {"type": "kreis", "points": [{"price": 1.0, "time": 1.0}]}
        )
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
