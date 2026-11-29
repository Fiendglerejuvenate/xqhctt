# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`pine_code_name`: Code-Namen im Quelltext finden, lesen, ersetzen.

Kernpunkt (02.08.2026): die Deklaration wird GESUCHT, nicht an Zeile 2
erwartet -- der Vorgaenger scheiterte an jedem Skript mit Lizenzkopf, also
praktisch allen."""

from __future__ import annotations

from tools import pine_code_name

# TradingViews eigenes Template: Lizenzzeile, Copyright, Leerzeile,
# Versions-Pragma -- die Deklaration steht in Zeile 5, nicht in Zeile 2.
_TEMPLATE = (
    "// This Pine Script code is subject to the terms of the MPL 2.0\n"
    "// (c) Beispielautor\n"
    "\n"
    "//@version=6\n"
    'indicator("Test Script")\n'
    "plot(close)\n"
)


def test_liest_code_namen_hinter_lizenzkopf() -> None:
    assert pine_code_name.read_code_name(_TEMPLATE) == "Test Script"
    assert pine_code_name.declaration_line(_TEMPLATE) == 5


def test_liest_code_namen_in_zeile_2() -> None:
    quelle = '//@version=6\nstrategy("Alt", overlay=true)\nplot(close)\n'
    assert pine_code_name.read_code_name(quelle) == "Alt"
    assert pine_code_name.declaration_line(quelle) == 2


def test_ersetzt_nur_den_titel_und_laesst_alles_andere_zeichengleich() -> None:
    quelle = '//@version=6\nstrategy("Alt", overlay=true, margin_long=100)\nplot(close)\n'
    neu = pine_code_name.replace_code_name(quelle, "Neu")
    assert neu == '//@version=6\nstrategy("Neu", overlay=true, margin_long=100)\nplot(close)\n'


def test_ersetzt_hinter_lizenzkopf_ohne_die_uebrigen_zeilen_zu_beruehren() -> None:
    neu = pine_code_name.replace_code_name(_TEMPLATE, "Testscript V1")
    assert neu is not None
    assert pine_code_name.read_code_name(neu) == "Testscript V1"
    # Alle anderen Zeilen zeichengleich -- nur Zeile 5 unterscheidet sich.
    alt_zeilen = _TEMPLATE.splitlines()
    neu_zeilen = neu.splitlines()
    unterschiede = [i for i, (a, b) in enumerate(zip(alt_zeilen, neu_zeilen)) if a != b]
    assert unterschiede == [4]


def test_ohne_deklaration_kommt_none_statt_eines_treffers() -> None:
    quelle = "//@version=6\n// nur Kommentare\nplot(close)\n"
    assert pine_code_name.read_code_name(quelle) is None
    assert pine_code_name.replace_code_name(quelle, "Egal") is None
    assert pine_code_name.declaration_line(quelle) is None


def test_kommentierte_deklaration_zaehlt_nicht() -> None:
    """Eine auskommentierte Deklaration darf nicht getroffen werden -- sonst
    schriebe das Tool in einen Kommentar statt in den aktiven Aufruf."""
    quelle = '//@version=6\n// indicator("Auskommentiert")\nindicator("Echt")\nplot(close)\n'
    assert pine_code_name.read_code_name(quelle) == "Echt"
    assert pine_code_name.declaration_line(quelle) == 3


def test_anfuehrungszeichen_im_neuen_namen_werden_escaped() -> None:
    quelle = '//@version=6\nindicator("Alt")\n'
    neu = pine_code_name.replace_code_name(quelle, 'Mit "Zitat"')
    assert neu == '//@version=6\nindicator("Mit \\"Zitat\\"")\n'
    assert pine_code_name.read_code_name(neu) == 'Mit \\"Zitat\\"'


# --- Schreibweisen des Titels (18.08.2026) -------------------------------
# Pine behandelt '...' und "..." als gleichwertig und erlaubt den Titel auch
# als benannten Parameter. Vorher verlangte das Muster hart ein doppeltes
# Anfuehrungszeichen an erster Position -- beide anderen Faelle brachen mit
# code_name_not_found ab, obwohl der Titel dastand.


def test_liest_titel_in_einfachen_anfuehrungszeichen() -> None:
    """Gemessen am 18.08.2026 an `Volatility Bands Strategy v1`."""
    quelle = "//@version=6\nstrategy('Volatility Bands Strategy v1',  overlay = true)\nplot(close)\n"
    assert pine_code_name.read_code_name(quelle) == "Volatility Bands Strategy v1"
    assert pine_code_name.declaration_line(quelle) == 2


def test_ersetzt_titel_in_einfachen_anfuehrungszeichen_und_behaelt_die_zitatart() -> None:
    quelle = "//@version=6\nstrategy('Alt',  overlay = true)\n"
    neu = pine_code_name.replace_code_name(quelle, "volatility_bands_dws_v1")
    assert neu == "//@version=6\nstrategy('volatility_bands_dws_v1',  overlay = true)\n"


def test_liest_titel_als_benannten_parameter() -> None:
    """Gemessen am 16.08.2026 an `SMA Trend Strategy`."""
    quelle = '//@version=6\nstrategy(title="SMA Trend Strategy", overlay=true)\n'
    assert pine_code_name.read_code_name(quelle) == "SMA Trend Strategy"
    neu = pine_code_name.replace_code_name(quelle, "Neu")
    assert neu == '//@version=6\nstrategy(title="Neu", overlay=true)\n'


def test_findet_benannten_titel_auch_hinter_anderen_parametern() -> None:
    quelle = "//@version=6\nindicator(overlay = true, title = 'Spaeter Titel', shorttitle = 'ST')\n"
    assert pine_code_name.read_code_name(quelle) == "Spaeter Titel"
    neu = pine_code_name.replace_code_name(quelle, "Neu")
    assert neu == "//@version=6\nindicator(overlay = true, title = 'Neu', shorttitle = 'ST')\n"


def test_shorttitle_wird_nicht_fuer_den_titel_gehalten() -> None:
    """`shorttitle=` endet auf `title=` -- ohne Rueckschau im Muster wuerde
    das Tool den Kurznamen umbenennen statt den Titel."""
    quelle = "//@version=6\nindicator(shorttitle = 'ST', overlay = true)\n"
    assert pine_code_name.read_code_name(quelle) is None
    assert pine_code_name.replace_code_name(quelle, "Neu") is None


def test_positionaler_titel_hat_vorrang_vor_einem_spaeteren_title_parameter() -> None:
    """Steht der Titel positional, kann `title=` nicht mehr gemeint sein --
    ein `title` weiter hinten in der Zeile darf nicht gewinnen."""
    quelle = "//@version=6\nindicator('Echter Titel', overlay = true)\n"
    neu = pine_code_name.replace_code_name(quelle, "Neu")
    assert neu == "//@version=6\nindicator('Neu', overlay = true)\n"


def test_einfaches_anfuehrungszeichen_im_neuen_namen_wird_passend_escaped() -> None:
    """Escapt wird das Zeichen, das den String begrenzt -- das andere ist
    darin ein gewoehnliches Zeichen und bleibt unangetastet."""
    quelle = "//@version=6\nindicator('Alt')\n"
    assert pine_code_name.replace_code_name(quelle, "Anna's Trend") == "//@version=6\nindicator('Anna\\'s Trend')\n"
    assert pine_code_name.replace_code_name(quelle, 'Mit "Zitat"') == "//@version=6\nindicator('Mit \"Zitat\"')\n"


def test_crlf_zeilenenden_bleiben_erhalten() -> None:
    """Der Umweg ueber set_editor_source hat am 18.08.2026 CRLF gegen LF
    getauscht und damit einen Ganzdatei-Diff erzeugt -- das Ersetzen hier
    darf das nicht wiederholen."""
    quelle = "//@version=6\r\nstrategy('Alt', overlay = true)\r\nplot(close)\r\n"
    neu = pine_code_name.replace_code_name(quelle, "Neu")
    assert neu == "//@version=6\r\nstrategy('Neu', overlay = true)\r\nplot(close)\r\n"


def test_mehrzeilige_deklaration_wird_nicht_getroffen() -> None:
    """Der Titel muss auf der Zeile des Aufrufs schliessen. Ein Umbruch
    mittendrin bleibt unerkannt -- bewusste Grenze, sie steht in der
    Fehlermeldung der Tools."""
    quelle = "//@version=6\nstrategy(\n    'Umgebrochen', overlay = true)\n"
    assert pine_code_name.read_code_name(quelle) is None
