"""Die Auflösungskette: CLI-Flag > Prozess-Env > `.env` > Auto-Erkennung.

Jeder Uebergang wird einzeln nachgewiesen — es genuegt nicht, dass die oberste
Stufe gewinnt; jede muss die darunterliegende ueberschreiben.
"""

from __future__ import annotations

import os

import pytest

from config import (
    DEFAULT_CHART_URL,
    DEFAULT_DEBUG_PORT,
    BrowserConfig,
    ConfigError,
    apply_target_argument,
    load_config,
)
from tests.test_browsers import BRAVE, CHROME, EDGE, WINDOWS_ENV, _installed

ALL_THREE = _installed(CHROME, BRAVE, EDGE)
ONLY_BRAVE = _installed(BRAVE)


def _write_env_file(tmp_path, **values) -> tuple:
    path = tmp_path / ".env"
    path.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n", encoding="utf-8"
    )
    return (path,)


def _load(env=None, files=(), overrides=None, exists=ONLY_BRAVE) -> BrowserConfig:
    return load_config(
        overrides or {},
        env={**WINDOWS_ENV, **(env or {})},
        env_file_candidates=files,
        exists=exists,
    )


# -- Stufe 4: Auto-Erkennung -------------------------------------------------


def test_genau_ein_browser_laeuft_ohne_konfiguration() -> None:
    config = _load()
    assert config.browser == "brave"
    assert config.process_name == "brave.exe"
    assert config.browser_path == BRAVE
    assert config.debug_port == DEFAULT_DEBUG_PORT
    assert config.sources["browser"] == "auto-erkennung"


def test_mehrere_browser_ohne_variable_brechen_ab_statt_zu_raten() -> None:
    with pytest.raises(ConfigError) as excinfo:
        _load(exists=ALL_THREE)
    message = str(excinfo.value)
    # Liste des Gefundenen ...
    for key in ("chrome", "brave", "edge"):
        assert key in message
    assert CHROME in message
    # ... und der Name der zu setzenden Variablen.
    assert "TV_BROWSER" in message


def test_kein_browser_gefunden_nennt_die_variable() -> None:
    with pytest.raises(ConfigError, match="TV_BROWSER"):
        _load(exists=_installed())


# -- Stufe 3: .env ------------------------------------------------------------


def test_env_datei_schlaegt_die_auto_erkennung(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_BROWSER="chrome", TV_DEBUG_PORT="9333")
    config = _load(files=files, exists=ALL_THREE)
    assert config.browser == "chrome"
    assert config.debug_port == 9333
    assert config.sources["browser"] == ".env"
    assert config.sources["port"] == ".env"


def test_erste_vorhandene_env_datei_gewinnt(tmp_path) -> None:
    naeher = tmp_path / "app"
    naeher.mkdir()
    (naeher / ".env").write_text("TV_BROWSER=edge\n", encoding="utf-8")
    (tmp_path / ".env").write_text("TV_BROWSER=chrome\n", encoding="utf-8")
    config = _load(files=(naeher / ".env", tmp_path / ".env"), exists=ALL_THREE)
    assert config.browser == "edge"


def test_fehlende_env_datei_ist_kein_fehler(tmp_path) -> None:
    config = _load(files=(tmp_path / "gibt-es-nicht.env",))
    assert config.browser == "brave"
    assert config.sources["env_file"] == "keine"


# -- Stufe 2: Prozess-Env -----------------------------------------------------


def test_prozess_env_schlaegt_die_env_datei(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_BROWSER="chrome", TV_DEBUG_PORT="9333")
    config = _load(env={"TV_BROWSER": "edge", "TV_DEBUG_PORT": "9444"},
                   files=files, exists=ALL_THREE)
    assert config.browser == "edge"
    assert config.debug_port == 9444
    assert config.sources["browser"] == "prozess-env"


def test_leere_variable_zaehlt_nicht_als_gesetzt(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_BROWSER="chrome")
    config = _load(env={"TV_BROWSER": "   "}, files=files, exists=ALL_THREE)
    assert config.browser == "chrome"
    assert config.sources["browser"] == ".env"


# -- Stufe 1: CLI-Flag --------------------------------------------------------


def test_cli_flag_schlaegt_alles(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_BROWSER="chrome")
    config = _load(
        env={"TV_BROWSER": "edge", "TV_DEBUG_PORT": "9444"},
        files=files,
        overrides={"browser": "brave", "port": "9555", "profile": r"D:\tv-profil"},
        exists=ALL_THREE,
    )
    assert config.browser == "brave"
    assert config.debug_port == 9555
    assert config.profile == r"D:\tv-profil"
    assert config.sources == {
        "browser": "cli-flag",
        "profile": "cli-flag",
        "port": "cli-flag",
        "chart_url": "vorgabe",
        "chart_url_2": "nicht gesetzt",
        "target": "nicht gesetzt",
        "env_file": str(files[0]),
    }


def test_nicht_gesetzte_flags_fallen_durch(tmp_path) -> None:
    """argparse liefert None fuer nicht angegebene Flags — das darf nichts ueberschreiben."""
    files = _write_env_file(tmp_path, TV_BROWSER="chrome")
    config = _load(
        files=files,
        overrides={"browser": None, "port": None, "profile": None},
        exists=ALL_THREE,
    )
    assert config.browser == "chrome"
    assert config.sources["browser"] == ".env"


# -- Werte-Auflösung ----------------------------------------------------------


@pytest.mark.parametrize(
    "value,process_name", [("brave", "brave.exe"), ("EDGE", "msedge.exe")]
)
def test_schluessel_ergibt_prozessnamen(value, process_name) -> None:
    config = _load(env={"TV_BROWSER": value}, exists=ALL_THREE)
    assert config.process_name == process_name


def test_voller_pfad_wird_akzeptiert() -> None:
    config = _load(env={"TV_BROWSER": BRAVE}, exists=_installed(BRAVE))
    assert config.browser == BRAVE
    assert config.process_name == "brave.exe"
    assert config.browser_path == BRAVE


def test_unbekannter_schluessel_nennt_die_bekannten() -> None:
    with pytest.raises(ConfigError) as excinfo:
        _load(env={"TV_BROWSER": "safari"})
    message = str(excinfo.value)
    assert "TV_BROWSER" in message and "safari" in message
    assert "chrome" in message and "vivaldi" in message


def test_nicht_existierender_pfad_wird_gemeldet() -> None:
    fehlend = r"C:\Program Files\Nichts\nichts.exe"
    with pytest.raises(ConfigError) as excinfo:
        _load(env={"TV_BROWSER": fehlend})
    assert "keine vorhandene Datei" in str(excinfo.value)
    assert fehlend in str(excinfo.value)


def test_pfad_ohne_exe_wird_gemeldet() -> None:
    ordner = r"C:\Program Files\BraveSoftware\Brave-Browser\Application"
    with pytest.raises(ConfigError, match="keine .exe"):
        _load(env={"TV_BROWSER": ordner}, exists=_installed(ordner))


@pytest.mark.parametrize("value", ["abc", "70000", "0", "-1"])
def test_unbrauchbarer_port_nennt_die_variable(value) -> None:
    with pytest.raises(ConfigError, match="TV_DEBUG_PORT"):
        _load(env={"TV_DEBUG_PORT": value})


def test_profil_wird_durchgereicht(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_BROWSER_PROFILE=r"D:\tv-automation-profile")
    config = _load(files=files)
    assert config.profile == r"D:\tv-automation-profile"
    assert config.sources["profile"] == ".env"


def test_ohne_profil_bleibt_das_feld_leer() -> None:
    config = _load()
    assert config.profile is None
    assert config.sources["profile"] == "nicht gesetzt"


# -- Chart-URL ----------------------------------------------------------------


def test_chart_url_faellt_auf_die_allgemeine_chartseite_zurueck() -> None:
    config = _load()
    assert config.chart_url == DEFAULT_CHART_URL
    assert config.sources["chart_url"] == "vorgabe"


def test_chart_url_kommt_aus_der_env_datei(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_CHART_URL="https://www.tradingview.com/chart/ABCDEFGH/")
    config = _load(files=files)
    assert config.chart_url == "https://www.tradingview.com/chart/ABCDEFGH/"
    assert config.sources["chart_url"] == ".env"


def test_chart_url_cli_flag_schlaegt_env_datei(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_CHART_URL="https://www.tradingview.com/chart/ABCDEFGH/")
    config = _load(files=files, overrides={"chart_url": "https://www.tradingview.com/chart/ZZZZ/"})
    assert config.chart_url == "https://www.tradingview.com/chart/ZZZZ/"
    assert config.sources["chart_url"] == "cli-flag"


# -- zweites Layout (URL) -----------------------------------------------------


def test_chart_url_2_ist_ohne_konfiguration_leer() -> None:
    config = _load()
    assert config.chart_url_2 is None
    assert config.sources["chart_url_2"] == "nicht gesetzt"


def test_chart_url_2_kommt_aus_der_env_datei(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_DEV_CHART_URL_2="https://www.tradingview.com/chart/qRsTuVwX/")
    config = _load(files=files)
    assert config.chart_url_2 == "https://www.tradingview.com/chart/qRsTuVwX/"
    assert config.sources["chart_url_2"] == ".env"


def test_chart_url_2_prozess_env_schlaegt_die_env_datei(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_DEV_CHART_URL_2="https://www.tradingview.com/chart/ausDatei/")
    config = _load(env={"TV_DEV_CHART_URL_2": "https://www.tradingview.com/chart/ausEnv/"}, files=files)
    assert config.chart_url_2 == "https://www.tradingview.com/chart/ausEnv/"
    assert config.sources["chart_url_2"] == "prozess-env"


# -- TV_TARGET: zwei Browser in einer .env -------------------------------------

_BEIDE_SAETZE = dict(
    TV_BROWSER_PROFILE=r"D:\einfach",
    TV_DEBUG_PORT="9000",
    TV_CHART_URL="https://www.tradingview.com/chart/EINFACH/",
    TV_DEV_BROWSER_PROFILE=r"D:\dev",
    TV_DEV_DEBUG_PORT="9223",
    TV_DEV_CHART_URL="https://www.tradingview.com/chart/DEVDEV/",
    TV_PROD_BROWSER_PROFILE=r"D:\prod",
    TV_PROD_DEBUG_PORT="9222",
)


def test_ohne_target_gelten_die_einfachen_namen(tmp_path) -> None:
    config = _load(files=_write_env_file(tmp_path, **_BEIDE_SAETZE))
    assert (config.target, config.profile, config.debug_port) == (None, r"D:\einfach", 9000)
    assert config.chart_url == "https://www.tradingview.com/chart/EINFACH/"


def test_target_dev_liest_den_dev_satz(tmp_path) -> None:
    config = _load(files=_write_env_file(tmp_path, TV_TARGET="dev", **_BEIDE_SAETZE))
    assert (config.target, config.profile, config.debug_port) == ("dev", r"D:\dev", 9223)
    assert config.chart_url == "https://www.tradingview.com/chart/DEVDEV/"


def test_target_prod_liest_den_prod_satz_ohne_chart_url(tmp_path) -> None:
    config = _load(files=_write_env_file(tmp_path, TV_TARGET="prod", **_BEIDE_SAETZE))
    assert (config.target, config.profile, config.debug_port) == ("prod", r"D:\prod", 9222)
    assert config.chart_url == DEFAULT_CHART_URL


def test_prozess_env_target_schlaegt_die_env_datei(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_TARGET="dev", **_BEIDE_SAETZE)
    config = _load(env={"TV_TARGET": "prod"}, files=files)
    assert config.debug_port == 9222


def test_target_ohne_port_ist_ein_fehler_mit_variablenname(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_TARGET="dev", TV_DEV_BROWSER_PROFILE=r"D:\dev", TV_DEBUG_PORT="9222")
    with pytest.raises(ConfigError, match="TV_DEV_DEBUG_PORT"):
        _load(files=files)


def test_target_ohne_profil_ist_ein_fehler_mit_variablenname(tmp_path) -> None:
    files = _write_env_file(tmp_path, TV_TARGET="prod", TV_PROD_DEBUG_PORT="9222")
    with pytest.raises(ConfigError, match="TV_PROD_BROWSER_PROFILE"):
        _load(files=files)


def test_unbekanntes_target_ist_ein_fehler(tmp_path) -> None:
    with pytest.raises(ConfigError, match="TV_TARGET"):
        _load(files=_write_env_file(tmp_path, TV_TARGET="test"))


def test_apply_target_argument_setzt_die_prozess_env(monkeypatch) -> None:
    monkeypatch.delenv("TV_TARGET", raising=False)
    apply_target_argument("prod")
    assert os.environ["TV_TARGET"] == "prod"
    monkeypatch.delenv("TV_TARGET")


def test_apply_target_argument_lehnt_unbekannten_wert_ab() -> None:
    with pytest.raises(ConfigError, match="--tv-target"):
        apply_target_argument("test")


def test_env_datei_kandidaten_haengen_am_modulpfad() -> None:
    """Die `.env` wird relativ zum Anwendungsverzeichnis gesucht, nicht zum cwd.

    Sonst haette derselbe Aufruf je nach Startverzeichnis ein anderes Ergebnis —
    und ein vom Agenten gestarteter MCP-Server startet irgendwo.
    """
    from config import APP_DIR, ENV_FILE_CANDIDATES

    assert ENV_FILE_CANDIDATES == (APP_DIR / ".env", APP_DIR.parent / ".env")
    assert APP_DIR.name == "cdp-agent"
