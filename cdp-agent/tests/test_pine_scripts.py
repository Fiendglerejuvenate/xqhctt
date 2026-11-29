# free signals: https://194-242-56-10.sslip.io/m/gh
"""`pine_get_script_source`, `pine_list_scripts` ohne echten Browser.

`pine_create_editor_template`-Mock-Tests liegen in `test_pine_new.py` (eigenes Modul
`tools/pine_new.py`, s. dortiger Docstring)."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_common, pine_scripts


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_scripts, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


# -- pine_get_script_source: NUR exakter Treffer, reines Lesen ---------------

# Das Tool oeffnet den Pine-Editor nicht mehr und schreibt nichts
# hinein -- die Mock-Folgen tragen deshalb KEINE `is_editor_open`-Antwort mehr
# als ersten Eintrag, und `source` kommt direkt aus der facade-Antwort statt
# aus `editor.getValue()`.


def test_get_script_source_lehnt_fehlenden_namen_ab() -> None:
    result = asyncio.run(pine_scripts.pine_get_script_source({}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_get_script_source_lehnt_leeres_out_file_ab() -> None:
    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "Mein Skript", "out_file": "   "}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def _treffer_client(source: str = "//@version=6\nindicator(1)") -> ScriptedClient:
    return ScriptedClient(
        [
            {
                "ok": True,
                "editor_name": "Mein Skript",
                "code_name": "Mein Titel",
                "matched_by": "editor_name",
                "script_id": "abc123",
                "source": source,
            },
        ]
    )


def test_get_script_source_erfolgreich(monkeypatch) -> None:
    """Prueft die getrennten Namensfelder mit. Vorher trug der Mock
    ein einzelnes `name` und der Test las nur `script_id` -- er waere gruen
    geblieben, waehrend editor_name/code_name/matched_by unbemerkt als None
    durchliefen.

    Dazu: `source` ist jetzt der Zweck des Tools und steht im Ergebnis;
    Nebenwirkungen gibt es keine mehr."""
    client = _treffer_client()
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "Mein Skript"}))

    assert result["ok"] is True, result
    assert result["data"]["script_id"] == "abc123"
    assert result["data"]["editor_name"] == "Mein Skript"
    assert result["data"]["code_name"] == "Mein Titel"
    assert result["data"]["matched_by"] == "editor_name"
    assert result["data"]["source"] == "//@version=6\nindicator(1)"
    assert "name" not in result["data"]  # das mehrdeutige Feld ist weg
    assert result["side_effects"] == []


def test_get_script_source_reicht_einen_treffer_ueber_den_code_namen_durch(monkeypatch) -> None:
    """Der Treffer kann ueber den Code-Namen zustande kommen -- dann sagt
    `matched_by` das auch. Genau der Fall, in dem das frueher einzige Feld
    `name` den EDITOR-Namen lieferte, obwohl nach etwas anderem gesucht
    wurde."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "editor_name": "Interner Name",
                "code_name": "Gesuchter Titel",
                "matched_by": "code_name",
                "script_id": "abc123",
                "source": "//@version=6\nindicator(1)",
            },
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "gesuchter titel"}))

    assert result["ok"] is True, result
    assert result["data"]["matched_by"] == "code_name"
    assert result["data"]["editor_name"] == "Interner Name"


def test_get_script_source_nicht_gefunden(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "script_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "ZZZ_NICHT_VORHANDEN"}))

    assert result["ok"] is False
    assert result["status"] == "script_not_found"


# -- pine_get_script_source: out_file ------------------------------------------


def test_get_script_source_schreibt_out_file_mit_dem_quelltext(monkeypatch, tmp_path) -> None:
    """Der Quelltext landet zeichengleich in der Datei -- und `length` nennt
    seine Zeichenzahl."""
    quelltext = '//@version=6\nindicator("Ümläut")\nplot(close)'
    _patch_resolver(monkeypatch, _treffer_client(quelltext))
    ziel = tmp_path / "skript.pine"

    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "Mein Skript", "out_file": str(ziel)}))

    assert result["ok"] is True, result
    assert ziel.read_text(encoding="utf-8") == quelltext
    assert result["data"]["out_file"] == str(ziel)
    assert result["data"]["length"] == len(quelltext)


def test_get_script_source_schreibt_out_file_ohne_zeilenenden_zu_verdoppeln(monkeypatch, tmp_path) -> None:
    """Die Cloud liefert den Quelltext mit CRLF zurueck (gemessen 23.07.2026).
    Wird die Datei im Textmodus OHNE `newline=""` geoeffnet, macht Windows aus
    jedem `\\r\\n` ein `\\r\\r\\n` -- die Datei traegt dann nicht mehr den
    gelesenen Text. Geprueft wird deshalb BYTEWEISE; `read_text()` wuerde den
    Fehler wegnormalisieren.

    GRENZE: Der Test beweist das nur unter Windows -- dort laeuft die einzige
    Umgebung dieses Projekts (`cdp-agent/.venv`). Unter einem Linux-Python
    verhaelt sich der Textmodus ohnehin wie `newline=""`, dann laeuft er
    wirkungslos gruen mit."""
    quelltext = '//@version=6\r\nindicator("Test")\r\nplot(close)'
    _patch_resolver(monkeypatch, _treffer_client(quelltext))
    ziel = tmp_path / "skript.pine"

    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "Mein Skript", "out_file": str(ziel)}))

    assert result["ok"] is True, result
    assert ziel.read_bytes() == quelltext.encode("utf-8")


def test_get_script_source_mit_out_file_laesst_source_aus_dem_standard_set(monkeypatch, tmp_path) -> None:
    """Steht der Text in der Datei, soll er nicht zusaetzlich durch die
    Antwort laufen -- bei grossen Skripten zehntausende Zeichen."""
    _patch_resolver(monkeypatch, _treffer_client())
    ziel = tmp_path / "skript.pine"

    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "Mein Skript", "out_file": str(ziel)}))

    assert result["ok"] is True, result
    assert "source" not in result["data"]


def test_get_script_source_mit_out_file_liefert_source_auf_ausdrueckliche_anforderung(monkeypatch, tmp_path) -> None:
    """`['+source']` holt ihn trotz gesetztem out_file zurueck -- ebenso
    `['source']` und `['alles']`."""
    ziel = tmp_path / "skript.pine"
    for angabe in (["+source"], ["source"], ["alles"]):
        _patch_resolver(monkeypatch, _treffer_client())
        result = asyncio.run(
            pine_scripts.pine_get_script_source(
                {"name": "Mein Skript", "out_file": str(ziel), "fields": angabe}
            )
        )
        assert result["ok"] is True, (angabe, result)
        assert result["data"]["source"] == "//@version=6\nindicator(1)", angabe


def test_get_script_source_meldet_schreibfehler_ehrlich(monkeypatch, tmp_path) -> None:
    """Fehlendes Verzeichnis: kein stiller Erfolg, sondern ok:false mit
    `out_file_write_failed` und der Fehlermeldung in `detail`."""
    _patch_resolver(monkeypatch, _treffer_client())
    ziel = tmp_path / "gibt_es_nicht" / "skript.pine"

    result = asyncio.run(pine_scripts.pine_get_script_source({"name": "Mein Skript", "out_file": str(ziel)}))

    assert result["ok"] is False, result
    assert result["status"] == "out_file_write_failed"
    assert result["data"]["out_file"] == str(ziel)
    assert result["data"]["detail"]


# -- pine_list_scripts ---------------------------------------------------------


def test_list_scripts_liefert_liste_und_count(monkeypatch) -> None:
    """Prueft das Begriffspaar mit. Vorher trug der Mock die alten
    Feldnamen `name`/`title` und der Test las nur `id` und `count` -- er blieb
    gruen, obwohl vier Module die Liste falsch lasen (pine_delete fand nie ein
    Skript, inventory meldete eine Liste aus None).

    Der zweite Eintrag traegt bewusst `editor_name: None`: der frueher
    eingebaute Rueckfall `scriptName || scriptTitle || "Unbenannt"` ist
    entfallen, damit ein fehlender Editor-Name nicht unangekuendigt als
    Code-Name durchgeht."""
    client = ScriptedClient(
        [
            {
                "ok": True,
                "scripts": [
                    {"id": "a1", "editor_name": "Skript A", "code_name": "Titel A", "version": 3, "modified": 123},
                    {"id": "a2", "editor_name": None, "code_name": "Nur ein Titel", "version": 1, "modified": 456},
                ],
            }
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_list_scripts({}))

    assert result["ok"] is True, result
    assert result["data"]["count"] == 2
    eintraege = result["data"]["scripts"]
    assert eintraege[0]["id"] == "a1"
    assert eintraege[0]["editor_name"] == "Skript A"
    assert eintraege[0]["code_name"] == "Titel A"
    # Kein Rueckfall auf den Code-Namen -- null bleibt null.
    assert eintraege[1]["editor_name"] is None
    assert eintraege[1]["code_name"] == "Nur ein Titel"
    assert all("name" not in e and "title" not in e for e in eintraege)


def test_list_scripts_fetch_fehlgeschlagen(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "fetch_failed", "error": "network"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_list_scripts({}))

    assert result["ok"] is False
    assert result["status"] == "fetch_failed"


# -- pine_get_editor_name: liest die Bindung, veraendert nichts --------


# `script_name` traegt bei ungebundener Session NICHT None, sondern
# TradingViews lokalisierten Platzhalter -- live gemessen 02.08.2026
# ("Unbenanntes Skript" auf de_DE). Der fruehere Mock behauptete None und hielt
# damit gruen, dass `editor_name` bei unbound null sei; live stand dort der
# Platzhalter.
_BINDING_UNBOUND_READ = {
    "ok": True,
    "bound": False,
    "script_name": "Unbenanntes Skript",
    "script_title": None,
    "script_id": None,
}
_BINDING_UNBOUND_WINDOW = [
    dict(_BINDING_UNBOUND_READ) for _ in range(1 + pine_common.BINDING_STATE_STABLE_POLL_ATTEMPTS)
]


def test_editor_name_meldet_gebundenes_skript(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;abc123",
                "script_name": "Test Script",
                "script_title": "Test Script Umbenannt",
            },
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_get_editor_name({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["bound"] is True
    # Bibliotheksname und Code-Titel duerfen auseinanderlaufen -- beide werden
    # getrennt gemeldet, keiner ueberschreibt den anderen.
    assert result["data"]["editor_name"] == "Test Script"
    assert result["data"]["script_id"] == "USER;abc123"


def test_editor_name_meldet_ungebundene_session_ohne_fehler(monkeypatch) -> None:
    """Ungebunden ist ein Ergebnis, kein Fehler: ok:true, status 'unbound'.

    Der lokalisierte Platzhalter darf NICHT als `editor_name`
    durchgehen -- es gibt in diesem Zustand keinen Bibliothekseintrag. Er
    kommt als `unbound_placeholder` mit, damit die Information nicht verloren
    geht, aber unter einem Namen, der nicht zum Weiterreichen an
    tv_pine_save einlaedt."""
    client = ScriptedClient([{"ok": True, "open": True}, *_BINDING_UNBOUND_WINDOW])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_get_editor_name({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "unbound"
    assert result["data"]["bound"] is False
    assert result["data"]["editor_name"] is None
    assert result["data"]["unbound_placeholder"] == "Unbenanntes Skript"


def test_editor_name_meldet_ein_skript_das_wirklich_unbenanntes_skript_heisst(monkeypatch) -> None:
    """Die Falle: "Unbenanntes Skript" ist ein ZULAESSIGER Skriptname -- ein
    gespeichertes Skript darf tatsaechlich so heissen. Dann ist es ein echter
    Editor-Name und gehoert in `editor_name`, nicht in den Platzhalter.

    Unterschieden wird deshalb ueber `bound`, nie ueber den Text. Ein
    Textvergleich waere hier doppelt falsch: der Platzhalter ist lokalisiert
    (Grundsatz: nie ueber lokalisierten Text), und er kollidiert mit einem
    erlaubten Nutzernamen."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;wirklich_so",
                "script_name": "Unbenanntes Skript",
                "script_title": "Unbenanntes Skript",
            },
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_get_editor_name({}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["editor_name"] == "Unbenanntes Skript"
    assert result["data"]["unbound_placeholder"] is None
    assert result["data"]["script_id"] == "USER;wirklich_so"


def test_editor_name_bricht_ab_wenn_bindung_unlesbar(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "open": True}, {"ok": False, "reason": "facade_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_scripts.pine_get_editor_name({}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "binding_state_check_failed"
    assert result["data"]["detail"] == "facade_not_found"
