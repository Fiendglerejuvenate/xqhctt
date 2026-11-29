# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Selbsttaetige Bereitstellung: fuenf Faelle, klar voneinander unterschieden.

Ohne Chrome, gegen Attrappen fuer Health-Check, Launcher und CDP-Discovery. Der
Warte-Poller selbst (`cdp.wait`) laeuft ECHT mit -- nur seine Datenquelle
(`client.evaluate`) ist eine Attrappe. Was hier gruen ist, ist die
Entscheidungslogik (wann `ok`, `login_required`, `profile_locked`, `not_ready`);
ob die injizierten JS-Bausteine in einer echten Seite greifen, beweist erst
der Live-Smoke-Test.
"""

from __future__ import annotations

import asyncio

from conftest import RecordingSleep, load_fixture

from cdp import connection, discovery
from config import BrowserConfig, ConfigError
from launcher import launch as launch_module
from tools import ensure_ready, health

CONFIG = BrowserConfig(
    browser="brave",
    process_name="brave.exe",
    debug_port=9222,
    browser_path=r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    profile=r"D:\4_Devzone\tv-automation-profile",
    chart_url="https://www.tradingview.com/chart/",
)

TRADINGVIEW_TARGETS = load_fixture("json_list_tradingview")  # chart-Tab + newtab + worker
NEWTAB_ONLY = load_fixture("json_list_no_tradingview")  # ein Tab: chrome://newtab/

READY_SNAPSHOT = {"ready_api": True, "loading": False, "symbol": "BATS:AAPL", "bar_count": 300}
NOT_READY_SNAPSHOT = {"ready_api": False}


class DispatchClient:
    """Client-Attrappe: unterscheidet Chart-Poller- und Login-Ausdruck am Inhalt.

    `login_state_probe.js` ist der einzige Baustein, dessen Text "logged_in"
    enthaelt -- `chart_ready_probe.js` enthaelt es nicht (geprueft in
    `test_js_loader.py`-Nachbarschaft). Reicht als Unterscheidungsmerkmal, ohne
    den echten Poller (`cdp.wait`) selbst durch eine Attrappe zu ersetzen.
    """

    def __init__(self, *, ready=READY_SNAPSHOT, logged_in: bool | None = True) -> None:
        self.ready = ready
        self.login_snapshot = {"logged_in": logged_in}
        self.calls: list[tuple[str, dict]] = []
        self.expressions: list[str] = []

    async def evaluate(self, expression: str, **_kwargs):
        self.expressions.append(expression)
        if "logged_in" in expression:
            return self.login_snapshot
        return self.ready

    async def call(self, method: str, params=None, **_kwargs) -> dict:
        self.calls.append((method, params or {}))
        if method == "Target.createTarget":
            return {"targetId": "NEWTAB9999"}
        return {}


def _never_called(name: str):
    async def fail(*_args, **_kwargs):
        raise AssertionError(f"{name} haette hier nicht aufgerufen werden duerfen")

    return fail


def _health_stub(monkeypatch, status: str) -> None:
    async def fake_health_check(overrides=None, config=None):
        return {"status": status, "ok": status == "ok"}

    monkeypatch.setattr(health, "system_get_health", fake_health_check)


def _client_stub(monkeypatch, client: DispatchClient) -> None:
    async def fake_get_client(_ws_url: str, **_kwargs):
        return client

    monkeypatch.setattr(connection, "get_client", fake_get_client)


def _run(overrides=None, **kwargs) -> dict:
    return asyncio.run(ensure_ready.system_ensure_chart_session_ready(overrides, config=CONFIG, **kwargs))


# -- Warm: alles steht bereits ------------------------------------------------


def test_warm_meldet_ok_ohne_jede_nebenwirkung(monkeypatch) -> None:
    _health_stub(monkeypatch, "ok")
    monkeypatch.setattr(launch_module, "system_launch_browser", _never_called("system_launch_browser"))

    async def fake_fetch_targets(_port: int, **_kwargs):
        return TRADINGVIEW_TARGETS

    monkeypatch.setattr(discovery, "fetch_targets", fake_fetch_targets)
    client = DispatchClient()
    _client_stub(monkeypatch, client)

    result = _run(sleep=RecordingSleep())

    assert result["ok"] is True
    assert result["status"] == "ok"
    assert result["side_effects"] == []
    assert client.calls == [], "eine bereits offene Chartseite darf nicht navigiert werden"
    assert result["data"]["logged_in"] is True
    assert "/chart/" in result["data"]["page_url"]


# -- Warm, aber fremde Chart-URL: kein stilles ok -----------------------------


def test_warm_mit_abweichender_chart_url_meldet_warnung_statt_still_ok(monkeypatch) -> None:
    """Eine offene, andere Chartseite wird nicht weggenavigiert
    (Fussangel) -- aber auch nicht mehr stillschweigend als Treffer gemeldet."""
    _health_stub(monkeypatch, "ok")
    monkeypatch.setattr(launch_module, "system_launch_browser", _never_called("system_launch_browser"))

    async def fake_fetch_targets(_port: int, **_kwargs):
        return TRADINGVIEW_TARGETS  # traegt https://de.tradingview.com/chart/abcdefgh/

    monkeypatch.setattr(discovery, "fetch_targets", fake_fetch_targets)
    client = DispatchClient()
    _client_stub(monkeypatch, client)

    result = _run(sleep=RecordingSleep())  # CONFIG.chart_url ist die englische Seite

    assert result["ok"] is True, result
    assert result["status"] == "ok", result
    assert result["side_effects"] == [], "eine fremde Chartseite darf nicht navigiert werden"
    assert client.calls == [], "eine fremde Chartseite darf nicht navigiert werden"
    assert result["warnings"], "die Abweichung muss gemeldet werden, nicht still uebergangen"
    assert "de.tradingview.com/chart/abcdefgh" in result["warnings"][0]
    assert CONFIG.chart_url in result["warnings"][0]


# -- Kalt: Browser wird ueber den Launcher gestartet --------------------------


def test_kalt_startet_browser_und_navigiert_den_vorhandenen_tab(monkeypatch) -> None:
    _health_stub(monkeypatch, "browser_not_running")

    async def fake_launch(overrides=None, **_kwargs):
        return {"ok": True, "status": "ok", "side_effects": ["browser_prozess_gestartet"]}

    monkeypatch.setattr(launch_module, "system_launch_browser", fake_launch)

    async def fake_fetch_targets(_port: int, **_kwargs):
        return NEWTAB_ONLY

    monkeypatch.setattr(discovery, "fetch_targets", fake_fetch_targets)
    client = DispatchClient()
    _client_stub(monkeypatch, client)

    result = _run(sleep=RecordingSleep())

    assert result["ok"] is True
    assert result["status"] == "ok"
    assert result["side_effects"] == ["browser_prozess_gestartet", "chart_navigiert"]
    navigate_calls = [call for call in client.calls if call[0] == "Page.navigate"]
    assert navigate_calls == [("Page.navigate", {"url": CONFIG.chart_url})]


def test_kein_page_target_oeffnet_genau_einen_neuen_tab(monkeypatch) -> None:
    _health_stub(monkeypatch, "browser_not_running")

    async def fake_launch(overrides=None, **_kwargs):
        return {"ok": True, "status": "ok", "side_effects": ["browser_prozess_gestartet"]}

    monkeypatch.setattr(launch_module, "system_launch_browser", fake_launch)

    async def fake_fetch_version(_port: int, **_kwargs):
        return {"webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/xyz"}

    calls = {"n": 0}

    async def fake_fetch_targets(_port: int, **_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return []  # kein einziges Page-Target vorhanden
        return [
            {
                "type": "page",
                "id": "NEWTAB9999",
                "url": "about:blank",
                "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/NEWTAB9999",
            }
        ]

    monkeypatch.setattr(discovery, "fetch_version", fake_fetch_version)
    monkeypatch.setattr(discovery, "fetch_targets", fake_fetch_targets)
    client = DispatchClient()
    _client_stub(monkeypatch, client)

    result = _run(sleep=RecordingSleep())

    assert result["status"] == "ok"
    assert result["side_effects"] == ["browser_prozess_gestartet", "tab_geoeffnet"]
    assert ("Target.createTarget", {"url": CONFIG.chart_url}) in client.calls


# -- API noch nicht bereit: wartet ueber den Poller, scheitert nicht sofort ---


def test_api_noch_nicht_bereit_wartet_und_meldet_not_ready(monkeypatch) -> None:
    _health_stub(monkeypatch, "no_tradingview_page")
    monkeypatch.setattr(launch_module, "system_launch_browser", _never_called("system_launch_browser"))

    async def fake_fetch_targets(_port: int, **_kwargs):
        return TRADINGVIEW_TARGETS

    monkeypatch.setattr(discovery, "fetch_targets", fake_fetch_targets)
    client = DispatchClient(ready=NOT_READY_SNAPSHOT, logged_in=None)
    _client_stub(monkeypatch, client)
    sleep = RecordingSleep()

    result = _run(sleep=sleep, wait_timeout=0.05, wait_interval=0.01)

    assert result["ok"] is False
    assert result["status"] == "not_ready"
    assert result["data"]["wait"]["chart_ready"] is False
    assert result["data"]["wait"]["rounds"] > 1
    assert len(sleep.calls) >= 2, "der Poller muss mehrfach warten, nicht sofort scheitern"
    waited = result["data"]["wait"].get("waited_seconds")
    assert waited is not None and waited > 0, (
        "die tatsaechlich gewartete Zeit muss gemeldet werden, nicht nur die Rundenzahl "
        f"(waited_seconds={waited!r})"
    )
    assert client.calls == [], "eine bereits vorhandene Chartseite darf nicht navigiert werden"


# -- Abgemeldetes Profil: eigener Fall, unterscheidbar von "Browser aus" ------


def test_abgemeldetes_profil_meldet_login_required(monkeypatch) -> None:
    _health_stub(monkeypatch, "ok")
    monkeypatch.setattr(launch_module, "system_launch_browser", _never_called("system_launch_browser"))

    async def fake_fetch_targets(_port: int, **_kwargs):
        return TRADINGVIEW_TARGETS

    monkeypatch.setattr(discovery, "fetch_targets", fake_fetch_targets)
    client = DispatchClient(logged_in=False)
    _client_stub(monkeypatch, client)

    result = _run(sleep=RecordingSleep())

    assert result["ok"] is False
    assert result["status"] == "login_required"
    assert result["status"] != "browser_not_running"
    assert result["data"]["logged_in"] is False
    assert result["warnings"], "der Login-Fall muss einen Hinweis tragen"
    assert any("angemeldet" in warning.lower() for warning in result["warnings"])
    assert client.calls == [], "eine bereits offene (Gast-)Chartseite darf nicht navigiert werden"


# -- Fremde Instanz auf demselben Profil: Meldung bleibt erhalten -------------


def test_fremde_instanz_meldet_profile_locked_mit_profilpfad(monkeypatch) -> None:
    _health_stub(monkeypatch, "port_closed")

    async def fake_launch(overrides=None, **_kwargs):
        return {
            "ok": False,
            "status": "profile_locked",
            "side_effects": [],
            "detail": (
                f"Profil {CONFIG.profile} wird vermutlich bereits von einer laufenden "
                "Instanz benutzt: der gestartete Prozess hat sich sofort beendet."
            ),
        }

    monkeypatch.setattr(launch_module, "system_launch_browser", fake_launch)
    monkeypatch.setattr(discovery, "fetch_targets", _never_called("discovery.fetch_targets"))

    result = _run()

    assert result["ok"] is False
    assert result["status"] == "profile_locked"
    assert CONFIG.profile in result["data"]["detail"]
    assert "Timeout" not in result["data"]["detail"]


# -- Konfigurationsfehler ist ein Ergebnis, kein Absturz ----------------------


def test_ladefehler_der_konfiguration_ist_ein_ergebnis_kein_absturz(monkeypatch) -> None:
    def explode(*_args, **_kwargs):
        raise ConfigError("Mehrere Browser gefunden: chrome; brave. Bitte TV_BROWSER setzen")

    monkeypatch.setattr(ensure_ready, "load_config", explode)

    result = asyncio.run(ensure_ready.system_ensure_chart_session_ready({"browser": None}))

    assert result["ok"] is False
    assert result["status"] == "config_error"
    assert "TV_BROWSER" in result["data"]["detail"]
