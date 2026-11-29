# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Auto-Erkennung — reines Pfad-Absuchen, damit voll mockbar (Stufe 4)."""

from __future__ import annotations

from browsers import (
    BROWSER_CATALOG,
    candidate_paths,
    detect_browsers,
    detect_path_for_key,
    looks_like_path,
    process_name_for_path,
)

WINDOWS_ENV = {
    "PROGRAMFILES": r"C:\Program Files",
    "PROGRAMFILES(X86)": r"C:\Program Files (x86)",
    "LOCALAPPDATA": r"C:\Users\tester\AppData\Local",
}

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BRAVE = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
VIVALDI = r"C:\Users\tester\AppData\Local\Vivaldi\Application\vivaldi.exe"


def _installed(*paths: str):
    present = set(paths)
    return lambda path: path in present


def test_kandidaten_decken_katalog_mal_wurzeln_ab() -> None:
    candidates = candidate_paths(WINDOWS_ENV)
    assert len(candidates) == len(BROWSER_CATALOG) * 3
    paths = {path for _key, path in candidates}
    # Die real gemessenen Installationsorte muessen dabei sein.
    assert {CHROME, BRAVE, EDGE, VIVALDI} <= paths


def test_ohne_wurzeln_gibt_es_keine_kandidaten() -> None:
    # Nicht-Windows oder abgeraeumte Umgebung: kein Absturz, nur kein Fund.
    assert candidate_paths({}) == []
    assert detect_browsers({}, _installed(CHROME)) == []


def test_genau_ein_treffer() -> None:
    found = detect_browsers(WINDOWS_ENV, _installed(BRAVE))
    assert [browser.key for browser in found] == ["brave"]
    assert found[0].path == BRAVE
    assert found[0].process_name == "brave.exe"


def test_mehrere_treffer_werden_alle_gemeldet() -> None:
    found = detect_browsers(WINDOWS_ENV, _installed(CHROME, BRAVE, EDGE))
    # Reihenfolge folgt dem Katalog, nicht dem Zufall des Dateisystems.
    assert [browser.key for browser in found] == ["chrome", "brave", "edge"]


def test_je_browser_nur_ein_fund() -> None:
    zweitkopie = r"C:\Users\tester\AppData\Local\Google\Chrome\Application\chrome.exe"
    found = detect_browsers(WINDOWS_ENV, _installed(CHROME, zweitkopie))
    assert len(found) == 1
    # Program Files gewinnt, weil es in PROGRAM_ROOTS vorne steht.
    assert found[0].path == CHROME


def test_pfad_zu_einem_schluessel_finden() -> None:
    assert detect_path_for_key("edge", WINDOWS_ENV, _installed(EDGE)) == EDGE
    assert detect_path_for_key("edge", WINDOWS_ENV, _installed(CHROME)) is None


def test_prozessname_aus_pfad() -> None:
    assert process_name_for_path(CHROME) == "chrome.exe"
    assert process_name_for_path("C:/Programme/Brave/BRAVE.EXE") == "brave.exe"


def test_schluessel_und_pfad_unterscheiden() -> None:
    assert looks_like_path(CHROME) is True
    assert looks_like_path("chrome.exe") is True
    assert looks_like_path("chrome") is False
    assert looks_like_path("brave") is False
