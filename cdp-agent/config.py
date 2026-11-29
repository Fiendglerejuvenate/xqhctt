# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Browser, Profil und Debug-Port — die einzige Stelle, die diese Werte aufloest.

Auflösungskette, hoechste Priorität zuerst:

    1. CLI-Flag        --browser / --profile / --port
    2. Prozess-Env     beim MCP der `env`-Block des Server-Eintrags
    3. `.env`          im Anwendungsverzeichnis oder eine Ebene darueber
    4. Auto-Erkennung  bekannte Installationspfade absuchen

Zwei Browser in einer `.env`: Ist `TV_TARGET` gesetzt (`dev` oder `prod`),
gelten fuer Profil, Port und Chart-URL die Variablen dieses Satzes
(`TV_DEV_*` bzw. `TV_PROD_*`) statt der einfachen Namen. Ohne `TV_TARGET`
gelten die einfachen Namen -- wer nur einen Browser betreibt, merkt von der
Aufteilung nichts. `TV_TARGET` kommt aus Prozess-Env oder `.env`; beide
Huellen setzen es ueber `--tv-target` mit `apply_target_argument()`.

Kein anderes Modul liest `TV_*` — sonst gibt es zwei Wahrheiten und die
Aufloesung driftet auseinander. Auch die Huellen nicht: Stufe 3 wird hier
geladen, nicht im Einstiegspunkt. Das ist die schaerfere Lesart der Fussangel
aus — ein vom Agenten gestarteter MCP-Server erbt die `.env` des Projekts
nicht, und wenn beide Huellen sie selbst laden muessten, koennte eine es
vergessen. Hier kann sie es nicht.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Optional

from dotenv import dotenv_values

from browsers import (
    BROWSER_CATALOG,
    BROWSER_KEYS,
    detect_browsers,
    detect_path_for_key,
    looks_like_path,
    process_name_for_path,
)

DEFAULT_DEBUG_PORT = 9222

# Vorgabe fuer die Chart-URL: die allgemeine Chart-Seite ohne
# festes Layout. Wer ein bestimmtes Layout will, setzt TV_CHART_URL.
DEFAULT_CHART_URL = "https://www.tradingview.com/chart/"

# Feldname in der Auflösung -> Name der Umgebungsvariablen (ohne TV_TARGET).
VARIABLES = {
    "browser": "TV_BROWSER",
    "profile": "TV_BROWSER_PROFILE",
    "port": "TV_DEBUG_PORT",
    "chart_url": "TV_CHART_URL",
}

TARGET_VARIABLE = "TV_TARGET"
TARGETS = ("dev", "prod")

# Zweites Layout fuer ausdruecklich freigegebene Messungen -- gehoert immer
# zum Entwicklungssatz, unabhaengig von TV_TARGET.
CHART_URL_2_VARIABLE = "TV_DEV_CHART_URL_2"


def _variables_for(target: Optional[str]) -> dict[str, str]:
    """Variablennamen je Feld fuer den gewaehlten Satz.

    `prod` kennt keine Chart-URL: `/chart/` leitet dort auf das zuletzt
    gebundene Layout weiter, eine feste Vorgabe braucht es nicht.
    """
    if target is None:
        return dict(VARIABLES)
    prefix = f"TV_{target.upper()}_"
    names = {
        "browser": VARIABLES["browser"],
        "profile": f"{prefix}BROWSER_PROFILE",
        "port": f"{prefix}DEBUG_PORT",
    }
    if target == "dev":
        names["chart_url"] = "TV_DEV_CHART_URL"
    return names


def apply_target_argument(value: Optional[str]) -> None:
    """Setzt `TV_TARGET` fuer diesen Prozess aus dem Huellen-Argument `--tv-target`.

    Die Prozess-Env ist Stufe 2 der Kette und schlaegt damit die `.env`. Ein
    unbekannter Wert ist ein Fehler, kein stiller Rueckfall auf `dev`.
    """
    if value is None:
        return
    if value not in TARGETS:
        raise ConfigError(f"--tv-target '{value}' ist unbekannt -- erlaubt: {', '.join(TARGETS)}")
    os.environ[TARGET_VARIABLE] = value

# Anwendungsverzeichnis ist `cdp-agent/`; eine Ebene darueber liegt die `.env`
# des Projekts, in der auch Git-Identität und APP_VERSION stehen.
APP_DIR = Path(__file__).resolve().parent
ENV_FILE_CANDIDATES = (APP_DIR / ".env", APP_DIR.parent / ".env")

class ConfigError(ValueError):
    """Unbrauchbare Konfiguration — nennt immer die betroffene Variable."""


@dataclass(frozen=True)
class BrowserConfig:
    """Die aufgeloeste Konfiguration samt Herkunft jedes Werts."""

    browser: str
    process_name: str
    debug_port: int
    browser_path: Optional[str] = None
    profile: Optional[str] = None
    chart_url: str = DEFAULT_CHART_URL
    # Zweites Layout (volle URL) -- optional, ohne Vorgabe: nur Live-Tests
    # lesen dieses Feld. Fehlt der Schluessel, ueberspringen sie sich.
    chart_url_2: Optional[str] = None
    target: Optional[str] = None
    sources: dict[str, str] = field(default_factory=dict)


def _read_env_file(candidates=ENV_FILE_CANDIDATES) -> tuple[dict, Optional[Path]]:
    """Liest die erste vorhandene `.env` — ohne die Prozess-Umgebung anzufassen."""
    for path in candidates:
        if path.is_file():
            values = {key: value for key, value in dotenv_values(path).items() if value}
            return values, path
    return {}, None


# Projektdateien, mit denen Werkzeuge arbeiten -- Feldname -> Umgebungsvariable.
#
# **Es gibt keine Vorgabe.** Wer eine dieser Dateien benutzen will, traegt den
# Pfad in die `.env` ein; steht dort nichts, ist das ein Fehler mit Namen der
# Variablen und kein stillschweigend eingesetzter Ersatzwert. Ein erfundener
# Pfad wuerde sonst irgendwo eine Datei anlegen, die niemand sucht.
PROJECT_FILES = {
    "todo": "TV_TODO_PATH",
    "screenshot_dir": "TV_SCREENSHOT_DIR",
}


def resolve_project_file(
    name: str,
    *,
    process_env: Optional[Mapping[str, str]] = None,
    env_file_candidates=None,
) -> Path:
    """Loest eine Projektdatei auf: Prozess-Env, dann `.env`. Sonst `ConfigError`.

    Dieselben Stufen wie bei den Browser-Werten, nur ohne CLI-Stufe -- diese
    Pfade sind Einrichtung, kein Aufrufparameter. Ob die Datei existiert,
    entscheidet hier nichts: das schreibende Werkzeug legt sie an, das lesende
    meldet ihr Fehlen als Grund. Zurueck kommt immer ein absoluter Pfad.
    """
    if name not in PROJECT_FILES:
        raise ConfigError(f"Unbekannte Projektdatei '{name}'")
    variable = PROJECT_FILES[name]

    umgebung = os.environ if process_env is None else process_env
    roh = umgebung.get(variable)
    if not (roh and str(roh).strip()):
        # Kandidaten erst hier holen, nicht als Vorgabewert im Kopf: der waere
        # beim Import gebunden und liesse sich in Tests nicht mehr austauschen.
        kandidaten = ENV_FILE_CANDIDATES if env_file_candidates is None else env_file_candidates
        aus_datei, _ = _read_env_file(kandidaten)
        roh = aus_datei.get(variable)

    if not (roh and str(roh).strip()):
        raise ConfigError(
            f"{variable} ist nicht gesetzt -- den Pfad in die .env eintragen"
        )
    return Path(str(roh).strip()).expanduser().resolve()


def _pick(
    name: str,
    overrides: Mapping[str, object],
    process_env: Mapping[str, str],
    file_env: Mapping[str, str],
    variable: Optional[str] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Die ersten drei Stufen der Kette; liefert (Wert, Herkunft).

    Ohne `variable` (Feld hat im gewaehlten Satz keine Variable) zaehlt nur
    das CLI-Flag.
    """
    layers = (
        (overrides.get(name), "cli-flag"),
        (process_env.get(variable) if variable else None, "prozess-env"),
        (file_env.get(variable) if variable else None, ".env"),
    )
    for value, source in layers:
        if value is not None and str(value).strip():
            return str(value).strip(), source
    return None, None


def _resolve_port(raw: Optional[str], source: Optional[str], variable: str) -> tuple[int, str]:
    if raw is None:
        return DEFAULT_DEBUG_PORT, "vorgabe"
    try:
        port = int(raw)
    except ValueError:
        raise ConfigError(f"{variable}='{raw}' ist keine Zahl") from None
    if not 1 <= port <= 65535:
        raise ConfigError(f"{variable}={port} liegt ausserhalb von 1..65535")
    return port, source or "vorgabe"


def _resolve_given_browser(value: str, env, exists) -> tuple[str, str, Optional[str]]:
    """Loest einen gesetzten `TV_BROWSER`-Wert auf: (Anzeige, Prozessname, Pfad)."""
    key = value.lower()
    if key in BROWSER_CATALOG:
        return key, BROWSER_CATALOG[key][0], detect_path_for_key(key, env, exists)

    if looks_like_path(value):
        check = exists or (lambda path: Path(path).is_file())
        if not check(value):
            raise ConfigError(
                f"{VARIABLES['browser']}='{value}' zeigt auf keine vorhandene Datei"
            )
        if not value.lower().endswith(".exe"):
            raise ConfigError(
                f"{VARIABLES['browser']}='{value}' ist keine .exe"
            )
        return value, process_name_for_path(value), value

    raise ConfigError(
        f"{VARIABLES['browser']}='{value}' ist weder ein bekannter Schluessel "
        f"({', '.join(BROWSER_KEYS)}) noch ein Pfad auf eine .exe"
    )


def _autodetect_browser(env, exists) -> tuple[str, str, str]:
    """Stufe 4 — genau ein Fund wird genommen, mehrere sind ein Fehler."""
    found = detect_browsers(env, exists)
    if not found:
        raise ConfigError(
            "Kein Chromium-Browser an den bekannten Installationspfaden gefunden "
            f"(gesucht: {', '.join(BROWSER_KEYS)}). Bitte {VARIABLES['browser']} auf "
            "einen Schluessel oder den vollen Pfad zur .exe setzen."
        )
    if len(found) > 1:
        liste = "; ".join(f"{browser.key} ({browser.path})" for browser in found)
        raise ConfigError(
            f"Mehrere Browser gefunden: {liste}. Bitte {VARIABLES['browser']} setzen "
            "— es wird bewusst nicht geraten, weil ein falsch gewaehlter Browser erst "
            "am fehlenden Login auffiele."
        )
    single = found[0]
    return single.key, single.process_name, single.path


def _resolve_target(process_env: Mapping[str, str], file_env: Mapping[str, str]) -> Optional[str]:
    """`TV_TARGET` aus Prozess-Env, sonst `.env`; `None`, wenn nicht gesetzt."""
    for raw in (process_env.get(TARGET_VARIABLE), file_env.get(TARGET_VARIABLE)):
        if raw is not None and str(raw).strip():
            value = str(raw).strip().lower()
            if value not in TARGETS:
                raise ConfigError(
                    f"{TARGET_VARIABLE}='{raw}' ist unbekannt -- erlaubt: {', '.join(TARGETS)}"
                )
            return value
    return None


def load_config(
    overrides: Optional[Mapping[str, object]] = None,
    *,
    env: Optional[Mapping[str, str]] = None,
    env_file_candidates=ENV_FILE_CANDIDATES,
    exists: Optional[Callable[[str], bool]] = None,
) -> BrowserConfig:
    """Loest Browser, Profil und Port ueber alle vier Stufen auf."""
    overrides = overrides or {}
    process_env = os.environ if env is None else env
    file_env, env_file = _read_env_file(env_file_candidates)

    target = _resolve_target(process_env, file_env)
    names = _variables_for(target)

    browser_value, browser_source = _pick("browser", overrides, process_env, file_env, names["browser"])
    profile, profile_source = _pick("profile", overrides, process_env, file_env, names["profile"])
    port_value, port_source = _pick("port", overrides, process_env, file_env, names["port"])
    chart_url_value, chart_url_source = _pick(
        "chart_url", overrides, process_env, file_env, names.get("chart_url")
    )
    chart_url_2, chart_url_2_source = _pick(
        "chart_url_2", overrides, process_env, file_env, CHART_URL_2_VARIABLE
    )

    if target is not None:
        # Mit gewaehltem Satz gibt es keine Vorgabe fuer Profil und Port: ein
        # vergessener Eintrag faende sonst den Browser des anderen Satzes.
        for field_name, value in (("profile", profile), ("port", port_value)):
            if value is None:
                raise ConfigError(
                    f"{names[field_name]} ist nicht gesetzt ({TARGET_VARIABLE}={target}) "
                    "-- in die .env eintragen"
                )

    debug_port, port_source = _resolve_port(port_value, port_source, names["port"])
    chart_url = chart_url_value or DEFAULT_CHART_URL
    chart_url_source = chart_url_source or "vorgabe"

    if browser_value is None:
        browser, process_name, browser_path = _autodetect_browser(process_env, exists)
        browser_source = "auto-erkennung"
    else:
        browser, process_name, browser_path = _resolve_given_browser(
            browser_value, process_env, exists
        )

    return BrowserConfig(
        browser=browser,
        process_name=process_name,
        debug_port=debug_port,
        browser_path=browser_path,
        profile=profile,
        chart_url=chart_url,
        chart_url_2=chart_url_2,
        target=target,
        sources={
            "browser": browser_source,
            "profile": profile_source or "nicht gesetzt",
            "port": port_source,
            "chart_url": chart_url_source,
            "chart_url_2": chart_url_2_source or "nicht gesetzt",
            "target": target or "nicht gesetzt",
            "env_file": str(env_file) if env_file else "keine",
        },
    )
