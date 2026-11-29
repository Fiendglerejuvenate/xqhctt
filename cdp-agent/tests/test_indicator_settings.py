# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`indicator_chart_set_inputs`, `indicator_chart_set_visibility` -- Sanitisierung,
Kontraktform, Vorher/Nachher-Diff ohne echten Browser. Ob
`setInputValues()`/`setVisible()` in der echten Seite greifen, beweist erst
`test_indicator_live_smoke.py`.
"""

from __future__ import annotations

import asyncio
import json

from conftest import ScriptedClient

from tools import indicator_settings

BEFORE_STATE = {
    "ok": True,
    "symbol": "BINANCE:BTCUSDT",
    "resolution": "1D",
    "chart_type": 9,
    "studies": [
        {"id": "9MwEkq", "name": "Volatility Bands Inc", "visible": True},
        {"id": "H5RY4V", "name": "Order Blocks", "visible": False},
    ],
    "bar_count": 784,
    "symbol_resolved": True,
}


# Befund vom 20.08.2026: `indicator_chart_set_inputs` liest die
# Schluessel des Roh-Input-Objekts VOR und NACH dem Setzen, um zu belegen, dass
# die Studie noch vollstaendig ist. Jeder Durchlauf hat deshalb zwei zusaetzliche
# Antworten -- eine vor dem Setz-Aufruf, eine nach dem Nachher-Chartzustand.
KEYS_EINGEBAUT = {"ok": True, "keys": ["length", "source"], "is_pine": False}
KEYS_PINE = {"ok": True, "keys": ["text", "pineId", "pineVersion", "in_0", "in_35"], "is_pine": True}
# Der Schadensfall: das Roh-Objekt steht danach leer da.
KEYS_LEER = {"ok": True, "keys": [], "is_pine": False}


# Laufzeit-Status nach dem Setzen (`pine_runtime_errors_get.js`): Schluessel
# `studies`, je Eintrag `status.type` -- 2 heisst normal, 3 heisst
# Laufzeitfehler. Der Poll bricht ab, sobald ein Fehler steht; ohne Fehler
# laeuft er das volle Fenster, deshalb die Vervielfachung in den Mocks.
RUNTIME_OK = {"ok": True, "studies": [{"study_id": "9MwEkq", "description": "x", "visible": True, "status": {"type": 2}}]}
RUNTIME_FEHLER = {
    "ok": True,
    "studies": [
        {
            "study_id": "9MwEkq",
            "description": "x",
            "visible": True,
            "status": {"type": 3, "errorDescription": {"error": "Internal server study error", "ctx": {"code": "internal"}}},
        }
    ],
}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(indicator_settings, "resolve_chart_client", fake_resolver)


# -- indicator_chart_set_inputs --------------------------------------------------------


def test_set_inputs_wendet_numerischen_und_auswahl_input_an_und_liest_zurueck(monkeypatch) -> None:
    client = ScriptedClient(
        [
            BEFORE_STATE,  # vorher: indicator_id vorhanden?
            KEYS_EINGEBAUT,  # Roh-Input-Schluessel vor dem Setzen
            RUNTIME_OK,  # Laufzeit-Zustand vor dem Setzen
            {"ok": True, "applied": {"length": 21, "source": "hl2"}, "unknown": [], "confirmed": {"length": 21, "source": "hl2"}},
            BEFORE_STATE,  # nachher: Studien-Liste unveraendert
            KEYS_EINGEBAUT,  # unveraendert -> nichts verloren
            RUNTIME_OK,  # Laufzeit-Poll: kein Fehler
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs(
            {"indicator_id": "9MwEkq", "inputs": json.dumps({"length": 21, "source": "hl2"})}
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["confirmed"] == {"length": 21, "source": "hl2"}
    assert result["data"]["unknown_inputs"] == []
    assert result["data"]["studies_unchanged"] is True
    # False, nicht None: der Laufzeit-Poll hat wirklich gelesen. Stuende hier
    # None, waere er still in seinen Abbruchzweig gefallen und der Test gruen,
    # ohne etwas zu bewachen.
    assert result["data"]["runtime_error_seen"] is False
    assert result["side_effects"] == ["inputs_geaendert"]
    # Die Zahl geht als reines JS-Zahlenliteral in den Ausdruck (kein Anfuehrungszeichen).
    # Index 3, nicht 1: davor liegen Chartzustand, Schluessel-Lesung und der
    # Blick auf den Laufzeit-Zustand -- alle drei vor dem Setzen.
    set_expression = client.expressions[3]
    assert '"length": 21.0' in set_expression or '"length":21.0' in set_expression


def test_set_inputs_akzeptiert_dict_direkt_ohne_json_string(monkeypatch) -> None:
    client = ScriptedClient(
        [
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,
            {"ok": True, "applied": {"length": 9}, "unknown": [], "confirmed": {"length": 9}},
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"length": 9}})
    )

    assert result["ok"] is True, result


def test_set_inputs_meldet_unbekannte_input_ids(monkeypatch) -> None:
    client = ScriptedClient(
        [
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,
            {"ok": True, "applied": {}, "unknown": ["nicht_vorhanden"], "confirmed": {}},
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"nicht_vorhanden": 1}})
    )

    assert result["ok"] is True, result
    assert result["data"]["unknown_inputs"] == ["nicht_vorhanden"]
    assert result["data"]["applied"] == {}


def test_set_inputs_meldet_verlorene_input_felder_als_fehlschlag(monkeypatch) -> None:
    """Regressionswaechter zum Befund vom 20.08.2026.

    Gemessen an der Pine-Studie `trend_viewer_001_inc_1` (37 Inputs): nach
    `tv_indicator_chart_set_inputs --inputs '{"in_35": true}'` stand das
    Roh-Input-Objekt LEER da, die Studie meldete "Can't parse pine" und war nur
    durch Entfernen und Neuauflegen zu retten -- das Tool meldete dabei
    `ok:true` mit `inputs_geaendert`.

    Der fruehere Nachweis konnte das nicht sehen: `studies_unchanged`
    vergleicht Study-IDs (unveraendert) und `confirmed` liest ueber dieselbe
    `getInputValues()` zurueck, in der der neue Wert wirklich steht. Genau
    diese Antwortfolge liegt hier im Mock -- beide alten Pruefungen gruen,
    Roh-Objekt leer."""
    client = ScriptedClient(
        [
            BEFORE_STATE,
            KEYS_PINE,  # vorher: text/pineId/pineVersion + Inputs
            RUNTIME_OK,
            {"ok": True, "applied": {"in_35": True}, "unknown": [], "confirmed": {"in_35": True}},
            BEFORE_STATE,  # Study-IDs unveraendert -- der alte Nachweis bliebe gruen
            KEYS_LEER,  # nachher: alles weg
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"in_35": True}})
    )

    assert result["ok"] is False, result
    assert result["status"] == "study_inputs_lost"
    assert result["data"]["lost_input_keys"] == ["in_0", "in_35", "pineId", "pineVersion", "text"]
    assert result["data"]["is_pine"] is True
    # Das Setzen selbst hat gegriffen -- der Wert steht da, die Studie ist
    # trotzdem kaputt. Beides gehoert ins Ergebnis.
    assert result["data"]["confirmed"] == {"in_35": True}
    assert result["data"]["studies_unchanged"] is True
    # Der Reparaturweg gehoert in die Warnung, sonst sucht ihn jeder neu.
    assert any("remove_by_id" in w for w in result["warnings"])


def test_set_inputs_meldet_ungeprueft_wenn_die_schluessel_nicht_lesbar_sind(monkeypatch) -> None:
    """Ist das Roh-Input-Objekt nicht lesbar, ist NICHTS gemessen -- das
    Ergebnis bleibt ok:true (gesetzt wurde ja), sagt aber ausdruecklich, dass
    die Vollstaendigkeit der Studie ungeprueft ist. Ein Lesefehler darf weder
    als Schaden noch als Unbedenklichkeit durchgehen."""
    client = ScriptedClient(
        [
            BEFORE_STATE,
            {"ok": False, "reason": "study_not_found"},  # Schluessel vorher nicht lesbar
            RUNTIME_OK,
            {"ok": True, "applied": {"length": 21}, "unknown": [], "confirmed": {"length": 21}},
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"length": 21}})
    )

    assert result["ok"] is True, result
    assert result["data"]["inputs_intact"] is False
    assert any("NICHT geprueft" in w for w in result["warnings"])


def test_set_inputs_meldet_laufzeitfehler_obwohl_alle_felder_da_sind(monkeypatch) -> None:
    """Live gemessen am 21.08.2026 an der Test-Strategie (Testlayout): der
    Aufruf `--inputs '{"in_5": "percent"}'` -- ein Auswahl-Input, dem ein Wert
    ausserhalb seiner Optionsliste zugewiesen wird -- liess die Studie
    "Internal server study error" melden und nicht mehr rechnen. Dabei blieb
    `unknown_inputs` leer (der SCHLUESSEL existiert ja), `confirmed` trug den
    neuen Wert, und die Schluesselmenge war vollstaendig: alle drei bisherigen
    Pruefungen gruen, Studie tot.

    Anders als der Schluesselverlust ist das reversibel -- Zuruecksetzen auf
    den vorherigen Wert behob es in jedem der vier Durchlaeufe."""
    client = ScriptedClient(
        [
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,  # vorher sauber -> ein Fehler danach ist DIESEM Aufruf zuzurechnen
            {"ok": True, "applied": {"in_5": "percent"}, "unknown": [], "confirmed": {"in_5": "percent"}},
            BEFORE_STATE,
            KEYS_EINGEBAUT,  # Schluessel vollstaendig -- der Schaden ist woanders
            RUNTIME_FEHLER,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"in_5": "percent"}})
    )

    assert result["ok"] is False, result
    assert result["status"] == "study_runtime_error"
    assert result["data"]["runtime_error"]["message"] == "Internal server study error"
    # Die drei Pruefungen, die den Schaden NICHT sehen -- sie stehen weiter im
    # Ergebnis, damit sichtbar bleibt, dass sie nichts beweisen.
    assert result["data"]["unknown_inputs"] == []
    assert result["data"]["confirmed"] == {"in_5": "percent"}
    assert result["data"]["inputs_intact"] is True
    assert any("zuruecksetzen" in w for w in result["warnings"])


def test_set_inputs_meldet_die_reparatur_nicht_als_schaden(monkeypatch) -> None:
    """Live aufgefallen am 21.08.2026, unmittelbar nach dem Bau der
    Laufzeit-Pruefung: Der Aufruf, der `in_5` von "percent" auf "fixed"
    ZURUECKSETZTE -- also die Reparatur --, meldete `study_runtime_error` nach
    0,001 s. Gefunden hatte er den Fehler des VORHERIGEN Zustands, der noch
    anlag; das Zuruecksetzen lief in Wahrheit sauber durch (gegengeprueft:
    in_5 stand danach auf "fixed", has_runtime_error auf false).

    Wer nur hinterher misst, kann "verursacht" nicht von "bestand schon"
    unterscheiden -- genau der Fehlertyp, gegen den dieses Tool antritt.
    Deshalb wird der Laufzeit-Zustand jetzt auch VOR dem Setzen gelesen und
    danach auf das VERSCHWINDEN gewartet, wenn schon einer anlag."""
    client = ScriptedClient(
        [
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_FEHLER,  # vorher liegt ein Fehler an
            {"ok": True, "applied": {"in_5": "fixed"}, "unknown": [], "confirmed": {"in_5": "fixed"}},
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,  # nach dem Setzen ist er weg -> repariert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"in_5": "fixed"}})
    )

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["runtime_error_seen"] is False
    # Dass hier etwas repariert wurde, gehoert ins Ergebnis -- sonst sieht der
    # Aufruf aus wie jeder andere.
    assert any("verschwunden" in w for w in result["warnings"])


def test_set_inputs_meldet_fortbestehenden_fehler_getrennt_vom_verursachten(monkeypatch) -> None:
    """Lag vorher ein Fehler an und steht er nach dem Fenster immer noch, ist
    das kein Befund UEBER diesen Aufruf -- eigener Status, und das Ergebnis
    sagt es ausdruecklich. Trotzdem ok:false: die Studie rechnet nicht."""
    client = ScriptedClient(
        [
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_FEHLER,  # vorher
        ]
        + [{"ok": True, "applied": {"length": 5}, "unknown": [], "confirmed": {"length": 5}}, BEFORE_STATE, KEYS_EINGEBAUT]
        # Der Poll wartet aufs Verschwinden -- es kommt nicht, also volles Fenster.
        + [RUNTIME_FEHLER] * indicator_settings.RUNTIME_POLL_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"length": 5}})
    )

    assert result["ok"] is False, result
    assert result["status"] == "study_runtime_error_persists"
    assert result["data"]["runtime_error_preexisting"] is True
    assert any("schon VOR diesem Aufruf" in w for w in result["warnings"])


def test_set_inputs_meldet_ungeprueft_wenn_der_laufzeit_status_nicht_lesbar_ist(monkeypatch) -> None:
    """Ein misslungener Lesezugriff auf den Laufzeit-Status ist NICHT
    "kein Fehler". `runtime_error_seen` steht dann auf null statt auf false --
    sonst ginge ein ungemessener Zustand als Unbedenklichkeit durch."""
    client = ScriptedClient(
        [
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            RUNTIME_OK,
            {"ok": True, "applied": {"length": 21}, "unknown": [], "confirmed": {"length": 21}},
            BEFORE_STATE,
            KEYS_EINGEBAUT,
            {"ok": False, "reason": "no_api"},  # Laufzeit-Status nicht lesbar
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"length": 21}})
    )

    assert result["ok"] is True, result
    assert result["data"]["runtime_error_seen"] is None
    assert any("NICHT geprueft" in w and "rechnet" in w for w in result["warnings"])


def test_set_inputs_lehnt_leeres_objekt_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(indicator_settings, "resolve_chart_client", fail_if_called)

    result = asyncio.run(indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": "{}"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_set_inputs_lehnt_ungueltiges_json_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(indicator_settings, "resolve_chart_client", fail_if_called)

    result = asyncio.run(indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": "{nicht json"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_set_inputs_lehnt_nan_und_infinity_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(indicator_settings, "resolve_chart_client", fail_if_called)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "9MwEkq", "inputs": {"length": float("nan")}})
    )

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
    assert "NaN" in result["data"]["detail"] or "nan" in result["data"]["detail"].lower()


def test_set_inputs_meldet_study_not_found_vor_jedem_js_aufruf(monkeypatch) -> None:
    client = ScriptedClient([BEFORE_STATE])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_inputs({"indicator_id": "NICHT_VORHANDEN", "inputs": {"length": 5}})
    )

    assert result["ok"] is False
    assert result["status"] == "study_not_found"
    assert len(client.expressions) == 1  # kein Set-Aufruf, wenn die Studie gar nicht existiert


# -- indicator_chart_set_visibility --------------------------------------------------


def test_set_visibility_blendet_ein_und_liest_zurueck(monkeypatch) -> None:
    after_state = dict(BEFORE_STATE)
    after_state["studies"] = [
        {"id": "9MwEkq", "name": "Volatility Bands Inc", "visible": True},
        {"id": "H5RY4V", "name": "Order Blocks", "visible": True},
    ]
    client = ScriptedClient(
        [
            BEFORE_STATE,
            {"ok": True, "before": False, "after": True},
            after_state,
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_visibility({"indicator_id": "H5RY4V", "visible": True})
    )

    assert result["ok"] is True, result
    assert result["data"] == {"indicator_id": "H5RY4V", "before": False, "after": True}
    assert result["side_effects"] == ["sichtbarkeit_geaendert"]


def test_set_visibility_meldet_study_not_found(monkeypatch) -> None:
    client = ScriptedClient([BEFORE_STATE])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_visibility({"indicator_id": "NICHT_VORHANDEN", "visible": True})
    )

    assert result["ok"] is False
    assert result["status"] == "study_not_found"


def test_set_visibility_lehnt_fehlenden_bool_ohne_browserzugriff_ab(monkeypatch) -> None:
    async def fail_if_called(overrides, *, config=None):
        raise AssertionError("resolve_chart_client haette nie aufgerufen werden duerfen")

    monkeypatch.setattr(indicator_settings, "resolve_chart_client", fail_if_called)

    result = asyncio.run(indicator_settings.indicator_chart_set_visibility({"indicator_id": "9MwEkq", "visible": "true"}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_set_visibility_meldet_nicht_uebernommene_aenderung(monkeypatch) -> None:
    """Gemessenes Muster: setVisible() koennte greifen, aber der
    zurueckgelesene Zustand weicht ab -- kein stiller Erfolg."""
    client = ScriptedClient(
        [
            BEFORE_STATE,
            {"ok": True, "before": True, "after": True},  # setVisible(False) griff nicht
            BEFORE_STATE,  # nachher: 9MwEkq weiterhin visible True
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(
        indicator_settings.indicator_chart_set_visibility({"indicator_id": "9MwEkq", "visible": False})
    )

    assert result["ok"] is False
    assert result["status"] == "visibility_not_applied"
