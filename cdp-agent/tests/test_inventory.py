# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_system_get_object_inventory` -- Kontostand in einem Aufruf, ohne echten Browser.

Monkeypatcht die fuenf zugrundeliegenden, bereits registrierten Lese-Tools
direkt auf `tools.inventory_readers` (Vorbild `test_pine_scripts.py`s
`_patch_resolver`) -- das belegt zugleich "kein zweiter Leseweg": dieses
Modul ruft exakt diese fuenf Funktionen auf, keine eigene JS-Injektion.

Die Lesewege liegen seit der Aufteilung vom 02.08.2026 in
`inventory_readers`, die Sollwert-Vergleiche in `inventory_checks` -- gepatcht
wird deshalb dort, waehrend die Tests unveraendert das Tool
`inventory.system_get_object_inventory()` aufrufen. Genau so herum ist der
Schnitt gepruefte Wirklichkeit und nicht nur Dateiablage: liefe das Tool noch
ueber eigene Kopien der Leser, wuerden die Patches ins Leere greifen und die
Tests fielen.

`_patch_client_and_toggle()` deckt zusaetzlich die Widgetbar-Wiederherstellung
ab (live gemessen: der generische Konformitaetslauf schaltete die
Watchlist-Seite mitten im Vollauf auf "Alarme" um und liess das dem
naechsten Test so zurueck) -- eine Attrappe nur fuer `_WIDGETBAR_STATE_
EXPRESSION` (Vorbild `conftest.ScriptedClient`) plus ein aufgezeichneter
`_toggle_widgetbar_panel`-Aufruf, ohne echtes JS.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from tools import inventory, inventory_readers

PINE_OK = {"ok": True, "status": "ok", "data": {"scripts": [{"editor_name": "a"}, {"editor_name": "b"}], "count": 2}}
WATCHLIST_OK = {
    "ok": True,
    "status": "ok",
    "data": {
        "lists": [
            {"id": "l1", "name": "Krypto USDT", "symbols": 210, "sections": 0, "active": True, "is_system": False},
            {"id": "l2", "name": "Aktien", "symbols": 21, "sections": 2, "active": False, "is_system": False},
        ],
        "count": 2,
    },
}
ALERTS_OK = {
    "ok": True,
    "status": "ok",
    "data": {"alerts": [{"name": "Alarm 1", "symbol": "BINANCE:BTCUSDT"}], "count": 1},
}
DRAWINGS_EMPTY_OK = {"ok": True, "status": "ok", "data": {"shapes": []}}
# Nicht-leerer Zeichnungsbestand mit dem Feldnamen, den `tv_draw_list_drawings`
# wirklich liefert (`type`, live belegt 20.08.2026) -- die leere Liste oben
# verraet einen falschen Feldnamen nicht.
DRAWINGS_OK = {
    "ok": True,
    "status": "ok",
    "data": {"shapes": [{"id": "L0EAgw", "type": "horizontal_line"}]},
}
CHART_OK = {
    "ok": True,
    "status": "ok",
    "data": {
        "symbol": "BINANCE:BTCUSDT",
        "resolution": "1D",
        "chart_type": 9,
        "indicators": [
            {"id": "s1", "name": "Volume", "visible": True},
            {"id": "s2", "name": "RSI", "visible": False},
        ],
    },
}


_CLOSED_STATE = {"ok": True, "open": False, "active_page": None}


class _FakeWidgetbarClient:
    """Attrappe nur fuer die Widgetbar-Zustandssonde -- liefert vorbereitete
    `evaluate()`-Antworten der Reihe nach ab. Nur EIN Ausdruck wird von
    `inventory.py` ueberhaupt ausgewertet (`_WIDGETBAR_STATE_EXPRESSION`),
    deshalb reicht eine reine Warteschlange ohne Inhaltspruefung."""

    def __init__(self, states: list[dict]) -> None:
        self._states = list(states)

    async def evaluate(self, _expression, **_kwargs) -> dict:
        if not self._states:
            raise AssertionError("_FakeWidgetbarClient: keine weitere Widgetbar-Antwort vorbereitet")
        return self._states.pop(0)


def _patch_client_and_toggle(monkeypatch, *, widgetbar_states: list[dict] = None) -> list:
    """Liefert den Client aus `resolve_chart_client()` als Attrappe und
    zeichnet `_toggle_widgetbar_panel`-Aufrufe auf (Rueckgabe: Liste der
    `(panel, action)`-Paare), ohne echtes JS auszufuehren. Vorgabe: die
    Widgetbar ist vor UND nach den Lesevorgaengen zu -- kein Toggle noetig,
    unveraendert fuer alle Tests, die die Wiederherstellung nicht gezielt
    pruefen."""
    states = widgetbar_states if widgetbar_states is not None else [dict(_CLOSED_STATE), dict(_CLOSED_STATE)]
    client = _FakeWidgetbarClient(states)
    toggle_calls: list[tuple[str, str]] = []

    async def fake_resolver(_overrides, *, config=None):
        return client, config, None

    async def fake_toggle(_client, panel, action):
        toggle_calls.append((panel, action))
        return {"ok": True}

    # Die Konfiguration kommt ebenfalls als Attrappe: sonst liest das Tool die
    # echte `.env` bzw. sucht installierte Browser und bricht auf einem Rechner
    # ohne `.env` mit mehreren Browsern mit `config_error` ab.
    monkeypatch.setattr(inventory, "load_config", lambda _overrides: SimpleNamespace())
    monkeypatch.setattr(inventory, "resolve_chart_client", fake_resolver)
    monkeypatch.setattr(inventory_readers, "_toggle_widgetbar_panel", fake_toggle)
    return toggle_calls


def _patch_binding(monkeypatch, *, editor_open: bool = False, state: dict = None) -> None:
    """Patcht die beiden `pine_common`-Bausteine, ueber die der Kontostand den
    Bindungszustand liest.

    **Vorgabe ist "Editor zu"** -- das ist der Zustand, in dem der Kontostand
    den Bindungszeiger gar nicht lesen KANN, und zugleich der, in dem er nichts
    aufklappen darf. Ohne diesen Patch griffen die Bestandstests auf den
    Widgetbar-Attrappen-Client durch und verbrauchten dessen vorbereitete
    Antworten."""

    async def fake_is_editor_open(_client) -> bool:
        return editor_open

    async def fake_binding(_client, *, sleep=None) -> dict:
        assert editor_open, "get_binding_state_stable darf bei geschlossenem Editor nie gerufen werden"
        return dict(state or {})

    monkeypatch.setattr(inventory_readers.pine_common, "is_editor_open", fake_is_editor_open)
    monkeypatch.setattr(inventory_readers.pine_common, "get_binding_state_stable", fake_binding)


def _patch_all_ok(
    monkeypatch,
    *,
    pine=PINE_OK,
    watchlist=WATCHLIST_OK,
    alerts=ALERTS_OK,
    drawings=DRAWINGS_EMPTY_OK,
    chart=CHART_OK,
    widgetbar_states: list[dict] = None,
    editor_open: bool = False,
    binding_state: dict = None,
) -> list:
    async def _pine(_overrides, *, config=None):
        return pine

    async def _watchlist(_overrides, *, config=None):
        return watchlist

    async def _alerts(_overrides, *, config=None):
        return alerts

    async def _drawings(_overrides, *, config=None):
        return drawings

    async def _chart(_overrides, *, config=None):
        return chart

    # Die fuenf Lese-Tools werden in `inventory_readers` gepatcht -- und weil
    # `BESTAND_READERS` die dortigen `read_*`-Funktionen fest verdrahtet,
    # greifen die Patches nur, wenn das Tool wirklich ueber dieses Modul
    # liest.
    monkeypatch.setattr(inventory_readers, "pine_list_scripts", _pine)
    monkeypatch.setattr(inventory_readers, "watchlist_list_all_lists", _watchlist)
    monkeypatch.setattr(inventory_readers, "alert_list_definitions", _alerts)
    monkeypatch.setattr(inventory_readers, "draw_list_drawings", _drawings)
    monkeypatch.setattr(inventory_readers, "chart_get_state", _chart)
    _patch_binding(monkeypatch, editor_open=editor_open, state=binding_state)
    return _patch_client_and_toggle(monkeypatch, widgetbar_states=widgetbar_states)


# -- Reiner Bestand, ohne Sollwerte ------------------------------------------


def test_liefert_vollstaendigen_bestand_mit_namen_ohne_sollwerte(monkeypatch) -> None:
    _patch_all_ok(monkeypatch)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is True, result
    data = result["data"]
    assert data["pine_scripts"] == {"count": 2, "names": ["a", "b"]}
    assert data["watchlist"]["count"] == 2
    assert data["watchlist"]["names"] == ["Krypto USDT", "Aktien"]
    assert data["watchlist"]["active_list"] == "Krypto USDT"
    assert data["alerts"] == {"count": 1, "names": ["Alarm 1"]}
    assert data["drawings"]["count"] == 0
    assert data["chart"]["symbol"] == "BINANCE:BTCUSDT"
    assert data["chart"]["visible_indicators"] == ["Volume"]
    assert data["compared"] is False
    assert data["checked"] == []
    assert data["deviations"] == {}
    # Ohne jeden Sollwert wurde nichts verglichen -- `clean` darf hier keine
    # Sauberkeit behaupten (weder `True` noch `False`), sondern muss "nicht
    # geprueft" ausdruecken.
    assert data["clean"] is None
    assert isinstance(data["duration_seconds"], float)


def test_zeichnung_wird_mit_typ_gefuehrt(monkeypatch) -> None:
    """`read_drawings()` las den Typ ueber `name`, das Feld heisst
    aber `type` -- der Typ war bei jeder Zeichnung None, und die leere
    Vorgabe-Fixture konnte das nicht zeigen."""
    _patch_all_ok(monkeypatch, drawings=DRAWINGS_OK)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is True, result
    assert result["data"]["drawings"] == {
        "count": 1,
        "shapes": [{"id": "L0EAgw", "type": "horizontal_line"}],
    }


# -- Sauberes Konto: Sollwerte stimmen, keine Abweichung ---------------------


def test_sauberes_konto_meldet_keine_abweichung(monkeypatch) -> None:
    _patch_all_ok(monkeypatch)

    result = asyncio.run(
        inventory.system_get_object_inventory(
            {
                "expected_pine_scripts": 2,
                "expected_watchlist_rows": 2,
                "expected_alerts": 1,
                "expected_drawings": 0,
                "expected_symbol": "BINANCE:BTCUSDT",
                "expected_resolution": "1D",
                "expected_chart_type": 9,
                "expected_visible_indicators": ["Volume"],
            }
        )
    )

    assert result["ok"] is True, result
    assert result["data"]["compared"] is True
    assert sorted(result["data"]["checked"]) == sorted(
        [
            "pine_scripts",
            "watchlist",
            "alerts",
            "drawings",
            "chart.symbol",
            "chart.resolution",
            "chart.chart_type",
            "chart.visible_indicators",
        ]
    )
    assert result["data"]["deviations"] == {}
    assert result["data"]["clean"] is True


# -- Teilpruefung: nur ein Sollwert uebergeben --------------------------------


def test_teilpruefung_meldet_nur_die_tatsaechlich_geprueften_kategorien(monkeypatch) -> None:
    """Nur `expected_symbol` uebergeben: `compared`/`clean` beziehen sich
    weiterhin auf das Gesamtergebnis, aber `checked` macht sichtbar, dass
    ausschliesslich das Chart-Symbol tatsaechlich geprueft wurde -- Pine-
    Skripte, Watchlist, Alarme, Zeichnungen, Timeframe, Chart-Typ und
    sichtbare Studies blieben ungeprueft."""
    _patch_all_ok(monkeypatch)

    result = asyncio.run(inventory.system_get_object_inventory({"expected_symbol": "BINANCE:BTCUSDT"}))

    assert result["ok"] is True, result
    assert result["data"]["compared"] is True
    assert result["data"]["checked"] == ["chart.symbol"]
    assert result["data"]["deviations"] == {}
    assert result["data"]["clean"] is True


# -- Rest liegengeblieben: Abweichung wird NAMENTLICH benannt ----------------


def test_liegengebliebener_rest_wird_namentlich_als_abweichung_gemeldet(monkeypatch) -> None:
    dirty_pine = {
        "ok": True,
        "status": "ok",
        "data": {"scripts": [{"editor_name": "a"}, {"editor_name": "b"}, {"editor_name": "zz_test_leftover"}], "count": 3},
    }
    _patch_all_ok(monkeypatch, pine=dirty_pine)

    result = asyncio.run(inventory.system_get_object_inventory({"expected_pine_scripts": 2}))

    assert result["ok"] is True, result
    deviation = result["data"]["deviations"]["pine_scripts"]
    assert deviation["expected_count"] == 2
    assert deviation["actual_count"] == 3
    assert "zz_test_leftover" in deviation["names"]
    assert result["data"]["clean"] is False


def test_abweichender_chart_zustand_wird_je_feld_benannt(monkeypatch) -> None:
    _patch_all_ok(monkeypatch)

    result = asyncio.run(
        inventory.system_get_object_inventory(
            {
                "expected_symbol": "NASDAQ:AAPL",
                "expected_visible_indicators": ["Volume", "RSI"],
            }
        )
    )

    chart_deviation = result["data"]["deviations"]["chart"]
    assert chart_deviation["symbol"] == {"expected": "NASDAQ:AAPL", "actual": "BINANCE:BTCUSDT"}
    assert chart_deviation["visible_indicators"] == {"expected": ["RSI", "Volume"], "actual": ["Volume"]}
    assert "resolution" not in chart_deviation


# -- Fehlschlag einer Kategorie: keine stille Luecke --------------------------


def test_fehlschlag_einer_kategorie_meldet_ok_false_mit_warnung(monkeypatch) -> None:
    broken_alerts = {"ok": False, "status": "alerts_unavailable", "data": {}}
    _patch_all_ok(monkeypatch, alerts=broken_alerts)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is False
    assert result["status"] == "inventory_incomplete"
    assert result["data"]["alerts"] == {"error": "alerts_unavailable"}
    assert any("alerts" in w for w in result["warnings"])
    # Die uebrigen Kategorien bleiben trotzdem im Ergebnis -- kein
    # Alles-oder-nichts-Fehlschlag.
    assert result["data"]["pine_scripts"]["count"] == 2


# -- Konfigurationsfehler wird durchgereicht, kein CDP-Zugriff ---------------


def test_config_error_wird_durchgereicht(monkeypatch) -> None:
    def fake_load_config(_overrides):
        from config import ConfigError

        raise ConfigError("kein Browser konfiguriert")

    monkeypatch.setattr(inventory, "load_config", fake_load_config)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is False
    assert result["status"] == "config_error"


# -- Widgetbar-Wiederherstellung ---------------------------------------------


def test_widgetbar_bleibt_unangetastet_wenn_vorher_und_nachher_zu(monkeypatch) -> None:
    """Vorgabefall von `_patch_all_ok()`: zu vor den Lesevorgaengen, zu danach
    -- kein Toggle-Aufruf noetig."""
    toggle_calls = _patch_all_ok(monkeypatch)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is True, result
    assert toggle_calls == []
    assert result["warnings"] == []


def test_widgetbar_wird_wieder_geschlossen_wenn_vorher_zu(monkeypatch) -> None:
    """Vorher zu, die Lesevorgaenge lassen die Leiste (wie live gemessen) auf
    'Alarme' offen -- die Wiederherstellung muss sie wieder schliessen."""
    toggle_calls = _patch_all_ok(
        monkeypatch,
        widgetbar_states=[dict(_CLOSED_STATE), {"ok": True, "open": True, "active_page": "alerts"}],
    )

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is True, result
    assert toggle_calls == [("alerts", "close")]
    assert result["warnings"] == []


def test_widgetbar_wird_auf_watchlist_zurueckgestellt_wenn_sie_vorher_offen_war(monkeypatch) -> None:
    """Vorher auf 'Watchlist', die Lesevorgaenge schalten auf 'Alarme' um --
    die Wiederherstellung muss zurueck auf 'Watchlist' schalten, nicht nur
    schliessen."""
    toggle_calls = _patch_all_ok(
        monkeypatch,
        widgetbar_states=[
            {"ok": True, "open": True, "active_page": "watchlist"},
            {"ok": True, "open": True, "active_page": "alerts"},
        ],
    )

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is True, result
    assert toggle_calls == [("watchlist", "open")]
    assert result["warnings"] == []


def test_widgetbar_braucht_keinen_toggle_wenn_bereits_auf_alarme(monkeypatch) -> None:
    """War die Leiste schon vorher auf 'Alarme' (der Endzustand dieses
    Tools), aendert sich nichts -- kein unnoetiger Klick."""
    toggle_calls = _patch_all_ok(
        monkeypatch,
        widgetbar_states=[
            {"ok": True, "open": True, "active_page": "alerts"},
            {"ok": True, "open": True, "active_page": "alerts"},
        ],
    )

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is True, result
    assert toggle_calls == []


def test_nicht_modellierte_widgetbar_seite_meldet_warnung_statt_stillem_fehlschlag(monkeypatch) -> None:
    """War vorher eine dritte, hier nicht modellierte Seite aktiv (weder
    Watchlist noch Alarme), kann dieses Tool sie nicht zurueckstellen -- das
    muss als Warnung sichtbar werden, kein blinder Klick und kein stilles
    Verschweigen."""
    toggle_calls = _patch_all_ok(
        monkeypatch,
        widgetbar_states=[
            {"ok": True, "open": True, "active_page": "other"},
            {"ok": True, "open": True, "active_page": "alerts"},
        ],
    )

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is True, result
    assert toggle_calls == []
    assert len(result["warnings"]) == 1
    assert "other" in result["warnings"][0]


# -- Bindungszustand der Pine-Editor-Session ----------------------------------
#
# Der Zustand, an dem am 01.08.2026 die halbe Pine-Live-Suite scheiterte (14
# von 27), waehrend dieser Kontostand vorher wie nachher `clean: true` meldete.
# Geprueft wird deshalb in BEIDEN Richtungen -- ein Feld, das nur einen der
# beiden Zustaende zeigt, trennt nichts.

_GEBUNDEN = {
    "ok": True,
    "bound": True,
    "script_id": "USER;11111111222222223333333344444444",
    "script_name": "zz_test_entwurf",
    "script_title": "zz_test_entwurf",
}
# Ungebunden heisst NICHT "keine Namen": der Bindungszustand traegt dort
# TradingViews lokalisierten Platzhalter (live gemessen 02.08.2026).
_UNGEBUNDEN = {
    "ok": True,
    "bound": False,
    "script_id": None,
    "script_name": "Unbenanntes Skript",
    "script_title": None,
}


def test_gebundene_session_wird_mit_kennung_gemeldet(monkeypatch) -> None:
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=_GEBUNDEN)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    binding = result["data"]["pine_editor_binding"]
    assert binding["checked"] is True
    assert binding["bound"] is True
    assert binding["script_id"] == "USER;11111111222222223333333344444444"
    assert binding["script_name"] == "zz_test_entwurf"


def test_ungebundene_session_wird_als_ungebunden_gemeldet(monkeypatch) -> None:
    """Die Gegenrichtung -- ohne sie belegte der Test oben nur, dass das Feld
    existiert, nicht dass es unterscheidet."""
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=_UNGEBUNDEN)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    binding = result["data"]["pine_editor_binding"]
    assert binding["checked"] is True
    assert binding["bound"] is False
    assert binding["script_id"] is None


def test_platzhalter_der_ungebundenen_session_gilt_nicht_als_skriptname(monkeypatch) -> None:
    """Live gemessen (02.08.2026): bei ungebundener Session meldet der
    Bindungszustand `script_name: "Unbenanntes Skript"` -- TradingViews
    lokalisierten Anzeigetext. Wer den fuer einen Namen haelt und an
    `tv_pine_save` weiterreicht, legt ein Skript dieses Namens an. Er gehoert
    deshalb unter `unbound_placeholder`, nicht unter `script_name`."""
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=_UNGEBUNDEN)

    binding = asyncio.run(inventory.system_get_object_inventory({}))["data"]["pine_editor_binding"]

    assert binding["script_name"] is None
    assert binding["script_title"] is None
    assert binding["unbound_placeholder"] == "Unbenanntes Skript"


def test_leeres_script_title_nach_kopiervorgang_bleibt_ueber_script_name_aufloesbar(monkeypatch) -> None:
    """Gemessen 02.08.2026: nach TradingViews "Kopie erstellen"
    ist `script_title` leer, waehrend `script_name` den Editor-Namen traegt.
    Wer die Bindung identifizieren will, darf sich deshalb nicht auf
    `script_title` verlassen -- beide Felder gehen mit."""
    nach_kopie = {
        "ok": True,
        "bound": True,
        "script_id": "USER;55555555666666667777777788888888",
        "script_name": "zz_test_copydst",
        "script_title": None,
    }
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=nach_kopie)

    binding = asyncio.run(inventory.system_get_object_inventory({}))["data"]["pine_editor_binding"]

    assert binding["bound"] is True
    assert binding["script_title"] is None
    assert binding["script_name"] == "zz_test_copydst"


def test_geschlossener_editor_meldet_nicht_geprueft_statt_ungebunden(monkeypatch) -> None:
    """Der Kontostand ist ein reiner Lesezugriff und klappt den Editor nicht
    auf. Ein geratenes `bound: false` waere genau die falsche Entwarnung, die
    dieses Feld verhindern soll -- `_patch_binding` laesst
    `get_binding_state_stable` in diesem Fall gar nicht erst zu."""
    _patch_all_ok(monkeypatch, editor_open=False)

    result = asyncio.run(inventory.system_get_object_inventory({}))

    binding = result["data"]["pine_editor_binding"]
    assert result["ok"] is True, result
    assert binding["checked"] is False
    assert binding["reason"] == "editor_closed"
    assert "bound" not in binding


def test_unlesbarer_bindungszustand_bei_offenem_editor_ist_ein_lesefehler(monkeypatch) -> None:
    """Editor offen, Facade trotzdem nicht erreichbar -- das ist kein
    "nicht messbar", sondern ein Defekt und wird als solcher gemeldet."""
    _patch_all_ok(monkeypatch, editor_open=True, binding_state={"ok": False, "reason": "facade_not_found"})

    result = asyncio.run(inventory.system_get_object_inventory({}))

    assert result["ok"] is False
    assert result["status"] == "inventory_incomplete"
    assert result["data"]["pine_editor_binding"] == {"checked": False, "reason": "facade_not_found"}
    assert any("pine_editor_binding" in w for w in result["warnings"]), result["warnings"]


# -- Der Sollwert `expected_bound` --------------------------------------------


def test_sollwert_ungebunden_meldet_abweichung_wenn_die_session_haengt(monkeypatch) -> None:
    """Der zu deckende Fall: der Kontostand soll VOR einem Live-Lauf sagen
    koennen, dass die Session noch an einem Entwurf haengt."""
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=_GEBUNDEN)

    result = asyncio.run(inventory.system_get_object_inventory({"expected_bound": False}))

    assert result["data"]["checked"] == ["pine_editor_binding"]
    assert result["data"]["clean"] is False
    abweichung = result["data"]["deviations"]["pine_editor_binding"]
    assert abweichung == {
        "expected_bound": False,
        "actual_bound": True,
        "script_id": "USER;11111111222222223333333344444444",
        "script_name": "zz_test_entwurf",
    }


def test_sollwert_ungebunden_ist_sauber_wenn_die_session_frei_ist(monkeypatch) -> None:
    """Derselbe Aufruf im anderen Zustand -- sonst belegt die Abweichung oben
    nur, dass das Feld etwas meldet, nicht dass es misst."""
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=_UNGEBUNDEN)

    result = asyncio.run(inventory.system_get_object_inventory({"expected_bound": False}))

    assert result["data"]["checked"] == ["pine_editor_binding"]
    assert result["data"]["deviations"] == {}
    assert result["data"]["clean"] is True


def test_sollwert_gebunden_meldet_abweichung_bei_freier_session(monkeypatch) -> None:
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=_UNGEBUNDEN)

    result = asyncio.run(inventory.system_get_object_inventory({"expected_bound": True}))

    assert result["data"]["clean"] is False
    assert result["data"]["deviations"]["pine_editor_binding"]["actual_bound"] is False


def test_sollwert_bei_geschlossenem_editor_warnt_statt_abweichung_zu_behaupten(monkeypatch) -> None:
    """Nicht messbar ist weder sauber noch abweichend. Die Teilpruefung taucht
    deshalb nicht in `checked` auf, `deviations` bleibt leer -- und eine
    Warnung sagt, dass sie nicht stattgefunden hat, statt sie zu verschweigen."""
    _patch_all_ok(monkeypatch, editor_open=False)

    result = asyncio.run(inventory.system_get_object_inventory({"expected_bound": False}))

    assert result["ok"] is True, result
    assert result["data"]["checked"] == []
    assert result["data"]["deviations"] == {}
    # Kein Sollwert konnte geprueft werden -> "nicht geprueft", nicht "sauber".
    assert result["data"]["clean"] is None
    assert len(result["warnings"]) == 1
    assert "expected_bound" in result["warnings"][0]


def test_bindungspruefung_laeuft_neben_den_uebrigen_sollwerten(monkeypatch) -> None:
    """`checked` muss beide Welten tragen -- sonst liest sich ein sauberer
    Bindungszustand als Blankozertifikat fuer das ganze Konto."""
    _patch_all_ok(monkeypatch, editor_open=True, binding_state=_UNGEBUNDEN)

    result = asyncio.run(
        inventory.system_get_object_inventory({"expected_bound": False, "expected_pine_scripts": 2})
    )

    assert sorted(result["data"]["checked"]) == ["pine_editor_binding", "pine_scripts"]
    assert result["data"]["clean"] is True
