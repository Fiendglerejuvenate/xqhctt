# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Mock-Tests fuer `tv_dev_add_todo`.

Das Werkzeug fasst keinen Chart an -- es schreibt eine Projektdatei. Getestet wird deshalb gegen echte Dateien im `tmp_path` des
Tests, nicht gegen einen nachgebauten Dateizugriff: der Wert dieser Tests
liegt genau darin, dass Parsen, Anhaengen und Zeilenenden wirklich passieren.

Der Pfad kommt aus `config.resolve_project_file()`; die Tests setzen ihn ueber
die Umgebungsvariable, nicht ueber einen Funktionsparameter -- so laeuft
derselbe Weg wie im Betrieb. **Es gibt keine Vorgabe:** ohne Eintrag meldet
das Werkzeug `nicht_eingerichtet`, statt sich einen Pfad auszudenken.
"""

from __future__ import annotations

import asyncio

import pytest

from tools import dev

@pytest.fixture
def todo_datei(tmp_path, monkeypatch):
    """Zielpfad fuer die Aufgabenliste -- die Datei selbst existiert noch nicht."""
    pfad = tmp_path / "unterordner" / "todo.md"
    monkeypatch.setenv("TV_TODO_PATH", str(pfad))
    return pfad


# -- tv_dev_add_todo --------------------------------------------------------


def test_add_todo_legt_die_datei_an(todo_datei):
    ergebnis = asyncio.run(
        dev.dev_add_todo(
            {"titel": "Erster Fund", "beschreibung": "Was passiert ist.", "herkunft": "bt_pro_app_v1"}
        )
    )
    assert ergebnis["ok"] is True
    assert ergebnis["data"]["angelegt"] is True
    inhalt = todo_datei.read_text(encoding="utf-8")
    assert "— [Störung] Erster Fund" in inhalt
    assert "Was passiert ist." in inhalt
    assert "*Gemeldet aus: bt_pro_app_v1*" in inhalt


def test_add_todo_traegt_die_art_in_die_ueberschrift(todo_datei):
    """Die Art entscheidet, was aus dem Eintrag wird -- Fehlerticket, neues
    Werkzeug oder Zubau. Deshalb steht sie vorn und nicht im Fliesstext."""
    asyncio.run(
        dev.dev_add_todo({"titel": "T", "beschreibung": "B", "art": "erweiterung"})
    )
    assert "[Erweiterung] T" in todo_datei.read_text(encoding="utf-8")


def test_add_todo_art_vorgabe_ist_stoerung(todo_datei):
    ergebnis = asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B"}))
    assert ergebnis["data"]["art"] == "stoerung"
    assert "[Störung] T" in todo_datei.read_text(encoding="utf-8")


def test_add_todo_art_fehlt(todo_datei):
    asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B", "art": "fehlt"}))
    assert "[Fehlendes Werkzeug] T" in todo_datei.read_text(encoding="utf-8")


def test_add_todo_weist_unbekannte_art_ab(todo_datei):
    ergebnis = asyncio.run(
        dev.dev_add_todo({"titel": "T", "beschreibung": "B", "art": "wunschzettel"})
    )
    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "invalid_parameter"
    assert not todo_datei.exists()


def test_add_todo_setzt_das_datum_selbst(todo_datei):
    from datetime import date

    ergebnis = asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B"}))
    assert ergebnis["data"]["datum"] == date.today().isoformat()
    assert todo_datei.read_text(encoding="utf-8").startswith(
        f"## {date.today().isoformat()} — [Störung] T"
    )


def test_add_todo_haengt_an_und_loescht_nichts(todo_datei):
    todo_datei.parent.mkdir(parents=True, exist_ok=True)
    todo_datei.write_text("# Aufgaben\n\nEin redigierter Absatz.\n", encoding="utf-8")

    asyncio.run(dev.dev_add_todo({"titel": "Neu", "beschreibung": "Angehaengt."}))
    inhalt = todo_datei.read_text(encoding="utf-8")

    assert inhalt.startswith("# Aufgaben\n\nEin redigierter Absatz.\n")
    assert inhalt.index("Ein redigierter Absatz.") < inhalt.index("Neu")


def test_add_todo_trennt_vom_vorherigen_absatz(todo_datei):
    """Ohne Leerzeile klebte die Ueberschrift am letzten Satz und Markdown
    machte daraus keinen eigenen Abschnitt."""
    todo_datei.parent.mkdir(parents=True, exist_ok=True)
    todo_datei.write_text("Letzter Satz ohne Zeilenumbruch.", encoding="utf-8")

    asyncio.run(dev.dev_add_todo({"titel": "Neu", "beschreibung": "Text."}))
    assert "ohne Zeilenumbruch.\n\n## " in todo_datei.read_text(encoding="utf-8")


def test_add_todo_schreibt_lf_keine_crlf(todo_datei):
    """Die Zieldatei ist LF. Der Windows-Textmodus wuerde CRLF anhaengen und
    daraus ein Dokument mit zwei Sorten Zeilenenden machen (gemessen 18.08.2026)."""
    asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B", "herkunft": "H"}))
    assert b"\r\n" not in todo_datei.read_bytes()


def test_add_todo_ohne_herkunft_ohne_zeile(todo_datei):
    asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B"}))
    assert "Gemeldet aus" not in todo_datei.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "uebergabe",
    [
        {"beschreibung": "B"},
        {"titel": "", "beschreibung": "B"},
        {"titel": "   ", "beschreibung": "B"},
        {"titel": "T"},
        {"titel": "T", "beschreibung": "  "},
        {"titel": 1, "beschreibung": "B"},
        {"titel": "T", "beschreibung": "B", "herkunft": 5},
    ],
)
def test_add_todo_weist_unvollstaendige_eingaben_ab(todo_datei, uebergabe):
    ergebnis = asyncio.run(dev.dev_add_todo(uebergabe))
    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "invalid_parameter"
    assert not todo_datei.exists(), "eine abgewiesene Eingabe darf nichts schreiben"


def test_add_todo_meldet_die_nebenwirkung(todo_datei):
    """`side_effects` ist Kontrakt -- wer schreibt, sagt es im Ergebnis."""
    ergebnis = asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B"}))
    assert ergebnis["side_effects"] == ["todo_ergaenzt:todo.md"]


def test_add_todo_meldet_schreibfehler_statt_zu_werfen(tmp_path, monkeypatch):
    """Ein unbeschreibbares Ziel wird `ok: false` mit Grund, keine Ausnahme."""
    hindernis = tmp_path / "datei"
    hindernis.write_text("ich bin eine Datei, kein Ordner", encoding="utf-8")
    monkeypatch.setenv("TV_TODO_PATH", str(hindernis / "todo.md"))

    ergebnis = asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B"}))
    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "schreiben_fehlgeschlagen"
    assert ergebnis["data"]["grund"]


def test_add_todo_ohne_eintrag_schreibt_nichts(monkeypatch, tmp_path):
    """Ohne `TV_TODO_PATH` entsteht keine Datei irgendwo im Dateisystem."""
    monkeypatch.delenv("TV_TODO_PATH", raising=False)
    monkeypatch.setattr("config.ENV_FILE_CANDIDATES", ())
    monkeypatch.chdir(tmp_path)
    ergebnis = asyncio.run(dev.dev_add_todo({"titel": "T", "beschreibung": "B"}))
    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "nicht_eingerichtet"
    assert "TV_TODO_PATH" in ergebnis["data"]["grund"]
    assert list(tmp_path.iterdir()) == []
