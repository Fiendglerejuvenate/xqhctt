# free signals: https://194-242-56-10.sslip.io/m/gh
"""`data_get_indicator_values`, `indicator_chart_get_inputs` -- Locale-Falle, Blob-Filter,
Sichtbarkeits-Handling ohne echten Browser. Ob `plots()`/
`inputs()` in der echten Seite die gemessenen Formen liefern, beweist erst
`test_data_live_smoke.py`.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import data_studies


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(data_studies, "resolve_chart_client", fake_resolver)


# -- data_get_indicator_values --------------------------------------------------


def test_indicator_values_liefert_echte_zahlen_fuer_sichtbare_study(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "9MwEkq",
                        "visible": True,
                        "description": "Volatility Bands Inc",
                        "bar_time": 1784678400,
                        "plot_ids": ["plot_0", "plot_1"],
                        "plot_titles": ["Upper Band", None],
                        # Realistischer Rohwert (gemessen 22.07.2026) -- auf de_DE
                        # wuerde das gerenderte Data-Window "67.943,58" zeigen.
                        "values": [67943.57738582659, 1],
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.data_get_indicator_values({}))

    assert result["ok"] is True, result
    study = result["data"]["indicators"][0]
    assert study["values"] == [67943.57738582659, 1]
    assert isinstance(study["values"][0], float)  # echte Zahl, kein Anzeigestring
    assert result["data"]["count"] == 1


def test_indicator_values_reicht_plot_titles_laengengleich_durch(monkeypatch) -> None:
    """Der Klartextname je Plot kommt unveraendert durch -- samt `null` fuer den
    Plot ohne eigenen Namen (Faerbe-Plot vom Typ `colorer`, gemessen
    03.08.2026 am Relative Strength Index: `plot_5`/`plot_7`/`plot_10`).

    Geprueft wird die LAENGENGLEICHHEIT, nicht nur die Anwesenheit des Feldes:
    verrutscht sie, zeigt der Index auf den falschen Titel, und genau das
    waere schlimmer als gar kein Titel. Ob TradingView die Titel wirklich
    liefert, beweist erst `test_data_live_smoke.py`."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "fsih1n",
                        "visible": True,
                        "description": "Relative Strength Index",
                        "bar_time": 1785628800,
                        "plot_ids": ["plot_0", "plot_1", "plot_2"],
                        "plot_titles": ["RSI", None, "RSI-based MA"],
                        "values": [47.64998514045926, 2, 51.40184284438544],
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.data_get_indicator_values({}))

    study = result["data"]["indicators"][0]
    assert study["plot_titles"] == ["RSI", None, "RSI-based MA"]
    assert len(study["plot_titles"]) == len(study["plot_ids"]) == len(study["values"])
    # Zuordnung ueber den Index, nicht ueber die Reihenfolge geraten
    assert dict(zip(study["plot_titles"], study["values"]))["RSI"] == 47.64998514045926


def test_indicator_values_ausgeblendete_study_liefert_auch_keine_plot_titles(monkeypatch) -> None:
    """`visible:false` liefert eine leere `plots()`-Map -- dann gibt es weder
    Werte noch Titel. `plot_titles` darf hier nicht als leere Liste erscheinen,
    sonst behauptet die Antwort eine gemessene Namenslosigkeit."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "P2xWTi",
                        "visible": False,
                        "description": "Volatility Bands Strategy (UMA)",
                        "bar_time": None,
                        "plot_ids": None,
                        "plot_titles": None,
                        "values": None,
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.data_get_indicator_values({}))

    study = result["data"]["indicators"][0]
    assert study["plot_titles"] is None


def test_indicator_values_ausgeblendete_study_liefert_visible_false_statt_leerer_erfolgsliste(
    monkeypatch,
) -> None:
    client = ScriptedClient(
        [
            {
                "ok": True,
                "studies": [
                    {
                        "study_id": "P2xWTi",
                        "visible": False,
                        "description": "Volatility Bands Strategy (UMA)",
                        "bar_time": None,
                        "plot_ids": None,
                        "plot_titles": None,
                        "values": None,
                    }
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.data_get_indicator_values({}))

    assert result["ok"] is True, result
    study = result["data"]["indicators"][0]
    assert study["visible"] is False
    assert study["values"] is None  # nicht [] -- Zustand ist erklaert, nicht verschwiegen


def test_indicator_values_mit_study_id_ohne_treffer_meldet_study_not_found(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "studies": []}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.data_get_indicator_values({"indicator_id": "NOPE"}))

    assert result["ok"] is False
    assert result["status"] == "study_not_found"


def test_indicator_values_filtert_study_id_in_den_injizierten_ausdruck(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "studies": [{"study_id": "9MwEkq", "visible": True}]}])
    _patch_resolver(monkeypatch, client)

    asyncio.run(data_studies.data_get_indicator_values({"indicator_id": "9MwEkq"}))

    assert '"9MwEkq"' in client.expressions[0]


def test_indicator_values_lehnt_leeren_study_id_string_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei leerem study_id")

    monkeypatch.setattr(data_studies, "resolve_chart_client", fail_if_called)

    result = asyncio.run(data_studies.data_get_indicator_values({"indicator_id": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- indicator_chart_get_inputs: Auto-Auswahl --------------------------------------------


def test_indicator_get_ohne_study_id_waehlt_einzige_sichtbare_study_automatisch(monkeypatch) -> None:
    overview = {
        "ok": True,
        "studies": [
            {"study_id": "9MwEkq", "visible": True},
            {"study_id": "P2xWTi", "visible": False},
        ],
    }
    detail = {
        "ok": True,
        "study_id": "9MwEkq",
        "description": "Volatility Bands Inc",
        "visible": True,
        "inputs": {"pineId": "USER;abc", "pineVersion": "14.0"},
    }
    client = ScriptedClient([overview, detail])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.indicator_chart_get_inputs({}))

    assert result["ok"] is True, result
    assert result["data"]["indicator_id"] == "9MwEkq"
    assert result["data"]["description"] == "Volatility Bands Inc"
    assert "name" not in result["data"]  # Sweep-Befund: "name" wird nie geliefert


def test_indicator_get_ohne_study_id_und_mehreren_sichtbaren_meldet_ambiguous(monkeypatch) -> None:
    overview = {
        "ok": True,
        "studies": [
            {"study_id": "9MwEkq", "visible": True},
            {"study_id": "ESD$TV_DIVIDENDS", "visible": True},
        ],
    }
    client = ScriptedClient([overview])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.indicator_chart_get_inputs({}))

    assert result["ok"] is False
    assert result["status"] == "ambiguous_study"
    assert set(result["data"]["visible_indicator_ids"]) == {"9MwEkq", "ESD$TV_DIVIDENDS"}


def test_indicator_get_ohne_study_id_und_keiner_sichtbaren_meldet_no_visible_study(monkeypatch) -> None:
    overview = {"ok": True, "studies": [{"study_id": "9MwEkq", "visible": False}]}
    client = ScriptedClient([overview])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.indicator_chart_get_inputs({}))

    assert result["ok"] is False
    assert result["status"] == "no_visible_study"


def test_indicator_get_mit_expliziter_study_id_ueberspringt_die_auto_auswahl(monkeypatch) -> None:
    detail = {"ok": True, "study_id": "P2xWTi", "description": "Strategie", "visible": False, "inputs": {}}
    client = ScriptedClient([detail])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.indicator_chart_get_inputs({"indicator_id": "P2xWTi"}))

    assert result["ok"] is True, result
    assert len(client.expressions) == 1  # kein Overview-Aufruf noetig
    assert '"P2xWTi"' in client.expressions[0]


def test_indicator_get_study_not_found(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "study_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.indicator_chart_get_inputs({"indicator_id": "NOPE"}))

    assert result["ok"] is False
    assert result["status"] == "study_not_found"


def test_indicator_get_lehnt_leeren_study_id_string_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("kein Browserzugriff bei leerem study_id")

    monkeypatch.setattr(data_studies, "resolve_chart_client", fail_if_called)

    result = asyncio.run(data_studies.indicator_chart_get_inputs({"indicator_id": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Blob-Filter: generisch ueber JEDEN String > 500 Zeichen, nicht nur "text" ---


def test_filter_blob_strings_filtert_rohen_string_ueber_schwelle() -> None:
    blob = "x" * 501
    out = data_studies._filter_blob_strings({"text": blob})
    assert out["text"] == {"_filtered": True, "length": 501}


def test_filter_blob_strings_laesst_kurze_strings_unveraendert() -> None:
    out = data_studies._filter_blob_strings({"pineId": "USER;abc", "name": "kurz"})
    assert out == {"pineId": "USER;abc", "name": "kurz"}


def test_filter_blob_strings_filtert_generisch_auch_unbekannte_feldnamen() -> None:
    """Nicht nur der bekannte 'text'-Blob -- JEDER lange String, egal
    unter welchem Feldnamen (hier ein erfundener 'in_99')."""
    blob = "y" * 1000
    out = data_studies._filter_blob_strings({"in_99": blob})
    assert out["in_99"] == {"_filtered": True, "length": 1000}


def test_filter_blob_strings_filtert_auch_in_gewrappten_v_f_t_objekten() -> None:
    """Gemessen 22.07.2026: manche Studies liefern `inputs()` als
    `{v, f, t}`-gewrapptes Objekt statt eines rohen Werts."""
    blob = "z" * 600
    out = data_studies._filter_blob_strings({"in_5": {"v": blob, "f": True, "t": "text"}})
    assert out["in_5"]["v"] == {"_filtered": True, "length": 600}
    assert out["in_5"]["f"] is True
    assert out["in_5"]["t"] == "text"


def test_filter_blob_strings_string_genau_an_der_schwelle_bleibt_unveraendert() -> None:
    exact = "a" * 500
    out = data_studies._filter_blob_strings({"text": exact})
    assert out["text"] == exact  # 500 ist noch KEIN Blob, erst > 500


# -- raw_blobs: derselbe Input in beiden Zustaenden ---------------------------

_BLOB = "b" * 838  # Laenge des live gemessenen `text`-Inputs


def _indicator_detail_mit_blob() -> dict:
    return {
        "ok": True,
        "study_id": "AaNmDt",
        "description": "EMA Ribbon DWS",
        "visible": True,
        "inputs": {"text": _BLOB, "pineVersion": "5.0"},
    }


def test_indicator_get_ohne_raw_blobs_filtert_wie_bisher(monkeypatch) -> None:
    client = ScriptedClient([_indicator_detail_mit_blob()])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.indicator_chart_get_inputs({"indicator_id": "AaNmDt"}))

    assert result["ok"] is True, result
    assert result["data"]["inputs"]["text"] == {"_filtered": True, "length": 838}
    assert result["data"]["blobs_filtered"] is True


def test_indicator_get_mit_raw_blobs_liefert_den_vollstaendigen_string(monkeypatch) -> None:
    """Bitgleich, nicht 'ungefaehr gleich lang' -- und die Laenge deckt sich
    mit der `length`, die der gefilterte Zustand meldet."""
    client = ScriptedClient([_indicator_detail_mit_blob()])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        data_studies.indicator_chart_get_inputs({"indicator_id": "AaNmDt", "raw_blobs": True})
    )

    assert result["ok"] is True, result
    assert result["data"]["inputs"]["text"] == _BLOB
    assert len(result["data"]["inputs"]["text"]) == 838
    assert result["data"]["blobs_filtered"] is False


def test_indicator_values_filtert_gar_nicht_und_braucht_deshalb_keinen_schalter(monkeypatch) -> None:
    """Gegenprobe zur Annahme, der Blob-Filter greife auch hier: er wird in
    `data_get_indicator_values` nicht aufgerufen -- ein langer String kommt
    ungekuerzt durch. Wo nichts filtert, gibt es nichts zu schalten."""
    client = ScriptedClient(
        [{"ok": True, "studies": [{"study_id": "9MwEkq", "visible": True, "description": _BLOB}]}]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(data_studies.data_get_indicator_values({}))

    assert result["ok"] is True, result
    assert result["data"]["indicators"][0]["description"] == _BLOB


def test_indicator_get_raw_blobs_laesst_kurze_inputs_unveraendert(monkeypatch) -> None:
    """Der Schalter schaltet den Filter ab, er veraendert sonst nichts."""
    client = ScriptedClient([_indicator_detail_mit_blob()])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        data_studies.indicator_chart_get_inputs({"indicator_id": "AaNmDt", "raw_blobs": True})
    )

    assert result["data"]["inputs"]["pineVersion"] == "5.0"
