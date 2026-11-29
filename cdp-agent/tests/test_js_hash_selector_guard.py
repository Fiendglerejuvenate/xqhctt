# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Waechter gegen rotierte CSS-Modul-Build-Hash-Selektoren in `cdp/js/*.js`.

Reine Textpruefung, keine Live-Umgebung -- fing zwei bestehende Stellen ab
(`pine_editor_close.js` -> `.buttons-IedWfkri`, `watchlist_new_list_type_
name.js` -> `input.input-H0xdCnFS`), beide inzwischen auf strukturelle bzw.
`data-qa-id`-Anker umgestellt. CSS-Module haengen an jede generierte Klasse
einen Build-Hash an (`originalName-HASH`) -- der Hash rotiert bei jedem
TradingView-Deploy unbemerkt, waehrend der Originalname meist stabil bleibt.

Der Hash wird ueber die Form seines Suffix erkannt (Ziffer, Unterstrich oder
gemischte Gross-/Kleinschreibung) -- keine feste Wort- oder Dateiliste, die
bei neuen Bausteinen nachgepflegt werden muesste. Kommentare (`/* */` und
`//`) werden vor der Pruefung entfernt, sonst schlaegt der Waechter auf den
Messbelegen in `watchlist_active_list_name.js` an (dort stehen alte und neue
Hash-Namen bewusst im Kommentartext).

Erste Fassung liess `ITRSDHoo` durch (Gegenprobe vom 28.07.2026): die
Schwelle "mindestens zwei Gross-/Kleinschreibungswechsel"
verlangte zwei Wechsel auf kurzer Strecke, `ITRSDHoo` hat aber nur einen
(`H`->`o`, sonst durchgehend Grossschreibung). Der Rot-Nachweis beim Bau lief
mit `.demoRow-Ab3xZq9K` -- der traegt zwei Ziffern und faellt schon ueber die
Ziffer-Regel, nicht ueber die Gross-/Kleinschreibung. Geprueft war damit der
leichteste Fall, nicht der schwerste. Die Schwelle ist jetzt "mindestens ein
Gross- UND ein Kleinbuchstabe im Suffix" (kein Mindestwechsel mehr) -- jeder
der zehn live gemessenen Hashes (`KNOWN_HASH_SUFFIXES`
unten) traegt das, kein sprechender Klassenname im Bestand (`editor`,
`container`, `spinner`) ist gemischt geschrieben.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from cdp.js_loader import JS_DIR

# Entfernt sowohl Block- (`/* ... */`) als auch Zeilenkommentare (`// ...`).
# Kein `//` innerhalb von String-Literalen in den JS-Bausteinen (geprueft --
# die Bausteine sind kurz und schreiben Kommentare nie in Strings).
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"//.*")

# Eine CSS-Klasse als Selektor: `.name-SUFFIX` oder `tag.name-SUFFIX`,
# SUFFIX ist die zu bewertende Build-Hash-Kandidatin. Attribut-Selektoren
# (`[data-symbol-full]`, `[class^="titleRow-"]`) haben kein fuehrendes `.`
# vor dem Namen und treffen dieses Muster nicht.
_CLASS_SELECTOR = re.compile(r"\.([A-Za-z][A-Za-z0-9]*)-([A-Za-z0-9_]{6,10})\b")

# Suffix "sieht aus wie ein Build-Hash": enthaelt eine Ziffer, einen
# Unterstrich, oder mischt Gross- und Kleinschreibung (mindestens ein
# Gross- UND ein Kleinbuchstabe) -- sprechende Klassennamen im Bestand
# (`container`, `spinner`, `editor`) sind durchgehend kleingeschrieben.
def _looks_like_hash(suffix: str) -> bool:
    if any(ch.isdigit() for ch in suffix) or "_" in suffix:
        return True
    has_upper = any(ch.isupper() for ch in suffix)
    has_lower = any(ch.islower() for ch in suffix)
    return has_upper and has_lower


def _strip_comments(source: str) -> str:
    without_blocks = _BLOCK_COMMENT.sub("", source)
    return _LINE_COMMENT.sub("", without_blocks)


def find_hash_class_selectors(source: str) -> list[str]:
    """Liefert alle Hash-verdaechtigen Klassen-Selektoren im Code (ohne Kommentare)."""
    code = _strip_comments(source)
    return [
        f".{name}-{suffix}"
        for name, suffix in _CLASS_SELECTOR.findall(code)
        if _looks_like_hash(suffix)
    ]


def _all_js_files() -> list[Path]:
    return sorted(JS_DIR.glob("*.js"))


@pytest.mark.parametrize("js_file", _all_js_files(), ids=lambda p: p.name)
def test_kein_js_baustein_traegt_einen_hash_klassen_selektor_im_code(js_file: Path) -> None:
    source = js_file.read_text(encoding="utf-8")
    hits = find_hash_class_selectors(source)
    assert hits == [], f"{js_file.name} traegt (vermutlich) einen Build-Hash-Selektor: {hits}"


# -- Der Waechter selbst: erkennt er ueberhaupt einen Hash, und uebersieht er ihn im Kommentar? --

# Jeder Build-Hash-Suffix hier wurde real live gegen TradingView gemessen --
# keine erfundene Stichprobe, sondern die einzige echte, die existiert.
# `ITRSDHoo` (der Pine-Dialog-
# Button-Container, `.buttons-ITRSDHoo`) ist der Fall, den die erste Fassung
# der Heuristik durchliess (s. Moduldocstring).
KNOWN_HASH_SUFFIXES = (
    "IedWfkri",  # pine_editor_close.js, alter Container-Hash
    "H0xdCnFS",  # watchlist_new_list_type_name.js, alter Input-Hash
    "cxaTnjzs",  # watchlist_active_list_name.js, alter titleRow-Hash
    "zDcxZk2G",  # watchlist_active_list_name.js, neuer titleRow-Hash
    "k2RBvLVM",  # watchlist_add_symbol_type.js, alter search-Hash
    "lANubSc2",  # watchlist_add_symbol_type.js, neuer search-Hash (1/2)
    "MslQqvS6",  # watchlist_add_symbol_type.js, neuer search-Hash (2/2)
    "ITRSDHoo",  # pine_editor_close.js, neuer Container-Hash
    "kjRfTlfx",  # TradingViews eigene lightButton-Klasse (Rang-Beleg-Messung)
    "Ab3xZq9K",  # Wegwerf-Hash aus dem urspruenglichen Rot-Nachweis
)

# Sprechende, stabile Klassennamen im Bestand -- duerfen nie anschlagen.
KNOWN_SPRECHENDE_SELEKTOREN = (".pine-editor", ".monaco-editor", ".chart-container", ".tv-spinner")


@pytest.mark.parametrize("suffix", KNOWN_HASH_SUFFIXES)
def test_waechter_erkennt_jeden_live_gemessenen_hash(suffix: str) -> None:
    assert _looks_like_hash(suffix), f"{suffix!r} wird NICHT als Hash erkannt"


@pytest.mark.parametrize("selector", KNOWN_SPRECHENDE_SELEKTOREN)
def test_waechter_erkennt_sprechende_selektoren_nicht_als_hash(selector: str) -> None:
    code = f'document.querySelector("{selector}");'
    assert find_hash_class_selectors(code) == []


def test_waechter_erkennt_bekannte_hash_muster_im_code() -> None:
    code = 'const c = dialog.querySelector(".buttons-IedWfkri");'
    assert find_hash_class_selectors(code) == [".buttons-IedWfkri"]


def test_waechter_ignoriert_denselben_hash_im_kommentar() -> None:
    code = '/* frueher .buttons-IedWfkri, jetzt strukturell */\nconst x = 1;'
    assert find_hash_class_selectors(code) == []

    code_line_comment = '// alter Hash: .input-H0xdCnFS\nconst y = 2;'
    assert find_hash_class_selectors(code_line_comment) == []


def test_waechter_schlaegt_nicht_auf_attribut_selektoren_an() -> None:
    code = """
    document.querySelector('[data-symbol-full]');
    document.querySelector('[aria-keyshortcuts="Ctrl+O"]');
    document.querySelector('[class^="titleRow-"]');
    """
    assert find_hash_class_selectors(code) == []
