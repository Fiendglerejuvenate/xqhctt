"""Feldauswahl (`fields`): die fuenf Formen und die drei Fehlerfaelle -- ueber
BEIDE Huellen.

Der Mechanismus sitzt in `tools/field_selection.py` und wird an genau einer
Stelle angewendet (`registry_adapters._invoke_tool()`). Geprueft wird deshalb
nicht die Funktion allein, sondern der Weg, den ein Aufruf im Betrieb nimmt:
einmal ueber `dispatch_cli()`, einmal ueber den FastMCP-Server. Weichen die
beiden voneinander ab, traegt eine Huelle eigene Logik -- genau das soll hier
auffallen.

Die Fixture-Tools leben in einer eigenen, isolierten Registry (dieselbe
Trennung wie in `test_registry_adapters.py`), damit die echte `REGISTRY`
unberuehrt bleibt. Der zweite Teil prueft das echte `tv_layout_list` gegen
einen Client-Skript-Ersatz -- ohne Browser.
"""

from __future__ import annotations

import argparse
import asyncio
import json

import pytest
from conftest import ScriptedClient
from mcp.server.fastmcp import FastMCP

from tools import layout_manage
from tools.contract import build_result
from tools.field_selection import DIAGNOSTIC, Field, FieldSpec
from tools.registry import SmokeCall, ToolSpec, tool
from tools.registry_adapters import build_cli_parser, dispatch_cli, register_mcp_tools

FIELD_REGISTRY: dict[str, ToolSpec] = {}

ITEMS = [
    {"id": 1, "name": "eins", "note": "erste Notiz"},
    {"id": 2, "name": "zwei", "note": "zweite Notiz"},
]
WAIT = {"attempts": 3, "seconds": 0.9}

#: Zaehlt die tatsaechlichen Tool-Ausfuehrungen -- fuer den Nachweis, dass ein
#: unbekannter Feldname auffaellt, BEVOR das Tool ueberhaupt laeuft.
AUFRUFE: list[str] = []


@tool(
    name="fixture_fields",
    description="Liefert eine Liste, eine Zahl und ein Diagnosefeld",
    side_effects="keine",
    smoke=SmokeCall(params={}),
    returns="items, count, wait",
    fields=FieldSpec(
        fields=(
            Field("id", standard=True, in_list="items"),
            Field("name", standard=True, in_list="items"),
            Field("note", in_list="items"),
            Field("count", standard=True),
            Field("wait", kind=DIAGNOSTIC),
        )
    ),
    registry=FIELD_REGISTRY,
)
async def _fields_tool(overrides=None):
    AUFRUFE.append("fixture_fields")
    return build_result(True, "ok", data={"items": ITEMS, "count": len(ITEMS), "wait": WAIT})


@tool(
    name="fixture_fields_ohne_diagnose",
    description="Hat ueberhaupt kein Diagnosefeld",
    side_effects="keine",
    smoke=SmokeCall(params={}),
    returns="items, count",
    fields=FieldSpec(
        fields=(
            Field("id", standard=True, in_list="items"),
            Field("note", in_list="items"),
            Field("count", standard=True),
        )
    ),
    registry=FIELD_REGISTRY,
)
async def _fields_ohne_diagnose_tool(overrides=None):
    AUFRUFE.append("fixture_fields_ohne_diagnose")
    return build_result(True, "ok", data={"items": ITEMS, "count": len(ITEMS)})


@tool(
    name="fixture_fields_fehler",
    description="Scheitert immer -- und traegt dabei Fachdaten und detail",
    side_effects="keine",
    smoke=SmokeCall(params={}),
    returns="detail, count",
    fields=FieldSpec(
        fields=(
            Field("id", standard=True, in_list="items"),
            Field("count", standard=True),
            Field("detail"),
        )
    ),
    registry=FIELD_REGISTRY,
)
async def _fields_fehler_tool(overrides=None):
    AUFRUFE.append("fixture_fields_fehler")
    return build_result(
        False, "kaputt", data={"detail": "so nicht", "count": 0, "items": ITEMS, "extra": 42}
    )


@tool(
    name="fixture_ohne_feldauswahl",
    description="Kennt keine Feldauswahl und liefert deshalb immer alles",
    side_effects="keine",
    smoke=SmokeCall(params={}),
    returns="items",
    registry=FIELD_REGISTRY,
)
async def _ohne_feldauswahl_tool(overrides=None):
    AUFRUFE.append("fixture_ohne_feldauswahl")
    return build_result(True, "ok", data={"items": ITEMS})


@pytest.fixture(autouse=True)
def _leere_aufrufliste():
    AUFRUFE.clear()
    yield
    AUFRUFE.clear()


@pytest.fixture
def cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("fixture-cli", "Testparser", registry=FIELD_REGISTRY)


@pytest.fixture
def mcp_server_instance() -> FastMCP:
    server = FastMCP("fixture-mcp")
    register_mcp_tools(server, registry=FIELD_REGISTRY)
    return server


def _mcp_result(server: FastMCP, name: str, arguments: dict) -> dict:
    blocks = asyncio.run(server.call_tool(name, arguments))
    return json.loads(blocks[0].text)


def _ueber_beide_huellen(cli_parser, mcp_server_instance, name: str, fields) -> dict:
    """Ruft dasselbe Tool ueber CLI und MCP auf und gibt das Ergebnis zurueck --
    nachdem geprueft ist, dass beide Wege zeichengleich dasselbe liefern."""
    argv = [name]
    if fields is not None:
        argv += ["--fields", *fields]
    args = cli_parser.parse_args(argv)
    ueber_cli = asyncio.run(dispatch_cli(name, args, registry=FIELD_REGISTRY))
    ueber_mcp = _mcp_result(mcp_server_instance, name, {} if fields is None else {"fields": fields})
    assert ueber_cli == ueber_mcp, "CLI und MCP liefern Unterschiedliches -- eine Huelle rechnet selbst"
    return ueber_cli


# -- Die fuenf Formen --------------------------------------------------------


def test_form_1_ohne_angabe_liefert_das_standard_set(cli_parser, mcp_server_instance) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", None)

    assert ergebnis["ok"] is True
    assert ergebnis["data"] == {
        "items": [{"id": 1, "name": "eins"}, {"id": 2, "name": "zwei"}],
        "count": 2,
    }


def test_form_2_plus_feld_liefert_standard_set_plus_dieses_feld(
    cli_parser, mcp_server_instance
) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", ["+note"])

    assert ergebnis["data"] == {
        "items": [
            {"id": 1, "name": "eins", "note": "erste Notiz"},
            {"id": 2, "name": "zwei", "note": "zweite Notiz"},
        ],
        "count": 2,
    }
    assert "wait" not in ergebnis["data"]


def test_form_3_plus_diagnose_liefert_standard_set_plus_diagnosefelder(
    cli_parser, mcp_server_instance
) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", ["+diagnose"])

    assert ergebnis["data"] == {
        "items": [{"id": 1, "name": "eins"}, {"id": 2, "name": "zwei"}],
        "count": 2,
        "wait": WAIT,
    }
    assert ergebnis["warnings"] == []


def test_form_4_explizite_liste_liefert_genau_diese_felder(
    cli_parser, mcp_server_instance
) -> None:
    ergebnis = _ueber_beide_huellen(
        cli_parser, mcp_server_instance, "fixture_fields", ["id", "note"]
    )

    assert ergebnis["data"] == {
        "items": [{"id": 1, "note": "erste Notiz"}, {"id": 2, "note": "zweite Notiz"}]
    }
    assert "count" not in ergebnis["data"], "eine explizite Liste liefert GENAU die genannten Felder"


def test_form_5_alles_liefert_die_rueckgabe_unveraendert(cli_parser, mcp_server_instance) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", ["alles"])

    assert ergebnis["data"] == {"items": ITEMS, "count": 2, "wait": WAIT}


def test_reihenfolge_der_angabe_aendert_die_rueckgabe_nicht(
    cli_parser, mcp_server_instance
) -> None:
    """Gleiche Auswahl, andere Schreibreihenfolge -- gleiche Rueckgabe. Sonst
    haenge die Form der Antwort daran, wie der Aufrufer tippt."""
    vorwaerts = _ueber_beide_huellen(
        cli_parser, mcp_server_instance, "fixture_fields", ["id", "note"]
    )
    rueckwaerts = _ueber_beide_huellen(
        cli_parser, mcp_server_instance, "fixture_fields", ["note", "id"]
    )
    assert vorwaerts == rueckwaerts


# -- Die Fehlerfaelle --------------------------------------------------------


def test_unbekanntes_feld_ist_ok_false_und_ruft_das_tool_gar_nicht_erst_auf(
    cli_parser, mcp_server_instance
) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", ["notiz"])

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "unknown_field"
    assert "notiz" in ergebnis["data"]["detail"]
    assert ergebnis["data"]["known_fields"] == ["id", "name", "note", "count", "wait"]
    assert AUFRUFE == [], "ein Tippfehler im Feldnamen darf den Chart nicht anfassen"


def test_unbekanntes_feld_auch_in_additiver_form(cli_parser, mcp_server_instance) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", ["+notiz"])

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "unknown_field"


def test_mischform_aus_additiv_und_explizit_ist_ok_false_mit_eigenem_grund(
    cli_parser, mcp_server_instance
) -> None:
    ergebnis = _ueber_beide_huellen(
        cli_parser, mcp_server_instance, "fixture_fields", ["+note", "id"]
    )

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "fields_mixed_form"
    assert ergebnis["data"]["additive"] == ["+note"]
    assert ergebnis["data"]["explicit"] == ["id"]
    assert AUFRUFE == []


def test_alles_in_gesellschaft_ist_ebenfalls_eine_mischform(
    cli_parser, mcp_server_instance
) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", ["alles", "id"])

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "fields_mixed_form"


def test_plus_diagnose_ohne_diagnosefelder_liefert_standard_set_und_sagt_es(
    cli_parser, mcp_server_instance
) -> None:
    ergebnis = _ueber_beide_huellen(
        cli_parser, mcp_server_instance, "fixture_fields_ohne_diagnose", ["+diagnose"]
    )

    assert ergebnis["ok"] is True, "kein Fehlschlag -- das Tool hat schlicht nichts zu diagnostizieren"
    assert ergebnis["data"] == {"items": [{"id": 1}, {"id": 2}], "count": 2}
    assert len(ergebnis["warnings"]) == 1
    assert "keine Diagnosefelder" in ergebnis["warnings"][0]


def test_fehlerantwort_traegt_ihre_felder_unabhaengig_von_fields(
    cli_parser, mcp_server_instance
) -> None:
    """Wer einen Fehlschlag vor sich hat, will alles sehen -- auch Felder, die
    in keiner `FieldSpec` stehen (`extra`)."""
    ergebnis = _ueber_beide_huellen(
        cli_parser, mcp_server_instance, "fixture_fields_fehler", ["count"]
    )

    assert ergebnis["ok"] is False
    assert ergebnis["data"] == {"detail": "so nicht", "count": 0, "items": ITEMS, "extra": 42}


def test_count_bleibt_bei_abgewaehlter_liste(cli_parser, mcp_server_instance) -> None:
    """`count` beantwortet "wie viele" unabhaengig von den Eintraegen -- die
    Liste faellt weg, die Zahl bleibt."""
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_fields", ["count"])

    assert ergebnis["data"] == {"count": 2}
    assert "items" not in ergebnis["data"]


# -- Der Parameter selbst ----------------------------------------------------


def test_fields_gibt_es_nur_bei_tools_mit_feldauswahl(cli_parser, mcp_server_instance) -> None:
    mit = cli_parser.parse_args(["fixture_fields", "--fields", "+note"])
    assert mit.fields == ["+note"]

    with pytest.raises(SystemExit):
        cli_parser.parse_args(["fixture_ohne_feldauswahl", "--fields", "id"])

    schemata = {
        werkzeug.name: werkzeug.inputSchema
        for werkzeug in asyncio.run(mcp_server_instance.list_tools())
    }
    assert "fields" in schemata["fixture_fields"]["properties"]
    assert "fields" not in schemata["fixture_ohne_feldauswahl"]["properties"]


def test_tool_ohne_feldauswahl_liefert_weiterhin_alles(cli_parser, mcp_server_instance) -> None:
    ergebnis = _ueber_beide_huellen(cli_parser, mcp_server_instance, "fixture_ohne_feldauswahl", None)

    assert ergebnis["data"] == {"items": ITEMS}


# -- Das echte tv_layout_list ------------------------------------------------

LAYOUTS = [
    {
        "id": 1,
        "name": "Testlayout",
        "url": "aBcDeFgH",
        "resolution": "1D",
        "favorite": True,
        "modified": "2026-08-01",
    },
    {
        "id": 2,
        "name": "zweites Testlayout",
        "url": "qRsTuVwX",
        "resolution": "60",
        "favorite": False,
        "modified": "2026-08-02",
    },
]


@pytest.fixture
def echter_cli_parser() -> argparse.ArgumentParser:
    return build_cli_parser("tv-cdp", "echte Registry")


def _layout_list_ueber_cli(monkeypatch, parser, fields) -> dict:
    client = ScriptedClient([{"ok": True, "layouts": LAYOUTS}])

    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(layout_manage, "resolve_chart_client", fake_resolver)
    argv = ["tv_layout_list"]
    if fields is not None:
        argv += ["--fields", *fields]
    return asyncio.run(dispatch_cli("tv_layout_list", parser.parse_args(argv)))


def test_layout_list_ohne_angabe_liefert_id_name_url_und_count(
    monkeypatch, echter_cli_parser
) -> None:
    ergebnis = _layout_list_ueber_cli(monkeypatch, echter_cli_parser, None)

    assert ergebnis["data"] == {
        "layouts": [
            {"id": 1, "name": "Testlayout", "url": "aBcDeFgH"},
            {"id": 2, "name": "zweites Testlayout", "url": "qRsTuVwX"},
        ],
        "count": 2,
    }


def test_layout_list_mit_alles_liefert_dasselbe_wie_der_direkte_aufruf(
    monkeypatch, echter_cli_parser
) -> None:
    """`alles` darf nichts wegnehmen: gegen den ungefilterten Tool-Aufruf
    gehalten, nicht gegen eine im Test nachgebaute Erwartung."""
    direkt_client = ScriptedClient([{"ok": True, "layouts": LAYOUTS}])

    async def fake_resolver(overrides, *, config=None):
        return direkt_client, config, None

    monkeypatch.setattr(layout_manage, "resolve_chart_client", fake_resolver)
    direkt = asyncio.run(layout_manage.layout_list({}))

    ueber_huelle = _layout_list_ueber_cli(monkeypatch, echter_cli_parser, ["alles"])

    assert ueber_huelle == direkt


def test_layout_list_mit_plus_modified(monkeypatch, echter_cli_parser) -> None:
    ergebnis = _layout_list_ueber_cli(monkeypatch, echter_cli_parser, ["+modified"])

    assert ergebnis["data"]["layouts"][0] == {
        "id": 1,
        "name": "Testlayout",
        "url": "aBcDeFgH",
        "modified": "2026-08-01",
    }
    assert ergebnis["data"]["count"] == 2


def test_layout_list_hat_keine_diagnosefelder(monkeypatch, echter_cli_parser) -> None:
    """Alle sechs Angaben je Anordnung beschreiben den Gegenstand, nicht den
    Vorgang -- `+diagnose` liefert deshalb das Standard-Set und sagt es."""
    ergebnis = _layout_list_ueber_cli(monkeypatch, echter_cli_parser, ["+diagnose"])

    assert ergebnis["ok"] is True
    assert ergebnis["data"]["layouts"][0] == {"id": 1, "name": "Testlayout", "url": "aBcDeFgH"}
    assert len(ergebnis["warnings"]) == 1
    assert "keine Diagnosefelder" in ergebnis["warnings"][0]


def test_layout_list_mit_unbekanntem_feld_fasst_den_chart_nicht_an(
    monkeypatch, echter_cli_parser
) -> None:
    def _darf_nicht_laufen(*_args, **_kwargs):
        raise AssertionError("resolve_chart_client haette nicht laufen duerfen")

    monkeypatch.setattr(layout_manage, "resolve_chart_client", _darf_nicht_laufen)
    args = echter_cli_parser.parse_args(["tv_layout_list", "--fields", "symbol"])
    ergebnis = asyncio.run(dispatch_cli("tv_layout_list", args))

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "unknown_field"
    assert "symbol" in ergebnis["data"]["detail"]
