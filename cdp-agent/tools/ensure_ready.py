# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Selbsttaetige Browser-Bereitstellung: den benutzbaren Zustand herstellen.

Der aktive Weg neben dem passiven `tv_system_get_health`: prueft der Reihe
nach, was fehlt, und stellt genau das her -- nicht mehr:

    1. Port/CDP pruefen        -- ueber `health.system_get_health()` (kein Nachbau)
    2. Browser starten          -- ueber `launch.system_launch_browser()` (kein Nachbau)
    3. Chartseite herstellen    -- vorhandenen Tab nutzen, sonst per CDP navigieren
    4. Auf `TradingViewApi` warten -- ueber `wait.wait_for_chart_ready()`
    5. Zustand nach Kontrakt zurueckgeben, mit den TATSAECHLICH eingetretenen
       Nebenwirkungen (s. `build_result()`)

Eine bereits offene Chartseite wird nie ersetzt -- auch nicht bei abweichendem
Layout. Weicht die offene Seite von der konfigurierten `chart_url` ab, wird das
nicht mehr still uebergangen: eine `warnings`-Meldung benennt die
gefundene und die konfigurierte URL, ohne den Nutzer wegzunavigieren -- ein
Zwangswechsel waere ein ungefragter Eingriff in seinen offenen Chart. Ein
abgemeldetes Profil ist ein eigener, klar unterscheidbarer Fall
(`login_required`): gemessen (22.07.2026) traegt `window.user.username` dann
den festen Wert "Guest", waehrend die Chartseite selbst anstandslos laedt --
kein Tool kann das Login uebernehmen, es wird nur benannt.
"""

from __future__ import annotations

import subprocess
from typing import Awaitable, Callable, Optional

from cdp import connection, discovery, wait
from cdp.client import PAGE_PING
from cdp.errors import CdpConnectionError, CdpError
from cdp.js_loader import load_js
from config import BrowserConfig, ConfigError, load_config
from launcher import launch as launch_module
from tools import health

from . import chart_content_wait
from .contract import build_result
from .registry import Param, SmokeCall, tool

# Diese Health-Check-Stufen bedeuten: der Browser selbst ist noch nicht
# benutzbar -- erst hier lohnt sich ein Start ueber den Launcher. Die Stufe
# "no_tradingview_page" gehoert bewusst NICHT dazu: der Browser laeuft schon,
# es fehlt nur die Chartseite (Schritt 3), kein zweiter Start.
NEEDS_LAUNCH_STATUSES = ("browser_not_running", "port_closed", "cdp_not_responding")


def _find_chart_page(pages: list[dict]) -> Optional[dict]:
    """Die erste Seite, deren URL-Pfad `/chart` enthaelt -- locale-frei."""
    for page in pages:
        if "/chart" in (page.get("url") or "").lower():
            return page
    return None


def _matches_configured_chart_url(page_url: str, chart_url: str) -> bool:
    """Vergleich ohne abschliessenden Slash -- sonst waere dieselbe Seite je
    nach Schreibweise mal Treffer, mal Fremd."""
    return (page_url or "").rstrip("/") == (chart_url or "").rstrip("/")


async def _check_login(client) -> Optional[bool]:
    """Liest den Login-Zustand; `None`, wenn (noch) nicht ermittelbar."""
    expression = load_js("login_state_probe")
    try:
        snapshot = await client.evaluate(expression) or {}
    except CdpError:
        return None
    return snapshot.get("logged_in")


async def _establish_chart_page(
    config: BrowserConfig,
) -> tuple[dict, list[str], Optional[str]]:
    """Liefert (Page-Target, tatsaechliche Nebenwirkungen, Fremdseiten-Warnung).

    Reihenfolge: vorhandene Chartseite (`/chart` im URL-Pfad) wird nie
    angefasst -- auch dann nicht, wenn ihre URL von der konfigurierten
    `chart_url` abweicht (Notizen: "Navigation ist eine
    Nebenwirkung am Zustand des Nutzers"). Ein ungefragter Zwangswechsel wuerde
    dem Nutzer seinen offenen Chart wegnavigieren (Fussangel) --
    stattdessen liefert die dritte Rueckgabe eine Erklaerung, warum NICHT
    gewechselt wurde, sobald die offene Seite von der Konfiguration abweicht.
    Das ersetzt das bisherige stille `ok` auf der falschen Seite durch ein
    ausdrueckliches Melden, ohne die Nutzer-Seite anzufassen.

    Fehlt eine Chartseite ganz, wird ein vorhandener Tab -- egal welcher --
    per CDP zur konfigurierten Chart-URL navigiert. Nur wenn wirklich kein
    einziges Page-Target existiert, wird eines neu angelegt (seltener Randfall).
    """
    side_effects: list[str] = []
    targets = await discovery.fetch_targets(config.debug_port)
    tv_pages = discovery.find_page_targets(targets, health.TRADINGVIEW_URL_FRAGMENT)
    chart_page = _find_chart_page(tv_pages)
    if chart_page is not None:
        page_url = chart_page.get("url") or ""
        if _matches_configured_chart_url(page_url, config.chart_url):
            return chart_page, side_effects, None
        warning = (
            f"Es ist bereits eine andere Chartseite offen ({page_url}) als konfiguriert "
            f"({config.chart_url}) -- wird nicht gewechselt, um keine laufende Arbeit "
            "des Nutzers wegzunavigieren."
        )
        return chart_page, side_effects, warning

    all_pages = [target for target in targets if target.get("type") == "page"]
    reusable = tv_pages[0] if tv_pages else (all_pages[0] if all_pages else None)

    if reusable is not None:
        page_ws = reusable.get("webSocketDebuggerUrl")
        client = await connection.get_client(page_ws, ping=PAGE_PING)
        await client.call("Page.navigate", {"url": config.chart_url})
        side_effects.append("chart_navigiert")
        return reusable, side_effects, None

    version = await discovery.fetch_version(config.debug_port)
    browser_client = await connection.get_client(version.get("webSocketDebuggerUrl"))
    created = await browser_client.call("Target.createTarget", {"url": config.chart_url})
    side_effects.append("tab_geoeffnet")
    targets = await discovery.fetch_targets(config.debug_port)
    new_target = next(t for t in targets if t.get("id") == created.get("targetId"))
    return new_target, side_effects, None


def _launch_failure_result(config: BrowserConfig, launch_result: dict, side_effects: list[str]) -> dict:
    """Reicht eine Launcher-Meldung unveraendert weiter (z. B. `profile_locked`,
    Profilpfad benannt statt generischer Timeout)."""
    return build_result(
        False,
        launch_result["status"],
        data={
            "detail": launch_result.get("detail", ""),
            "browser": config.browser,
            "profile": config.profile,
            "port": config.debug_port,
        },
        side_effects=side_effects,
    )


@tool(
    name="tv_system_ensure_chart_session_ready",
    description=(
        "Stellt den benutzbaren Zustand her: prüft Port/CDP (wie tv_system_get_health), "
        "startet den Browser bei Bedarf (wie tv_system_launch_browser), stellt eine "
        "TradingView-Chartseite her (vorhandenen Tab nutzen, sonst per CDP dorthin "
        "navigieren) und wartet auf window.TradingViewApi. Eine bereits offene "
        "Chartseite wird nie ersetzt, auch nicht bei abweichendem Layout -- weicht "
        "sie von der konfigurierten Chart-URL ab, meldet eine warnings-Eintrag das "
        "ausdrücklich, statt still 'ok' auf der falschen Seite zu melden. Ein "
        "abgemeldetes Profil wird als eigener Fall 'login_required' gemeldet -- "
        "das Login selbst kann kein Tool übernehmen. Browser, Profil, Port und "
        "Chart-URL kommen aus der Konfiguration; die optionalen Argumente haben "
        "Vorrang vor allem anderen."
    ),
    side_effects=(
        "startet ggf. den Browser (kein Kill vorhandener Instanzen, kein "
        "--headless) und navigiert ggf. einen bestehenden Tab zur konfigurierten "
        "Chart-URL -- niemals einen zusätzlichen Tab, solange irgendeiner "
        "wiederverwendet werden kann, und niemals eine bereits offene Chartseite"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis (ok/status/warnings/side_effects/data); data trägt "
        "Konfiguration, die Wartezeit des Pollers, den Login-Status und -- nur "
        "nach einem selbst ausgelösten Browser- oder Seitenaufbau -- unter "
        "content_wait die Wartezeit auf den Chart-Inhalt"
    ),
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
        Param("chart_url", str, description="Chart-URL, falls noch keine Chartseite offen ist"),
    ),
)
async def system_ensure_chart_session_ready(
    overrides: Optional[dict] = None,
    *,
    config: Optional[BrowserConfig] = None,
    wait_timeout: float = wait.READY_TIMEOUT_SECONDS,
    wait_interval: float = wait.READY_INTERVAL_SECONDS,
    sleep: Optional[Callable[[float], Awaitable[None]]] = None,
    spawn: Optional[Callable[[list[str]], subprocess.Popen]] = None,
    require_stable_bars: bool = True,
) -> dict:
    """Stellt Browser, Chartseite und `TradingViewApi` her -- oder meldet, warum nicht.

    `overrides` sind die rohen CLI-Flags; aufgeloest wird ausschliesslich in
    `config.load_config`, wie bei Health-Check und Launcher. `spawn`
    wird unveraendert an `system_launch_browser()` durchgereicht -- dieselbe Injektion,
    die dessen Live-Smoke-Test benutzt, um nur die selbst gestarteten Prozesse
    hinterher aufzuraeumen.

    `require_stable_bars=False` (seit 21.08.2026) senkt die Anforderung auf
    "Seite antwortet, API da, Symbol da" und verlangt KEINE zweimal gleiche
    Bar-Anzahl mehr. Gedacht fuer die Werkzeuge, die eine laufende Bewegung
    ANHALTEN sollen: bei eingeschalteter Balkenwiedergabe-Automatik waechst die
    Bar-Anzahl fortlaufend, wird also nie stabil -- gemessen 21.08.2026 liefen
    `tv_replay_stop` und `tv_replay_set_autoplay(running=False)` deshalb
    beide in `not_ready` (chart_ready:false nach 51 Runden / 10,4 s, bar_count
    stieg dabei von 712 auf 1059). Das laufende Abspielen war ueber die
    Werkzeuge nicht mehr zu stoppen. Die strenge Stufe bleibt ueberall dort
    Vorgabe, wo anschliessend GELESEN wird -- dort ist eine ruhende Bar-Reihe
    die Voraussetzung dafuer, dass die gelesene Zahl etwas bedeutet.
    """
    if config is None:
        try:
            config = load_config(overrides)
        except ConfigError as exc:
            return build_result(False, "config_error", data={"detail": str(exc)})

    side_effects: list[str] = []

    status_report = await health.system_get_health(config=config)
    if status_report["status"] == "config_error":
        return build_result(False, "config_error", data={"detail": status_report.get("detail", "")})

    # Festhalten, ob der Browser in DIESEM Aufruf selbst
    # gestartet wurde -- nur dann (bzw. bei frisch navigierter Chartseite) wird
    # unten auf den Chart-Inhalt gewartet. `already_running` zaehlt nicht: da
    # lief der Browser schon.
    browser_launched = False

    if status_report["status"] in NEEDS_LAUNCH_STATUSES:
        launch_kwargs = {} if spawn is None else {"spawn": spawn}
        launch_result = await launch_module.system_launch_browser(config=config, **launch_kwargs)
        side_effects.extend(launch_result.get("side_effects", []))
        if launch_result["status"] not in ("ok", "already_running"):
            return _launch_failure_result(config, launch_result, side_effects)
        browser_launched = launch_result["status"] == "ok"

    try:
        page, page_side_effects, chart_url_mismatch = await _establish_chart_page(config)
    except CdpConnectionError as exc:
        return build_result(
            False, "no_tradingview_page", data={"detail": str(exc)}, side_effects=side_effects
        )
    navigated = bool(page_side_effects)
    side_effects.extend(page_side_effects)
    warnings: list[str] = [chart_url_mismatch] if chart_url_mismatch else []

    page_ws = page.get("webSocketDebuggerUrl")
    client = await connection.get_client(page_ws, ping=PAGE_PING)
    ready_state = await wait.wait_for_chart_ready(
        client,
        timeout=wait_timeout,
        interval=wait_interval,
        stable_rounds=wait.READY_STABLE_ROUNDS if require_stable_bars else 1,
        sleep=sleep,
    )

    # `TradingViewApi` ist da, bevor der Chart seine
    # Studies hat -- gemessen 4,44/4,47 s Lueckezeit nach einem Kaltstart, in der
    # `read_chart_state` bereits ok meldet und `studies` trotzdem leer ist. Nur
    # nach einem frischen Aufbau gewartet; sonst kostet es keine Zeit. Volle
    # Begruendung im Modulkopf von `chart_content_wait.py`.
    content_state = None
    if ready_state["chart_ready"] and (browser_launched or navigated):
        content_state = await chart_content_wait.wait_for_visible_study(client, sleep=sleep)

    logged_in = await _check_login(client)

    data = {
        "browser": config.browser,
        "profile": config.profile,
        "port": config.debug_port,
        "chart_url": config.chart_url,
        "page_url": config.chart_url if navigated else (page.get("url") or ""),
        "wait": ready_state,
        "content_wait": content_state,
        "logged_in": logged_in,
    }

    if logged_in is False:
        warnings.append(
            "Profil ist nicht angemeldet -- Login muss von Hand im sichtbaren Fenster erfolgen."
        )
        return build_result(False, "login_required", data=data, side_effects=side_effects, warnings=warnings)
    if ready_state["chart_ready"]:
        return build_result(True, "ok", data=data, side_effects=side_effects, warnings=warnings)
    return build_result(False, "not_ready", data=data, side_effects=side_effects, warnings=warnings)
