# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Daten gegen einen echten Windows-Browser.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
`bars()`/`plots()`/`inputs()` in der echten TradingView-Seite die gemessenen
Rohformen liefern, dass `data_get_symbol_quote_by_chart_switch` den Chart bei einem Fremdsymbol wirklich
wechselt und zurueckstellt -- auch bei einem erzwungenen Fehler mitten im
Lauf und bei zwei gleichzeitigen Aufrufen --, und dass `data_get_market_depth` bei einem
Symbol ohne Markttiefe sauber scheitert statt eine Ausnahme zu werfen.

Jeder Test benutzt `protected_chart_state` -- Symbol, Timeframe,
Chart-Typ, sichtbarer Bereich und Study-Sichtbarkeit stehen danach wieder wie
vorher, auch wenn ein Test mit einer Ausnahme abbricht.

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_data_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

from cdp import connection
from tools import (
    chart_manage_indicator,
    chart_state,
    data_depth,
    data_ohlcv,
    data_quote,
    data_studies,
    indicator_settings,
    pine_compile,
    pine_scripts,
    pine_source,
)
from tools.chart_common import resolve_chart_client

pytestmark = pytest.mark.live


async def _fresh_state() -> dict:
    """Unabhaengiger Schnappschuss ueber das eigentliche Tool -- nicht ueber die
    Fixture, damit der Nachweis nicht an derselben Maschinerie haengt, die er
    belegen soll (Memory-Notiz "Nachweis misst, was der Nutzer sieht")."""
    result = await chart_state.chart_get_state({})
    assert result["ok"] is True, result
    return result["data"]


# -- data_get_ohlcv: Obergrenze, Bar-Form, summary -----------------------------


def test_live_ohlcv_liest_bars_und_haelt_die_form(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await data_ohlcv.data_get_ohlcv({"count": 10})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    data = result["data"]
    assert data["symbol"] == protected_chart_state["symbol"]
    assert data["count"] == 10
    assert len(data["bars"]) == 10
    first_bar = data["bars"][0]
    assert set(first_bar) == {"time", "open", "high", "low", "close", "volume"}
    assert isinstance(first_bar["close"], float)


def test_live_ohlcv_summary_liefert_kompakte_statistik(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await data_ohlcv.data_get_ohlcv({"count": 20, "summary": True})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert "bars" not in result["data"]
    summary = result["data"]["summary"]
    assert summary["bar_count"] == 20
    assert summary["high"] >= summary["low"]


def test_live_ohlcv_kappt_und_meldet_obergrenze(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await data_ohlcv.data_get_ohlcv({"count": 5000})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is True, result
    assert result["data"]["capped"] is True
    assert result["data"]["count"] <= data_ohlcv.MAX_BARS
    assert any("Obergrenze" in w for w in result["warnings"])


# -- data_get_symbol_quote_by_chart_switch: Symbol wird bei Fremdsymbol wirklich gewechselt/zurueckgestellt -


def test_live_data_get_symbol_quote_by_chart_switch_ohne_symbol_liest_aktuelles_symbol_ohne_seiteneffekt(
    protected_chart_state,
) -> None:
    async def scenario() -> tuple[dict, dict]:
        try:
            quote = await data_quote.data_get_symbol_quote_by_chart_switch({})
            fresh = await _fresh_state()
            return quote, fresh
        finally:
            await connection.close_all()

    quote, fresh = asyncio.run(scenario())

    assert quote["ok"] is True, quote
    assert quote["side_effects"] == []
    assert quote["data"]["symbol_used"] == protected_chart_state["symbol"]
    assert fresh["symbol"] == protected_chart_state["symbol"]


def test_live_data_get_symbol_quote_by_chart_switch_mit_fremdsymbol_wechselt_und_stellt_symbol_nachweislich_zurueck(
    protected_chart_state,
) -> None:
    """Kriterium: Symbol vorher lesen (unabhaengig, via chart_get_state), ein
    Fremdsymbol abfragen, Symbol nachher lesen -- identisch."""
    baseline_symbol = protected_chart_state["symbol"]
    foreign = "NASDAQ:MSFT" if "MSFT" not in baseline_symbol else "NASDAQ:AAPL"

    async def scenario() -> tuple[dict, dict, dict]:
        try:
            before = await _fresh_state()
            quote = await data_quote.data_get_symbol_quote_by_chart_switch({"symbol": foreign})
            after = await _fresh_state()
            return before, quote, after
        finally:
            await connection.close_all()

    before, quote, after = asyncio.run(scenario())

    assert before["symbol"] == baseline_symbol
    assert quote["ok"] is True, quote
    assert quote["data"]["symbol_used"] != baseline_symbol
    assert quote["data"]["original_symbol"] == baseline_symbol
    assert quote["data"]["restored"] is True
    assert quote["side_effects"] == ["symbol_gewechselt_und_zurueckgestellt"]
    # Der unabhaengige Read NACH dem Aufruf zeigt exakt das Ausgangssymbol.
    assert after["symbol"] == baseline_symbol
    assert after["symbol_resolved"] is True
    assert after["bar_count"] > 0


def test_live_data_get_symbol_quote_by_chart_switch_erzwungener_fehler_mitten_im_lauf_stellt_symbol_trotzdem_zurueck(
    protected_chart_state,
) -> None:
    """Zusaetzlich zum normalen Fremdsymbol-Nachweis: ein Fehler, der ERST NACH
    dem erfolgreichen Wechsel auftritt (im Quote-Read selbst), darf den
    Restore nicht verhindern -- das ist der `finally`-Nachweis, nicht bloss
    behauptet."""
    baseline_symbol = protected_chart_state["symbol"]
    foreign = "NASDAQ:MSFT" if "MSFT" not in baseline_symbol else "NASDAQ:AAPL"

    async def scenario() -> tuple[dict, dict, dict]:
        try:
            before = await _fresh_state()
            client, config, failure = await resolve_chart_client({})
            assert failure is None, failure
            original_evaluate = client.evaluate

            async def flaky_evaluate(expression, **kwargs):
                if "lastBar" in expression and "lastIndex" in expression:
                    raise RuntimeError("erzwungener Fehler mitten im Lauf (Live-Test)")
                return await original_evaluate(expression, **kwargs)

            client.evaluate = flaky_evaluate
            quote = await data_quote.data_get_symbol_quote_by_chart_switch({"symbol": foreign}, config=config)
            after = await _fresh_state()
            return before, quote, after
        finally:
            await connection.close_all()

    before, quote, after = asyncio.run(scenario())

    assert before["symbol"] == baseline_symbol
    assert quote["ok"] is False
    assert quote["status"] == "quote_exception"
    assert quote["data"]["restored"] is True
    assert quote["side_effects"] == ["symbol_gewechselt_und_zurueckgestellt"]
    assert after["symbol"] == baseline_symbol
    assert after["symbol_resolved"] is True


def test_live_zwei_gleichzeitige_data_get_symbol_quote_by_chart_switch_aufrufe_hinterlassen_keinen_mischzustand(
    protected_chart_state,
) -> None:
    """Echte Nebenlaeufigkeit (asyncio.gather), nicht zwei
    Aufrufe hintereinander -- das Chart-Lock serialisiert intern."""
    baseline_symbol = protected_chart_state["symbol"]

    async def scenario() -> tuple[dict, tuple[dict, dict], dict]:
        try:
            before = await _fresh_state()
            results = await asyncio.gather(
                data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "NASDAQ:AAPL"}),
                data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "NASDAQ:MSFT"}),
            )
            after = await _fresh_state()
            return before, results, after
        finally:
            await connection.close_all()

    before, results, after = asyncio.run(scenario())

    assert before["symbol"] == baseline_symbol
    for result in results:
        assert result["ok"] is True, result
        assert result["data"]["original_symbol"] == baseline_symbol
        assert result["data"]["restored"] is True
    # `symbol_used` ist der kanonisch aufgeloeste Name (z. B. "BATS:AAPL" statt
    # "NASDAQ:AAPL", TradingView waehlt die Boerse selbst) -- geprueft wird das
    # Suffix, nicht die exakte Boerse.
    used_tickers = {r["data"]["symbol_used"].split(":")[-1] for r in results}
    assert used_tickers == {"AAPL", "MSFT"}, used_tickers  # kein Mischwert
    assert after["symbol"] == baseline_symbol
    assert after["symbol_resolved"] is True


# -- data_get_market_depth: sauberes Scheitern bei einem Symbol ohne Markttiefe --


def test_live_data_get_market_depth_ohne_markttiefe_meldet_ok_false_mit_grund(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await data_depth.data_get_market_depth({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    # Gemessen (22.07.2026): BINANCE:BTCUSDT ohne verbundenen Broker liefert
    # keine Markttiefe -- kein Fehler, sondern der dokumentierte Normalfall.
    assert result["ok"] is False
    assert result["status"] == "no_depth_data"
    assert "open_attempted" in result["data"]


# -- Locale-Falle: echte Zahlen aus den Roh-Objekten, gemessen gegen de_DE ----


def test_live_indicator_values_liefert_echte_zahlen_gegen_deutschsprachige_oberflaeche(
    protected_chart_state,
) -> None:
    """Vergleicht den Rohwert (unser Tool) explizit gegen die lokalisierte
    Darstellung derselben Zahl (Intl.NumberFormat auf der Seite selbst, de_DE)
    -- der Rohwert ist ein Python-float mit Punkt-Dezimaltrennzeichen, die
    Oberflaeche wuerde Tausendertrennzeichen + Komma zeigen. Kein
    stillschweigend falscher Wert.

    **Umgestellt, aber bewusst NICHT auf einen Pine-Selbstkompilat (Nachtrag
    24.07.2026):** hing bisher an derselben fremden Study wie
    `test_live_pine_graphics_nicht_leere_extraktion` (`yZaBcD` auf dem
    produktiven Nutzer-Layout `iJkLmNoP`, s. `tests/test_pine_live_smoke.py`)
    -- dieselbe Begruendung fuer die Umstellung gilt hier: kein Test haengt
    sich an eine Study eines fremden Layouts, dem Grundsatz "Auf dem
    Testlayout arbeiten, nie auf einem Layout des Nutzers" folgend. Anders
    als sein
    Pine-Nachbar braucht dieser Test aber KEIN selbst kompiliertes Skript:
    Sein Pruefgegenstand ist "echter Zahlenwert statt lokalisierter String",
    nicht Pine-Grafikprimitive -- jede sichtbare Study mit Plot-Werten
    beweist das, und das Testlayout traegt genau eine dauerhaft konfigurierte
    Study (`Volume`), keine fremde. Ein Pine-Selbstkompilat wurde GEMESSEN
    verworfen (24.07.2026): `pine_create_editor_template`/`pine_set_editor_source` aendern nur den
    sichtbaren Editor-Text, nicht TradingViews interne "an ein gespeichertes
    Skript gebunden"-Markierung (bleibt bestehen, auch nach Tab-Neustart --
    live nachgemessen) -- jeder Testlauf NACH dem ersten `pine_save` einer
    warmen Sitzung (z. B. `test_live_pine_save_gegen_eigens_angelegtes_
    testskript`) traf deshalb zuverlaessig TradingViews 'Ungespeicherte
    Aenderungen'-Dialog und blockierte das Hinzufuegen -- derselbe
    Bindungsvorbehalt wie bei `test_live_pine_compile_tabellen_nicht_leere_
    extraktion`, hier aber vermeidbar, weil der Pruefgegenstand keine
    Pine-Grafik braucht. Die einfachere, IMMER verfuegbare Loesung: gegen
    `Volume` lesen, kein Kompilieren, kein Aufraeumen noetig."""

    async def scenario() -> tuple[dict, dict, str]:
        try:
            values = await data_studies.data_get_indicator_values({})
            client, config, failure = await resolve_chart_client({})
            assert failure is None, failure
            locale_probe = await client.evaluate(
                "(function(){return {lang: document.documentElement.lang};})();"
            )
            visible = [s for s in values["data"]["indicators"] if s["visible"]] if values["ok"] else []
            close_like = visible[0]["values"][0] if visible and visible[0].get("values") else None
            formatted = None
            if close_like is not None:
                formatted_result = await client.evaluate(
                    "(function(){return new Intl.NumberFormat('de-DE').format(" f"{close_like!r}" ");})();"
                )
                formatted = formatted_result
            return values, locale_probe, formatted
        finally:
            await connection.close_all()

    values, locale_probe, formatted = asyncio.run(scenario())

    assert values["ok"] is True, values
    assert locale_probe.get("lang") == "de"  # Oberflaeche laeuft nachweislich auf de_DE
    visible = [s for s in values["data"]["indicators"] if s["visible"]]
    assert visible, "keine sichtbare Study -- Nachweis nicht moeglich (Testlayout braucht mindestens eine)"
    raw_value = visible[0]["values"][0]
    assert isinstance(raw_value, float)  # echte Zahl, kein Anzeigestring
    if formatted:
        # Die de_DE-Darstellung derselben Zahl traegt Punkt (Tausender) und
        # Komma (Dezimal) -- genau die Locale-Falle, der unser Rohwert entgeht.
        assert "," in formatted or "." in formatted


def test_live_indicator_values_liefert_klartextnamen_je_plot_samt_null_fuer_faerbe_plots(
    protected_chart_state,
) -> None:
    """Beweist, was der Mock nicht kann: dass `metaInfo().styles` in der echten
    Seite die Plot-Titel fuehrt und `chart_study_values_get.js` sie
    laengengleich zu `plot_ids` herausreicht.

    Gegen `Volume` gelesen -- die eine dauerhaft auf dem Testlayout liegende
    Study, kein Anlegen und kein Aufraeumen noetig (dieselbe Begruendung wie
    beim Locale-Nachweis darueber). `Volume` ist fuer diesen Pruefgegenstand
    sogar der bessere Zeuge als ein selbst angelegter Indikator: es traegt
    BEIDE Faelle auf einmal (gemessen 03.08.2026) -- benannte Plots (`vol` ->
    "Volume", `vol_ma` -> "Volume MA") und einen Faerbe-Plot ohne eigenen
    Namen (`vol_color`, `type: colorer`), der `null` liefern muss."""

    async def scenario() -> dict:
        try:
            return await data_studies.data_get_indicator_values({})
        finally:
            await connection.close_all()

    values = asyncio.run(scenario())

    assert values["ok"] is True, values
    volume = [
        s
        for s in values["data"]["indicators"]
        if s["visible"] and s.get("description") == "Volume"
    ]
    assert volume, "Volume nicht sichtbar -- Nachweis nicht moeglich (Testlayout traegt es dauerhaft)"
    study = volume[0]

    # Laengengleichheit ist der eigentliche Pruefgegenstand: verrutscht sie,
    # zeigt der Index auf den falschen Titel.
    assert len(study["plot_titles"]) == len(study["plot_ids"]) == len(study["values"])

    by_plot_id = dict(zip(study["plot_ids"], study["plot_titles"]))
    assert by_plot_id["vol"] == "Volume"
    # Faerbe-Plot ohne eigenen Namen -- gemessener null-Fall, keine Annahme
    assert by_plot_id["vol_color"] is None


# -- Rundung: 8 Nachkommastellen, Subcent-Level bleibt erhalten ---------------


def test_live_rundung_erhaelt_subcent_stellen_bei_forex_symbol(protected_chart_state) -> None:
    baseline_symbol = protected_chart_state["symbol"]

    async def scenario() -> tuple[dict, dict]:
        try:
            quote = await data_quote.data_get_symbol_quote_by_chart_switch({"symbol": "OANDA:EURUSD"})
            after = await _fresh_state()
            return quote, after
        finally:
            await connection.close_all()

    quote, after = asyncio.run(scenario())

    assert quote["ok"] is True, quote
    # EURUSD hat 5 Nachkommastellen -- unterhalb der 8-Dezimalstellen-Rundung
    # bleiben sie exakt erhalten (frueherer Bug: 2-Dezimal-Rundung -> 0.00).
    close = quote["data"]["close"]
    assert close != round(close, 2), "Rundung hat Subcent-Stellen vernichtet"
    assert close == round(close, 8)
    assert after["symbol"] == baseline_symbol


# -- indicator_chart_get_inputs: Blob-Filter live, Auto-Auswahl -----------------------


def test_live_indicator_get_auto_auswahl_und_blob_filter(protected_chart_state) -> None:
    """Die Auto-Auswahl ohne `indicator_id` greift genau dann, wenn EINE
    Study sichtbar ist -- und trifft dann die richtige.

    **Kulisse selbst angelegt (Nachtrag 04.08.2026).** Bis dahin
    las der Test die *vorgefundenen* Studies aus `protected_chart_state` und
    behauptete, davon sei genau eine sichtbar. Auf dem Testlayout lagen vier
    sichtbare Studies -- `indicator_chart_get_inputs` verweigerte die
    Auswahl korrekt mit `ambiguous_study`, und der Test scheiterte an der
    fremden Kulisse, nicht am Werkzeug (gemessen im Live-Lauf vom
    04.08.2026). Jetzt blendet er alle vorgefundenen Studies weg, legt seine
    eigene ueber den regulaeren Produktweg `pine_create_editor_template` ->
    `pine_set_editor_source` -> `pine_compile_and_add_to_chart` an (dasselbe
    Muster wie der `raw_blobs`-Test weiter unten) und raeumt beides im
    `finally` wieder ab -- unabhaengig vom Testausgang.

    `BLOB_SOURCE` (unten definiert) dient dabei doppelt: sie liefert die
    einzige sichtbare Study UND einen String-Input ueber der Blob-Schwelle,
    ohne den der Filter-Teil dieses Tests nichts zu pruefen haette.

    Laesst sich die Vorbedingung nicht herstellen, ist das ein Fehlschlag mit
    Begruendung, KEIN stiller Uebersprung."""

    async def scenario() -> tuple:
        indicator_id = None
        weggeblendet: list[str] = []
        try:
            # Vorgefundene Studies wegblenden -- die Auto-Auswahl verlangt
            # GENAU EINE sichtbare Study. `protected_chart_state` stellt die
            # Sichtbarkeit ohnehin wieder her; das `finally` unten ist das
            # Werkzeug, der Waechter das Netz.
            vorher = await chart_state.chart_get_state({})
            if not vorher["ok"]:
                return vorher, None, None
            for study in vorher["data"]["indicators"]:
                if not study["visible"]:
                    continue
                versteckt = await indicator_settings.indicator_chart_set_visibility(
                    {"indicator_id": study["id"], "visible": False}
                )
                if not versteckt["ok"]:
                    return versteckt, None, None
                weggeblendet.append(study["id"])

            angelegt = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
            if not angelegt["ok"]:
                return angelegt, None, None
            gesetzt = await pine_source.pine_set_editor_source({"source": BLOB_SOURCE})
            if not gesetzt["ok"]:
                return gesetzt, None, None
            compiled = await pine_compile.pine_compile_and_add_to_chart({})
            added = (compiled.get("data") or {}).get("added_indicator_ids") or []
            if not added:
                return compiled, None, None
            indicator_id = added[0]

            result = await data_studies.indicator_chart_get_inputs({})
            return compiled, result, indicator_id
        finally:
            if indicator_id:
                await chart_manage_indicator.indicator_chart_remove_by_id({"indicator_id": indicator_id})
            for study_id in weggeblendet:
                await indicator_settings.indicator_chart_set_visibility(
                    {"indicator_id": study_id, "visible": True}
                )
            await connection.close_all()

    vorbedingung, result, eigene_id = asyncio.run(scenario())

    if result is None:
        pytest.fail(
            "Vorbedingung nicht herstellbar: die eigene Study liess sich nicht als einzige "
            f"sichtbare an den Chart haengen ({vorbedingung}). Ohne genau eine sichtbare "
            "Study ist die Auto-Auswahl nicht belegbar -- ehrlich als Fehlschlag gemeldet "
            "statt stillschweigend uebersprungen."
        )

    assert result["ok"] is True, result
    assert result["data"]["indicator_id"] == eigene_id, result
    assert "name" not in result["data"]
    assert result["data"]["blobs_filtered"] is True

    # Gemessen 30.07.2026: der Blob-Input traegt NICHT den Pine-Quelltext,
    # sondern eine kodierte, base64-artige Zeichenkette (s. Modulkopf von
    # `tools/data_studies.py`) -- generisch gefiltert, nicht als roher String
    # durchgereicht. Der Feldname gehoert TradingView, deshalb generisch
    # gesucht statt auf `text` festgenagelt.
    pfad, laenge = _finde_geblockten_input(result["data"]["inputs"])
    assert pfad is not None, ("kein gefilterter Blob in der eigenen Kulisse", result["data"]["inputs"])
    assert laenge > data_studies.BLOB_THRESHOLD_CHARS, (pfad, laenge)


# -- indicator_chart_get_inputs: `raw_blobs` -- derselbe Input in beiden Zustaenden ---


# Eigene Kulisse fuer den Blob-Nachweis: ein fehlerfreies v6-Skript, dessen
# Quelltext deutlich ueber der Laenge liegt, ab der der kodierte `text`-Input
# die Blob-Schwelle reisst (gemessen 30.07.2026: 1372 Zeichen Quelltext ->
# 838 Zeichen Blob, Schwelle 500). Der Inhalt ist gleichgueltig -- gebraucht
# wird nur Masse, die sauber kompiliert.
BLOB_SOURCE = (
    "//@version=6\n"
    'indicator("TV_MCP_LIVE_TEST_BLOB", overlay=false)\n'
    'laenge_schnell = input.int(9, "Laenge schnell", minval=1, maxval=200)\n'
    'laenge_mittel = input.int(21, "Laenge mittel", minval=1, maxval=200)\n'
    'laenge_langsam = input.int(55, "Laenge langsam", minval=1, maxval=200)\n'
    'quelle = input.source(close, "Quelle")\n'
    'zeige_schnell = input.bool(true, "Schnelle Linie zeigen")\n'
    'zeige_mittel = input.bool(true, "Mittlere Linie zeigen")\n'
    'zeige_langsam = input.bool(true, "Langsame Linie zeigen")\n'
    'glaettung = input.string("EMA", "Glaettung", options=["EMA", "SMA", "RMA"])\n'
    "glaette(reihe, laenge) =>\n"
    '    glaettung == "EMA" ? ta.ema(reihe, laenge) : glaettung == "SMA" ? ta.sma(reihe, laenge) : ta.rma(reihe, laenge)\n'
    "schnell = glaette(quelle, laenge_schnell)\n"
    "mittel = glaette(quelle, laenge_mittel)\n"
    "langsam = glaette(quelle, laenge_langsam)\n"
    "abstand_schnell_mittel = schnell - mittel\n"
    "abstand_mittel_langsam = mittel - langsam\n"
    "steigt_schnell = ta.change(schnell) > 0\n"
    "steigt_mittel = ta.change(mittel) > 0\n"
    'plot(zeige_schnell ? abstand_schnell_mittel : na, "Abstand schnell zu mittel", color=color.new(color.blue, 0))\n'
    'plot(zeige_mittel ? abstand_mittel_langsam : na, "Abstand mittel zu langsam", color=color.new(color.orange, 0))\n'
    'plot(zeige_langsam ? langsam - quelle : na, "Abstand langsam zur Quelle", color=color.new(color.purple, 0))\n'
    'hline(0, "Nulllinie", color=color.gray)\n'
    'bgcolor(steigt_schnell and steigt_mittel ? color.new(color.green, 90) : na, title="Beide steigen")\n'
)


def _finde_geblockten_input(inputs: dict) -> tuple:
    """Sucht rekursiv den ersten gefilterten Input und liefert
    `(pfad, laenge)` -- oder `(None, None)`, wenn keiner gefiltert wurde."""
    def gehe(knoten, pfad):
        if isinstance(knoten, dict):
            if knoten.get("_filtered") is True:
                return pfad, knoten.get("length")
            for schluessel, wert in knoten.items():
                treffer = gehe(wert, pfad + [schluessel])
                if treffer[0] is not None:
                    return treffer
        return None, None

    return gehe(inputs, [])


def _hole(inputs: dict, pfad: list):
    wert = inputs
    for schluessel in pfad:
        wert = wert[schluessel]
    return wert


def test_live_indicator_get_raw_blobs_liefert_den_vollstaendigen_string(protected_chart_state) -> None:
    """Nachweis, dass der Schalter am echten Blob greift: derselbe Input
    einmal gefiltert und einmal roh, die Laenge des rohen Strings gegen die
    `length` der gefilterten Antwort gehalten -- bitgleich, nicht
    'ungefaehr gleich lang'.

    Die Vorbedingung ist eine Study MIT langem String-Input; ein eingebauter
    Indikator wie `Volume` traegt keinen Blob, nur ein Pine-Skript.

    **Kulisse selbst angelegt (Nachtrag 03.08.2026).** Bis dahin haengte der
    Test den *vorgefundenen* Pine-Editor-Inhalt an den Chart und stand damit
    auf einer fremden Vorbedingung: er schlug fehl, sobald der Editor leer
    war (gemessen, `Cannot save empty source code`) -- also immer dann, wenn
    gerade niemand zufaellig ein Skript offen hatte. Jetzt laeuft er den
    regulaeren Produktweg `pine_create_editor_template` ->
    `pine_set_editor_source` -> `pine_compile_and_add_to_chart`, denselben
    wie die Pine-Live-Tests. `pine_create_editor_template` entbindet dabei
    zuverlaessig von einem gespeicherten Cloud-Skript (dort mehrfach
    gemessen) und bricht ab, statt fremde ungespeicherte Arbeit an einem
    gebundenen Skript anzutasten -- deshalb wird sein Ergebnis hier geprueft
    und nicht stillschweigend verworfen.

    `BLOB_SOURCE` ist mit Absicht laenger als noetig: der Blob ist eine
    kodierte Form des kompilierten Skripts und faellt kuerzer aus als der
    Quelltext (gemessen 30.07.2026: 1372 Zeichen Quelltext -> 838 Zeichen
    Blob). Ein Zweizeiler koennte unter `BLOB_THRESHOLD_CHARS` landen und
    den Pruefgegenstand unbelegt lassen.

    Laesst sich die Vorbedingung nicht herstellen, ist das ein Fehlschlag
    mit Begruendung, KEIN stiller Uebersprung: der Pruefgegenstand darf
    nicht unbewiesen bleiben.
    """

    async def scenario() -> tuple:
        indicator_id = None
        try:
            angelegt = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
            if not angelegt["ok"]:
                return angelegt, None, None
            gesetzt = await pine_source.pine_set_editor_source({"source": BLOB_SOURCE})
            if not gesetzt["ok"]:
                return gesetzt, None, None
            compiled = await pine_compile.pine_compile_and_add_to_chart({})
            added = (compiled.get("data") or {}).get("added_indicator_ids") or []
            if not added:
                return compiled, None, None
            indicator_id = added[0]
            gefiltert = await data_studies.indicator_chart_get_inputs({"indicator_id": indicator_id})
            roh = await data_studies.indicator_chart_get_inputs({"indicator_id": indicator_id, "raw_blobs": True})
            return compiled, gefiltert, roh
        finally:
            if indicator_id:
                await chart_manage_indicator.indicator_chart_remove_by_id(
                    {"indicator_id": indicator_id}
                )
            await connection.close_all()

    compiled, gefiltert, roh = asyncio.run(scenario())

    if gefiltert is None:
        pytest.fail(
            "Vorbedingung nicht herstellbar: die eigene Pine-Kulisse liess sich nicht an "
            f"den Chart haengen ({compiled}). Ohne eine Study mit langem String-Input "
            "laesst sich der Blob-Schalter nicht belegen -- ehrlich als Fehlschlag "
            "gemeldet statt stillschweigend uebersprungen."
        )

    assert gefiltert["ok"] is True, gefiltert
    assert roh["ok"] is True, roh
    assert gefiltert["data"]["blobs_filtered"] is True
    assert roh["data"]["blobs_filtered"] is False

    pfad, laenge = _finde_geblockten_input(gefiltert["data"]["inputs"])
    if pfad is None:
        pytest.fail(
            "Die angelegte Study traegt keinen String-Input ueber der Blob-Schwelle -- "
            f"ohne Blob ist der Schalter nicht belegbar. Inputs: {gefiltert['data']['inputs']}"
        )

    roher_wert = _hole(roh["data"]["inputs"], pfad)
    assert isinstance(roher_wert, str), (pfad, roher_wert)
    assert len(roher_wert) == laenge, (pfad, len(roher_wert), laenge)
    assert laenge > data_studies.BLOB_THRESHOLD_CHARS

    # Gegenrichtung: kurze Inputs sind in beiden Zustaenden identisch -- der
    # Schalter schaltet den Filter ab und veraendert sonst nichts.
    for schluessel, wert in gefiltert["data"]["inputs"].items():
        if schluessel == pfad[0]:
            continue
        assert roh["data"]["inputs"][schluessel] == wert, schluessel
