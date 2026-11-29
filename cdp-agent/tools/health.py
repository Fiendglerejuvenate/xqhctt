# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Health-Check — rein passiver Status.

Vier Zustaende, einzeln gemeldet und voneinander unterschieden:
laeuft der konfigurierte Browser, ist der Debug-Port offen, antwortet CDP, ist
eine TradingView-Seite mit `window.TradingViewApi` geladen.

Der Check **startet nichts** und veraendert nichts: kein Browser-Start (das
erledigt `system_launch_browser`), kein Navigieren, kein Symbol- oder
Timeframe-Wechsel. Das injizierte JavaScript ist ein `typeof`-Ausdruck und
fasst den Chart-Zustand nicht an.
"""

from __future__ import annotations

import logging
import subprocess
from typing import Optional

from cdp import errors
from cdp import connection, discovery
from cdp.client import PAGE_PING
from cdp.retry import RetryPolicy
from cdp.sanitize import safe_string
from config import BrowserConfig, ConfigError, load_config
from .contract import with_contract_fields
from .registry import Param, SmokeCall, tool

logger = logging.getLogger(__name__)

TRADINGVIEW_URL_FRAGMENT = "tradingview.com"
TRADINGVIEW_API_PROPERTY = "TradingViewApi"

# Gemessen (21.07.2026, Brave 150, de.tradingview.com): Auch die Startseite traegt
# ein `window.TradingViewApi` — dort aber nur mit dem Schluessel `linking` und
# ohne `activeChart`. Ein blosses `typeof !== 'undefined'` meldet deshalb gruen,
# wo nichts steuerbar ist. Geprueft wird darum der Einstieg, den jede spaetere
# Tool-Gruppe braucht.
API_MISSING = "missing"
API_WITHOUT_CHART = "no-chart"
API_READY = "ready"

# Der Health-Check ist eine Momentaufnahme — er soll schnell scheitern statt die
# volle Reconnect-Kette (5 Versuche, bis 30 s) abzuwarten.
HEALTH_RETRY = RetryPolicy(attempts=2, base_seconds=0.5)

CHECK_NAMES = ("browser_running", "port_open", "cdp_responding", "tradingview_page")


def _check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def _result(config: BrowserConfig, status: str, checks: list[dict]) -> dict:
    """Ergaenzt die nicht mehr erreichten Pruefungen als `skipped`."""
    done = {check["name"] for check in checks}
    for name in CHECK_NAMES:
        if name not in done:
            checks.append(_check(name, "skipped", "wegen vorheriger Stufe nicht geprueft"))
    result = {
        "ok": status == "ok",
        "status": status,
        "browser": config.browser,
        "browser_path": config.browser_path,
        "process_name": config.process_name,
        "profile": config.profile,
        "port": config.debug_port,
        "sources": config.sources,
        "checks": checks,
    }
    # Der Health-Check ist rein passiv -- er loest nie Nebenwirkungen aus.
    return with_contract_fields(result)


def _running_process_names() -> Optional[set[str]]:
    """Windows-Prozessliste als Kleinschreibung; `None`, wenn nicht ermittelbar."""
    try:
        completed = subprocess.run(
            ["tasklist.exe", "/NH", "/FO", "CSV"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("tasklist nicht ausfuehrbar: %s", exc)
        return None
    if completed.returncode != 0:
        return None
    names = set()
    for line in completed.stdout.splitlines():
        line = line.strip()
        if line.startswith('"'):
            names.add(line.split('","')[0].strip('"').lower())
    return names


def _check_browser_running(config: BrowserConfig) -> dict:
    names = _running_process_names()
    if names is None:
        return _check(
            "browser_running",
            "unknown",
            "Prozessliste nicht abfragbar (tasklist.exe fehlt) — Pruefung uebersprungen",
        )
    if config.process_name in names:
        return _check("browser_running", "ok", f"{config.process_name} laeuft")
    return _check(
        "browser_running",
        "fail",
        f"kein laufender Prozess {config.process_name} (Browser aus Konfiguration: {config.browser})",
    )


def _config_error_result(error: ConfigError) -> dict:
    """Eine unbrauchbare Konfiguration ist ein Befund, keine Ausnahme.

    Sie wird als Ergebnis gemeldet, damit beide Huellen sie gleich behandeln —
    ueber MCP waere eine durchgereichte Ausnahme nur ein Protokollfehler ohne
    verwertbaren Grund.
    """
    result = {
        "ok": False,
        "status": "config_error",
        "detail": str(error),
        "checks": [
            _check(name, "skipped", "Konfiguration nicht aufloesbar") for name in CHECK_NAMES
        ],
    }
    return with_contract_fields(result)


@tool(
    name="tv_system_get_health",
    description=(
        "Passiver Verbindungsstatus zum Automations-Browser: läuft der konfigurierte "
        "Browser, ist der Debug-Port offen, antwortet CDP, ist eine TradingView-Seite "
        "mit window.TradingViewApi geladen. Startet nichts und verändert keinen "
        "Chart-Zustand. Browser, Profil und Port kommen aus der Konfiguration; die "
        "optionalen Argumente entsprechen den CLI-Flags und haben Vorrang vor allem "
        "anderen."
    ),
    side_effects="keine",
    smoke=SmokeCall(params={}),
    returns="dict mit Status, Konfiguration und den vier Einzelprüfungen (checks)",
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def system_get_health(
    overrides: Optional[dict] = None, config: Optional[BrowserConfig] = None
) -> dict:
    """Ermittelt den Verbindungszustand zum Automations-Browser.

    `overrides` sind die rohen CLI-Flags; aufgeloest wird ausschliesslich in
    `config.load_config`.
    """
    if config is None:
        try:
            config = load_config(overrides)
        except ConfigError as exc:
            return _config_error_result(exc)
    checks: list[dict] = []

    browser_check = _check_browser_running(config)
    checks.append(browser_check)
    if browser_check["status"] == "fail":
        return _result(config, "browser_not_running", checks)

    # Stufe 2: Port offen? Reiner HTTP-GET, ohne CDP-Handshake.
    try:
        version = await discovery.fetch_version(config.debug_port)
    except errors.CdpConnectionError as exc:
        checks.append(
            _check(
                "port_open",
                "fail",
                f"Port {config.debug_port} antwortet nicht auf /json/version — der Browser "
                f"laeuft ohne --remote-debugging-port ({exc})",
            )
        )
        return _result(config, "port_closed", checks)
    browser_label = version.get("Browser", "unbekannt")
    checks.append(_check("port_open", "ok", f"/json/version meldet {browser_label}"))

    # Stufe 3: Antwortet CDP selbst? Browser-Endpunkt, kein Seiten-Zugriff.
    browser_ws = version.get("webSocketDebuggerUrl")
    if not browser_ws:
        checks.append(_check("cdp_responding", "fail", "/json/version ohne webSocketDebuggerUrl"))
        return _result(config, "cdp_not_responding", checks)
    try:
        client = await connection.get_client(browser_ws, retry=HEALTH_RETRY)
        protocol = await client.call("Browser.getVersion")
    except errors.CdpError as exc:
        checks.append(_check("cdp_responding", "fail", f"CDP antwortet nicht: {exc}"))
        return _result(config, "cdp_not_responding", checks)
    checks.append(
        _check(
            "cdp_responding",
            "ok",
            f"Protokoll {protocol.get('protocolVersion', '?')}, {protocol.get('product', '?')}",
        )
    )

    # Stufe 4: TradingView-Seite mit erreichbarem window.TradingViewApi?
    try:
        targets = await discovery.fetch_targets(config.debug_port)
    except errors.CdpConnectionError as exc:
        checks.append(_check("tradingview_page", "fail", f"/json/list nicht lesbar: {exc}"))
        return _result(config, "no_tradingview_page", checks)

    pages = discovery.find_page_targets(targets, TRADINGVIEW_URL_FRAGMENT)
    if not pages:
        checks.append(
            _check(
                "tradingview_page",
                "fail",
                f"keiner der {len(targets)} offenen Tabs zeigt auf {TRADINGVIEW_URL_FRAGMENT}",
            )
        )
        return _result(config, "no_tradingview_page", checks)

    page_check = await _check_tradingview_api(pages)
    checks.append(page_check)
    return _result(config, "ok" if page_check["status"] == "ok" else "no_tradingview_page", checks)


def _api_probe_expression() -> str:
    """Der injizierte Ausdruck — der Property-Name geht durch safe_string."""
    name = safe_string(TRADINGVIEW_API_PROPERTY)
    return (
        f"(function () {{ var api = window[{name}];"
        f" if (typeof api === 'undefined' || api === null) return {safe_string(API_MISSING)};"
        f" return typeof api.activeChart === 'function'"
        f" ? {safe_string(API_READY)} : {safe_string(API_WITHOUT_CHART)}; }})()"
    )


async def _check_tradingview_api(pages: list[dict]) -> dict:
    """Prueft in den TradingView-Tabs, ob ein steuerbares `TradingViewApi` bereitsteht."""
    expression = _api_probe_expression()
    reasons = []
    for page in pages:
        page_ws = page.get("webSocketDebuggerUrl")
        page_url = page.get("url", "?")
        if not page_ws:
            reasons.append(f"{page_url}: Tab ohne webSocketDebuggerUrl (schon verbunden?)")
            continue
        try:
            client = await connection.get_client(page_ws, ping=PAGE_PING, retry=HEALTH_RETRY)
            state = await client.evaluate(expression)
        except errors.CdpError as exc:
            reasons.append(f"{page_url}: {exc}")
            continue
        if state == API_READY:
            return _check(
                "tradingview_page", "ok", f"{TRADINGVIEW_API_PROPERTY}.activeChart in {page_url}"
            )
        if state == API_WITHOUT_CHART:
            reasons.append(
                f"{page_url}: {TRADINGVIEW_API_PROPERTY} vorhanden, aber ohne activeChart — "
                "das ist keine Chartseite (z. B. Startseite); eine /chart/-Seite oeffnen"
            )
        else:
            reasons.append(f"{page_url}: Seite geladen, aber ohne {TRADINGVIEW_API_PROPERTY}")
    return _check("tradingview_page", "fail", "; ".join(reasons))
