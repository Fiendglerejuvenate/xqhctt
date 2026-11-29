# free signals: https://194-242-56-10.sslip.io/m/gh
"""`pine_compile_and_add_to_chart`, `pine_get_compile_errors` -- Kernmine dieser Tool-Gruppe:
`has_errors` zaehlt NUR severity>=8 (Monaco-Error), nicht severity<8
(Warning/Info/Hint, z. B. die klassische Pine-v5-Veraltet-Warnung).

Ein echter severity-4-Marker ("Pine Script-Version 5 ist veraltet") ist
live nachgewiesen (23.07.2026, s. `pine_compile.py`-Moduldocstring +
`test_pine_live_smoke.py`) -- hier wird der FILTER selbst bewiesen, isoliert
vom TradingView-Netzwerkzugriff.

`pine_compile_and_add_to_chart` prueft zusaetzlich auf TradingViews "Ungespeicherte
Aenderungen"-Dialog (Kernmine: der Vorgabe-Knopf "Speichern" wuerde ein
gebundenes Cloud-Skript ueberschreiben, s. Moduldocstring) und ermittelt die
tatsaechliche Chart-Wirkung per Vorher-Nachher-Vergleich.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_common, pine_compile
from tools.contract import build_result


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_compile, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


# -- _summarize_markers: die Kernmine selbst, ohne Registry-Umweg -------------


def test_summarize_markers_zaehlt_severity_4_als_warnung_nicht_als_fehler() -> None:
    """Ein fehlerfreies Pine-v5-Skript mit der ueblichen Veraltet-Warnung
    (severity 4) meldet has_errors:false -- die woertliche Kernmine-Behauptung."""
    markers = [{"line": 1, "column": 1, "message": "Pine v5 ist veraltet", "severity": 4}]

    summary = pine_compile._summarize_markers(markers)

    assert summary["has_errors"] is False
    assert summary["error_count"] == 0
    assert summary["warning_count"] == 1
    assert summary["warnings"] == markers
    assert summary["errors"] == []


def test_summarize_markers_zaehlt_severity_8_als_fehler() -> None:
    markers = [{"line": 3, "column": 1, "message": "Undeclared identifier", "severity": 8}]

    summary = pine_compile._summarize_markers(markers)

    assert summary["has_errors"] is True
    assert summary["error_count"] == 1
    assert summary["errors"] == markers


def test_summarize_markers_trennt_gemischte_marker_korrekt() -> None:
    markers = [
        {"line": 1, "column": 1, "message": "veraltet", "severity": 4},
        {"line": 5, "column": 3, "message": "unbekannter Bezeichner", "severity": 8},
        {"line": 2, "column": 1, "message": "info", "severity": 2},
    ]

    summary = pine_compile._summarize_markers(markers)

    assert summary["has_errors"] is True
    assert summary["error_count"] == 1
    assert summary["warning_count"] == 2


def test_summarize_markers_leere_liste_ist_fehlerfrei() -> None:
    summary = pine_compile._summarize_markers([])
    assert summary["has_errors"] is False
    assert summary["error_count"] == 0
    assert summary["warning_count"] == 0


# -- Rot-Nachweis (manuell durchgefuehrt): MARKER_SEVERITY_ERROR
# auf einen Wert > 8 aendern (z. B. 999) faellt diesen Test rot, weil dann
# JEDER Marker als Warnung zaehlt -- inklusive severity 8. Wird nach dem
# Nachweis zurueckgebaut, kein Dauerzustand hier.


# -- pine_get_compile_errors -----------------------------------------------------------


def test_get_errors_liest_und_filtert_ueber_die_registry_funktion(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {
                "ok": True,
                "markers": [
                    {"line": 1, "column": 1, "message": "veraltet", "severity": 4},
                ],
            },
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_get_compile_errors({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["has_errors"] is False
    assert result["data"]["warning_count"] == 1


def test_get_errors_markers_unavailable(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": False, "reason": "no_model"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_get_compile_errors({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "no_model"


# -- pine_compile_and_add_to_chart: Kernmine "kein Tool darf versehentlich speichern" ----------

_STUDIES_UNCHANGED = [{"id": "9MwEkq", "name": "Volatility Bands Inc", "visible": True}]

# Ungebundene Editor-Session: `pine_compile_and_add_to_chart` liest den
# Bindungszustand seit dem 21.08.2026 VOR dem Klick, um den Cloud-Schreib-
# Nebeneffekt des "Dem Chart hinzufuegen"-Knopfes messen zu koennen. Ohne
# Bindung gibt es keine script_id -- die Bibliothek wird dann gar nicht erst
# gelesen, der Ablauf bleibt bis auf diese eine Antwort unveraendert.
_UNBOUND = {"ok": True, "bound": False, "script_id": None, "script_name": None}


def test_compile_klickt_button_und_liest_gefilterte_marker(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # read_chart_state (before)
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},  # click_compile
            {"ok": True, "present": False},  # is_unsaved_changes_dialog_open
            {"ok": True, "markers": [{"line": 1, "column": 1, "message": "veraltet", "severity": 4}]},  # get_markers
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # read_chart_state (after)
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["clicked"] is True
    assert result["data"]["has_errors"] is False
    assert result["data"]["chart_effect"] == "no_change_detected"
    assert result["side_effects"] == ["pine_editor_kompiliert"]


def test_compile_erkennt_neu_hinzugefuegte_studie(monkeypatch) -> None:
    after_studies = _STUDIES_UNCHANGED + [{"id": "NEU01", "name": "TV_MCP_TEST", "visible": True}]
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # before
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},
            {"ok": True, "studies": after_studies},  # after -- eine ID mehr
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["chart_effect"] == "study_added"
    assert result["data"]["added_indicator_ids"] == ["NEU01"]
    assert result["side_effects"] == ["pine_editor_kompiliert", "studie_hinzugefuegt"]
    assert result["warnings"] == []  # kein Laufzeitfehler -- kein stiller Ratsschlag


def test_compile_erkennt_aktualisierte_studie_ueber_geaenderten_namen(monkeypatch) -> None:
    before = [{"id": "9MwEkq", "name": "Alter Titel", "visible": True}]
    after = [{"id": "9MwEkq", "name": "Neuer Titel", "visible": True}]
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": before},
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},
            {"ok": True, "studies": after},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["chart_effect"] == "study_updated"
    assert result["data"]["updated_indicator_ids"] == ["9MwEkq"]
    assert result["side_effects"] == ["pine_editor_kompiliert", "studie_aktualisiert"]
    assert result["warnings"] == []


# -- pine_compile_and_add_to_chart: fragt den Laufzeit-Zustand NICHT ab -----------------------


def test_compile_fragt_den_laufzeit_zustand_nicht_ab(monkeypatch) -> None:
    """Waechter zur Festlegung vom 02.08.2026 (s. Moduldocstring
    `tools/pine_compile.py`): der Laufzeit-Zustand wird hier NICHT mehr
    gelesen. Ein Laufzeitfehler entsteht erst waehrend des Rechnens, und
    dafuer gibt es kein Fertig-Signal -- eine Abfrage an dieser Stelle
    muesste raten, wann sie fragt, und haette ihr Schweigen als Freibrief
    ausgegeben. Nachweis ueber die Attrappe: das Antwort-Skript endet nach
    dem Nachher-Zustand. Griffe `pine_compile_and_add_to_chart` doch noch
    einmal zu, liefe es in `ScriptedClient`s AssertionError 'keine Antwort
    mehr vorbereitet'. Zusaetzlich geprueft, dass der Laufzeit-Baustein in
    keinem abgesetzten Ausdruck vorkommt."""
    after_studies = _STUDIES_UNCHANGED + [{"id": "NEU01", "name": "TV_MCP_TEST", "visible": True}]
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},  # keine Compile-Marker -- Skript kompiliert sauber
            {"ok": True, "studies": after_studies},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["has_errors"] is False  # Kompilier-Marker bleiben unberuehrt
    assert result["warnings"] == [], result
    assert not any(".status()" in expression for expression in client.expressions)


def _unavailable_click_responses(reason: str) -> list:
    """Der Klick wird jetzt gepollt, solange der Knopf
    nicht klickbar ist -- ein durchgehend nicht klickbarer Knopf erzeugt
    deshalb `1 + COMPILE_BUTTON_POLL_ATTEMPTS` Versuche, nicht mehr genau
    einen. Gepollt wird ausschliesslich derselbe Baustein (s. Kernmine-Test
    unten)."""
    return [{"ok": True, "clicked": False, "reason": reason}] * (
        1 + pine_common.COMPILE_BUTTON_POLL_ATTEMPTS
    )


def test_compile_button_nicht_gefunden_meldet_ok_false_und_klickt_nichts_anderes(monkeypatch) -> None:
    """Kernmine: wird der gesuchte Button nicht gefunden, endet der Aufruf mit
    ok:false -- KEIN Fallback-Klick auf einen anderen Button. Nachgewiesen
    ueber die `evaluate()`-Ausdruecke: nach is_open, before_state und der
    Bindungsabfrage folgen
    ausschliesslich Wiederholungen DESSELBEN Klick-Bausteins (Warten ist kein
    Fallback), kein einziger anderer Ausdruck."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # before
            _UNBOUND,  # get_binding_state
            *_unavailable_click_responses("button_not_found"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "compile_button_unavailable"
    click_expressions = client.expressions[3:]
    assert len(click_expressions) == 1 + pine_common.COMPILE_BUTTON_POLL_ATTEMPTS, client.expressions
    assert set(click_expressions) == {pine_common.CLICK_COMPILE_EXPRESSION}, "Ausweich-Baustein benutzt"


def test_compile_button_deaktiviert_klickt_nichts(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            *_unavailable_click_responses("button_disabled"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "compile_button_unavailable"
    assert set(client.expressions[3:]) == {pine_common.CLICK_COMPILE_EXPRESSION}


# -- pine_compile_and_add_to_chart: Kernmine "Ungespeicherte Aenderungen"-Dialog nie mit "Speichern" --


def test_compile_ungespeicherte_aenderungen_dialog_wird_nur_mit_abbrechen_geschlossen(monkeypatch) -> None:
    """Kernmine: erscheint der Dialog, wird AUSSCHLIESSLICH 'Abbrechen'
    geklickt (ueber cancel_unsaved_changes_dialog -> data-qa-id='no-btn'),
    NIEMALS 'Speichern'. Nachgewiesen ueber die Aufrufreihenfolge: nach dem
    Dialog-Cancel-Call folgt kein weiterer Aufruf (kein Markerlesen, kein
    Chart-Vergleich) -- der Ablauf bricht sofort ab."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # before
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},  # click_compile
            {"ok": True, "present": True},  # is_unsaved_changes_dialog_open -- Dialog da
            {"ok": True, "closed": "clicked"},  # cancel_unsaved_changes_dialog -- NUR Abbrechen
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_block_add_to_chart"
    assert result["data"]["dialog_cancelled"] is True
    assert result["warnings"], result
    # 6 statt frueher 5: die Bindungsabfrage vor dem Klick kam dazu (Messung
    # des Cloud-Schreib-Nebeneffekts). Entscheidend bleibt, dass NACH dem
    # Dialog-Cancel nichts mehr folgt -- kein Markerlesen, kein Chart-Vergleich.
    assert len(client.expressions) == 6, client.expressions


def test_compile_dialog_pruefung_schlaegt_fehl_meldet_ok_false(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},
            {"ok": False, "reason": "exception", "error": "boom"},  # is_unsaved_changes_dialog_open scheitert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_dialog_check_failed"


# -- `clicked` ist in JEDEM Rueckgabepfad gesetzt ------------------------------
#
# Der Live-Test las `compile_result["data"]["clicked"]` vor jeder Statuspruefung
# und starb sporadisch am `KeyError`, weil vier Pfade das Feld nicht setzten.
# Die Registry-Zusage (`returns=`) verspricht es -- die Tests unten binden die
# Zusage an den Code, statt sie nur zu behaupten.


def test_compile_setzt_clicked_false_bei_nicht_oeffnendem_editor(monkeypatch) -> None:
    from tools import pine_common

    monkeypatch.setattr(pine_common, "OPEN_POLL_ATTEMPTS", 3)
    responses = [{"ok": True, "open": False}, {"ok": True}]  # is_editor_open, open_click
    responses += [{"ok": True, "open": False}] * 5  # Polls -- Editor bleibt zu
    client = ScriptedClient(responses)
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "editor_not_available"
    assert result["data"]["clicked"] is False, result


def test_compile_setzt_clicked_false_bei_klick_ausnahme(monkeypatch) -> None:
    """Ausnahme VOR dem Klickversuch (`attempted` fehlt) -- nichts ausgeloest."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # before
            _UNBOUND,  # get_binding_state
            {"ok": False, "reason": "exception", "error": "boom"},  # click_compile scheitert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "compile_click_exception"
    assert result["data"]["clicked"] is False, result


def test_compile_meldet_clicked_true_bei_ausnahme_nach_klickversuch(monkeypatch) -> None:
    """Ausnahme NACH `btn.click()` (`attempted:true`) -- konservativ
    `clicked:true`, weil die teurere Fehlannahme waere, es sei nichts
    ausgeloest worden (gleiche Abwaegung wie beim Feld `bound`)."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            {"ok": False, "reason": "exception", "error": "boom", "attempted": True},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "compile_click_exception"
    assert result["data"]["clicked"] is True, result


def test_compile_setzt_clicked_false_bei_nicht_klickbarem_button(monkeypatch) -> None:
    """`reason` bleibt erhalten -- `clicked` kommt dazu, ersetzt es nicht."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            *_unavailable_click_responses("button_disabled"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "compile_button_unavailable"
    assert result["data"]["clicked"] is False, result
    assert result["data"]["reason"] == "button_disabled", result


def test_compile_setzt_clicked_false_im_durchgereichten_verbindungsfehlschlag(monkeypatch) -> None:
    """Der Fehlschlag aus `resolve_chart_client` wird unveraendert
    durchgereicht -- bis auf `clicked`, das auch hier zugesichert bleibt."""
    passthrough = build_result(False, "no_tradingview_page", data={"detail": "keine Chartseite offen"})

    async def failing_resolver(overrides, *, config=None):
        return None, None, passthrough

    monkeypatch.setattr(pine_compile, "resolve_chart_client", failing_resolver)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "no_tradingview_page"
    assert result["data"]["clicked"] is False, result
    assert result["data"]["detail"] == "keine Chartseite offen", result


# -- Handlungshinweis nur am deaktivierten Knopf ------------------------------


def test_compile_deaktivierter_knopf_traegt_handlungshinweis(monkeypatch) -> None:
    """Live gemessen (26.07.2026): ein `disabled` Knopf kann
    daher ruehren, dass die letzte Quelltextaenderung in das Abkopplungsfenster
    nach einem vorangegangenen Compile fiel -- dann bleibt er DAUERHAFT
    deaktiviert (60 s durchgehend gemessen) und wird ausschliesslich durch ein
    erneutes `pine_set_editor_source` frei. Der Fehlschlag nennt diesen Weg, statt
    den Aufrufer mit einer blossen Absage stehen zu lassen."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            *_unavailable_click_responses("button_disabled"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["status"] == "compile_button_unavailable"
    assert pine_compile._DISABLED_BUTTON_HINT in result["warnings"], result
    assert "pine_set_editor_source" in pine_compile._DISABLED_BUTTON_HINT


def test_compile_hinweis_nur_bei_disabled_nicht_bei_fehlendem_knopf(monkeypatch) -> None:
    """Der Hinweis haengt am gemessenen Zustand, nicht am Fehlschlag an sich:
    ein FEHLENDER Knopf hat eine andere Ursache (Editor-Aufbau) --
    der Erholungsweg ueber `pine_set_editor_source` gilt dafuer nicht und wuerde in
    die Irre fuehren."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            *_unavailable_click_responses("button_not_found"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["status"] == "compile_button_unavailable"
    assert pine_compile._DISABLED_BUTTON_HINT not in result["warnings"], result
    assert len(result["warnings"]) == 1, result


# -- Compile-Fehler bedeuten ok:false ----------------------------------------
# Befund vom 21.08.2026: ein Skript mit fehlender schliessender Klammer lieferte
# ok:true / status ok bei has_errors:true und chart_effect "no_change_detected"
# -- das Skript kam nicht auf den Chart, obwohl die eigene Beschreibung ok:true
# ausdruecklich mit "kompiliert und auf dem Chart" belegt. `has_errors` allein
# wird ueberlesen.


def test_compile_meldet_ok_false_bei_compile_fehlern(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # before
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": [{"line": 5, "column": 1, "message": "Syntax error", "severity": 8}]},
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # after -- unveraendert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is False, result
    assert result["status"] == "compile_failed"
    assert result["data"]["has_errors"] is True
    assert result["data"]["error_count"] == 1
    assert result["data"]["clicked"] is True, "geklickt wurde trotzdem -- das bleibt ablesbar"
    assert result["warnings"], "der Grund muss benannt sein"


def test_compile_bleibt_ok_bei_reinen_warnungen(monkeypatch) -> None:
    """Gegenprobe zur Kernmine: eine Pine-v5-Veraltet-Warnung (severity 4)
    darf den Erfolg NICHT kippen -- sonst meldete jedes fehlerfreie v5-Skript
    einen Fehlschlag, und der ganze severity-Filter waere umsonst."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,  # get_binding_state
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": [{"line": 1, "column": 1, "message": "v5 veraltet", "severity": 4}]},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["warning_count"] == 1


# -- Der Cloud-Schreib-Nebeneffekt des "Dem Chart hinzufuegen"-Knopfes --------
# Befund vom 21.08.2026: bei GEBUNDENER Editor-Session schreibt TradingViews
# eigener Knopf den Editor-Inhalt zusaetzlich in die Cloud -- ueber vier
# Aufrufe stieg die Version von 11.0 auf 15.0, und der Cloud-Quelltext trug
# danach eine Aenderung, die nur im Editor stand. Wer testweise kompilierte,
# ueberschrieb seinen gespeicherten Stand, ohne es zu erfahren. Verhindern
# laesst sich das nicht -- also wird es gemessen und benannt.

_BOUND = {"ok": True, "bound": True, "script_id": "USER;x", "script_name": "Test-Strategie"}


def _listing(version: str) -> dict:
    return {"ok": True, "scripts": [{"id": "USER;x", "version": version, "modified": f"2026-08-21T10:0{version[0]}"}]}


def test_compile_meldet_den_cloud_schreibvorgang_als_nebenwirkung(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # before
            _BOUND,  # get_binding_state -- gebunden, also Bibliothek lesen
            _listing("11.0"),  # Revision VOR dem Klick
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},
            {"ok": True, "studies": _STUDIES_UNCHANGED},  # after
            _listing("12.0"),  # Revision NACH dem Klick -- gestiegen
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["cloud_saved"] is True
    assert "pine_skript_in_cloud_gespeichert" in result["side_effects"]
    assert any("Cloud" in w for w in result["warnings"]), result["warnings"]


def test_compile_meldet_cloud_saved_false_wenn_die_version_steht(monkeypatch) -> None:
    """Gegenprobe: bleibt die Revision stehen, wurde nichts ueberschrieben --
    dann darf auch keine Warnung erscheinen. Eine Warnung, die immer kommt,
    liest bald niemand mehr."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _BOUND,
            _listing("11.0"),
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            # Das VOLLE Poll-Fenster mit unveraenderter Revision: der Nachher-Wert
            # wird gepollt, weil die Cloud gemessen 2,02 s nachzieht (s.
            # CLOUD_REVISION_POLL_ATTEMPTS). Ein einzelner Blick wuerde hier eine
            # falsche Verneinung erzeugen -- genau der Grund fuer den Poll.
            *[_listing("11.0") for _ in range(pine_compile.CLOUD_REVISION_POLL_ATTEMPTS)],
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["cloud_saved"] is False
    assert "pine_skript_in_cloud_gespeichert" not in result["side_effects"]
    assert result["warnings"] == []


def test_compile_cloud_saved_ist_null_bei_ungebundener_session(monkeypatch) -> None:
    """null heisst "nicht feststellbar", nicht "nein": ohne Bindung gibt es
    kein Cloud-Skript, dessen Revision man vergleichen koennte. Die
    Unterscheidung muss ablesbar bleiben, sonst liest sich ein ungemessener
    Fall wie ein gemessener."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _UNBOUND,
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["cloud_saved"] is None
    assert result["warnings"] == []


def test_compile_cloud_saved_ist_null_wenn_die_bibliothek_danach_unlesbar_ist(monkeypatch) -> None:
    """Drei Faelle, die nicht dasselbe sind: gespeichert (true), nachweislich
    nicht gespeichert (false) und NICHT FESTSTELLBAR (null). Faellt der dritte
    auf `false` zusammen, liest sich ein ungemessener Fall wie eine Entwarnung
    -- und der Nutzer glaubt, sein gespeicherter Stand sei unangetastet."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _BOUND,
            _listing("11.0"),  # vorher lesbar -- sonst liefe die Messung gar nicht an
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            # Danach ist die Liste nicht mehr lesbar, das volle Fenster lang.
            *[{"ok": False} for _ in range(pine_compile.CLOUD_REVISION_POLL_ATTEMPTS)],
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["cloud_saved"] is None
    assert "pine_skript_in_cloud_gespeichert" not in result["side_effects"]


def test_compile_bricht_den_revisions_poll_ab_sobald_die_aenderung_steht(monkeypatch) -> None:
    """Der Poll darf das Fenster nicht absitzen -- sonst kostete jeder Compile
    mit Cloud-Schreibvorgang die volle Deckelzeit. Nachgewiesen ueber die
    Antwortliste: nur ZWEI Nachher-Lesungen sind vorbereitet, die zweite
    zeigt die Aenderung."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _BOUND,
            _listing("11.0"),
            {"ok": True, "clicked": True},
            {"ok": True, "present": False},
            {"ok": True, "markers": []},
            {"ok": True, "studies": _STUDIES_UNCHANGED},
            _listing("11.0"),  # erste Runde: noch nicht nachgezogen
            _listing("12.0"),  # zweite Runde: jetzt steht sie
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_compile.pine_compile_and_add_to_chart({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["data"]["cloud_saved"] is True
