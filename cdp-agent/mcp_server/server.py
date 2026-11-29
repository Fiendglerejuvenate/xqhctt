# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""MCP-Server (stdio) — duenne Huelle ueber tools/, ohne eigene Logik.

Tool-Liste und JSON-Schema entstehen aus der Registry (`tools/registry.py`)
— diese Datei traegt keine Tool-Definitionen mehr von Hand ein.

Start:
    cdp-agent\\.venv\\Scripts\\python.exe cdp-agent\\mcp_server\\server.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# `cdp-agent/` importierbar machen — der Ordnername traegt einen Bindestrich und
# ist damit selbst kein Paketname.
sys.path.append(str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402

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
from tools.registry_adapters import apply_server_arguments, register_mcp_tools  # noqa: E402

server = FastMCP("tv-mcp")
register_mcp_tools(server)


def main() -> None:
    apply_server_arguments()
    server.run()


if __name__ == "__main__":
    main()
