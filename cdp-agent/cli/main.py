"""CLI — duenne Huelle ueber tools/, ohne eigene Logik.

Befehle und Argumente entstehen aus der Tool-Registry (`tools/registry.py`)
— diese Datei traegt keine Parameterliste mehr von Hand ein. Nur
Darstellung bleibt hier: Textformatierung, `--json`, Exit-Codes.

Aufruf Windows-nativ:
    cdp-agent\\.venv\\Scripts\\python.exe cdp-agent\\cli\\main.py health [--json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

# `cdp-agent/` importierbar machen — der Ordnername traegt einen Bindestrich und
# ist damit selbst kein Paketname.
sys.path.append(str(Path(__file__).resolve().parent.parent))

from cdp import connection  # noqa: E402
from launcher import launch  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import alert_delete  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import alert_log  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import alert_read  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import alert_write  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import chart_control  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import chart_manage_indicator  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import chart_range  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import chart_state  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import chart_symbols  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import dev  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import data_depth  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import data_ohlcv  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import data_pine_graphics  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import data_quote  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import data_strategy_tester  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import data_studies  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import draw_read  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import draw_remove  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import draw_write  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import ensure_ready  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import health  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import indicator_add  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import indicator_dialog_state  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import indicator_search_dialog  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import indicator_search_dialog_add  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import indicator_settings  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import inventory  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import layout_manage  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import layout_new  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import layout_save  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import layout_rename  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pane_manage  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_analyze  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_bind  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_chart_source  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_copy  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_delete  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_compile  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_new  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_rename  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_runtime_errors  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_save  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_scripts  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import pine_source  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import replay_control  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import replay_navigate  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import replay_playback  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import replay_read  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import tab_manage  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import ui_capture  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import ui_click  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import ui_panel  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import ui_panel_state  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_clear  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_delete  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_get  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_lists  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_manage  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_read  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_remove  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_set_active  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools import watchlist_write  # noqa: E402,F401  (Registrierung durch Import ausgeloest)
from tools.registry_adapters import build_cli_parser, dispatch_cli  # noqa: E402

STATUS_MARK = {"ok": "[ok]", "fail": "[fehlt]", "skipped": "[--]", "unknown": "[?]"}

# Exit-Codes: 0 = alles gut, 1 = Zustand nicht ok, 2 = Konfiguration unbrauchbar.
EXIT_OK = 0
EXIT_NOT_READY = 1
EXIT_CONFIG_ERROR = 2


def _format_health(result: dict) -> str:
    if result["status"] == "config_error":
        return f"Konfigurationsfehler: {result['detail']}"

    profile = result.get("profile") or "keines gesetzt"
    sources = result.get("sources", {})
    lines = [
        f"Browser: {result['browser']} ({result['process_name']})  Port: {result['port']}",
        f"Profil:  {profile}",
        f"Quelle:  Browser aus {sources.get('browser', '?')}, "
        f"Port aus {sources.get('port', '?')}, .env: {sources.get('env_file', '?')}",
        f"Status:  {result['status']}",
        "",
    ]
    for check in result["checks"]:
        mark = STATUS_MARK.get(check["status"], "[?]")
        lines.append(f"  {mark:8} {check['name']:18} {check['detail']}")
    return "\n".join(lines)


def _format_launch(result: dict) -> str:
    if result["status"] == "config_error":
        return f"Konfigurationsfehler: {result['detail']}"

    profile = result.get("profile") or "keines gesetzt"
    lines = [
        f"Browser: {result['browser']} ({result['process_name']})  Port: {result['port']}",
        f"Profil:  {profile}",
        f"Status:  {result['status']}",
        f"         {result['detail']}",
    ]
    return "\n".join(lines)


def _format_ensure_ready(result: dict) -> str:
    data = result.get("data", {})
    if result["status"] == "config_error":
        return f"Konfigurationsfehler: {data.get('detail', '')}"

    profile = data.get("profile") or "keines gesetzt"
    lines = [
        f"Browser: {data.get('browser')}  Port: {data.get('port')}",
        f"Profil:  {profile}",
        f"Status:  {result['status']}",
    ]
    if data.get("detail"):
        lines.append(f"         {data['detail']}")
    if data.get("page_url"):
        lines.append(f"Seite:   {data['page_url']}")
    wait_info = data.get("wait")
    if wait_info:
        waited = wait_info.get("waited_seconds")
        waited_text = f"{waited:.2f}s" if waited is not None else "?"
        lines.append(
            f"Warten:  {wait_info.get('rounds', '?')} Runde(n), {waited_text} gewartet "
            f"(chart_ready={wait_info.get('chart_ready')})"
        )
    if data.get("logged_in") is not None:
        lines.append(f"Login:   {'ja' if data['logged_in'] else 'nein'}")
    if result.get("side_effects"):
        lines.append(f"Nebenwirkungen: {', '.join(result['side_effects'])}")
    return "\n".join(lines)


# Je Befehl eine Textdarstellung — reine Darstellung, keine Fachentscheidung
#. Ein Befehl ohne eigenen Formatierer faellt auf die JSON-Form zurueck.
# Schluessel sind die Toolnamen. Seit der Abschaffung von `cli_name` ist der
# CLI-Unterbefehl der Toolname; die alten Kurznamen ("health", "launch",
# "ensure-ready") trafen nie und liessen jeden Aufruf still auf die JSON-Form
# zurueckfallen. `test_formatter_schluessel_existieren_in_der_registry` haelt
# die Schluessel ab jetzt am Bestand fest.
FORMATTERS = {
    "tv_system_get_health": _format_health,
    "tv_system_launch_browser": _format_launch,
    "tv_system_ensure_chart_session_ready": _format_ensure_ready,
}


def build_parser() -> argparse.ArgumentParser:
    """Der reale CLI-Parser — auf Modulebene, damit der Vollstaendigkeitstest
    genau diese Funktion abfragen kann statt einen eigenen Parser zu bauen
    (sonst prueft der Test die Registry gegen sich selbst, nicht gegen die
    tatsaechliche Huelle). Reine Konstruktion, keine zusaetzliche Logik.
    """
    return build_cli_parser(
        prog="tv-cdp",
        description="Steuerung von TradingView ueber das Chrome DevTools Protocol",
    )


async def _run(command: str, args: argparse.Namespace) -> dict:
    try:
        return await dispatch_cli(command, args)
    finally:
        await connection.close_all()


def _use_utf8_output() -> None:
    """Windows-Konsolen laufen oft auf einer Codepage ohne Umlaute und Gedankenstrich."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _use_utf8_output()
    args = build_parser().parse_args(argv)

    result = asyncio.run(_run(args.command, args))
    formatter = FORMATTERS.get(args.command)
    formatted = formatter(result) if formatter else json.dumps(result, indent=2, ensure_ascii=False)

    print(json.dumps(result, indent=2, ensure_ascii=False) if args.as_json else formatted)

    if result["status"] == "config_error":
        return EXIT_CONFIG_ERROR
    return EXIT_OK if result["ok"] else EXIT_NOT_READY


if __name__ == "__main__":
    sys.exit(main())
