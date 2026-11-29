# TradingView MCP / CLI – Control TradingView with AI. Charts, Alerts, Pine Script and Backtests

*Deutsche Fassung: [README.md](README.md)*

MCP server and command line that let an AI (or you) operate TradingView in the browser: switch charts, set indicators, write and save Pine scripts, test strategies, replay bars, manage alerts and watchlists, draw, take pictures of the chart.

The suite drives the **running TradingView page** in a visible browser window via the Chrome DevTools Protocol. No API client, no scraper, no requests to TradingView servers. You watch what happens live and can step in at any time.

> Experimental learning platform for private use. Read the [notice at the end](#important-notice) before first use.

![A strategy written by the AI on the chart, with the Strategy Tester's key figures and equity curve below](assets/readme-screenshot.png)

*A strategy written by the AI on the daily chart, with the Strategy Tester below, from which the metrics come back as numbers.*

## What you can do with it

- **Control the chart** — symbol, timeframe, chart style, visible range, multiple chart panes, tabs
- **Indicators** — search, add, change settings, show and hide, read values
- **Pine Script** — write, lint, compile, save, rename, copy scripts, read source (including published open-source community scripts)
- **Backtests** — put a strategy on the chart, get metrics, trade list and equity curve as real numbers
- **Bar replay** — play from a date, step bar by bar, pause
- **Alerts and watchlists** — create, read, remove; read fired alerts
- **Drawing** — place, read and remove any of TradingView's drawing tools
- **Layouts** — create, switch, save, rename
- **Images** — screenshot of the chart page or a section of it

The full list with status is below under [Available tools](#available-tools).

## How to use it

### 1. Have it installed

The easiest way: hand the repo to your AI and let it set things up together with you. In Claude Code (or any other agent with file access and MCP support), for example:

> Install https://github.com/smartsys/tradingview-mcp locally, set up the MCP server and the skill, and start the automation browser so I can log in to TradingView.

The AI reads this README and works through the steps below. You only have to do two things yourself:

1. **Pick a browser** if several Chromium browsers are installed. Do not use your everyday browser, use a second one (why is explained [below](#recommended-setup-a-separate-browser-for-automation)).
2. **Log in to TradingView** when the automation window opens. Once; the login stays in the profile.

No restart of the agent is needed. It loads the MCP server on its next start; until then the AI operates everything through the CLI, which knows every command immediately. That is exactly why there are two entry points.

Requirements: Windows, Python 3.10 or newer, a Chromium browser (Chrome, Brave, Edge or Vivaldi) and a TradingView account. Some features such as bar replay or multiple chart panes require a paid TradingView plan.

### 2. The steps in detail

This is the guide the AI follows, and the manual way at the same time.

**Clone and install dependencies.** The code runs **natively on Windows**, because the browser's debug port only listens on `127.0.0.1` of the system the browser runs on. It is not reachable from WSL or a container.

```bat
git clone https://github.com/smartsys/tradingview-mcp.git
cd tradingview-mcp\cdp-agent
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
```

**Choose the browser.** If exactly one Chromium browser is installed, the suite finds it by itself. Otherwise copy `.env.example` in the project root to `.env` and set `TV_BROWSER`; every line there has an example.

**Start the browser and check the connection.** The first command opens the automation window where the user logs in. The second reports four states separately: browser running, port open, CDP responding, chart page loaded.

```bat
.venv\Scripts\python.exe cli\main.py tv_system_launch_browser
.venv\Scripts\python.exe cli\main.py tv_system_get_health
```

**Register the MCP server.** For Claude Code, in the `.mcp.json` of the project you work in (adjust paths):

```json
{
  "mcpServers": {
    "tv": {
      "type": "stdio",
      "command": "C:\\Projects\\tradingview-mcp\\cdp-agent\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Projects\\tradingview-mcp\\cdp-agent\\mcp_server\\server.py"]
    }
  }
}
```

Other MCP-capable agents use the same command as a stdio server. The entry takes effect on the agent's next start; in the running session everything continues through the CLI.

**Set up the skill.** `documentation/skills/ds-tv-mcp/` holds the operating knowledge for the AI: which tool when, what it can break, in which order a script is created. For Claude Code, copy the folder to `~/.claude/skills/ds-tv-mcp/`. Without the skill the AI knows only the tool names, not the pitfalls. The skill is written in German.

### 3. Example prompt

Then tell your AI what you want. For example:

> Build me a trend-following strategy: enter long when the EMA 50 crosses above the EMA 200 and the RSI(14) is above 50, exit on the opposite cross. Starting capital 10,000 USDT, 95 % of equity per trade, 0.1 % commission. Write the Pine script, create a layout named `trend_ema_001` and put the strategy on that chart. Test it on BINANCE:BTCUSDT on the daily chart: entries from 2020 until today, a position still open at the end is closed at the last price. Tell me net profit, maximum drawdown, win rate and the number of trades.

The AI creates the layout, writes and saves the script, compiles it, reads the results from the Strategy Tester and answers with numbers. Every step is visible in the browser window.

### Command line

Every tool is also a CLI subcommand with the same name. Parameters become `--kebab-case` flags, `--json` returns the raw result:

```bat
.venv\Scripts\python.exe cli\main.py tv_chart_set_symbol --symbol BINANCE:BTCUSDT
.venv\Scripts\python.exe cli\main.py tv_data_get_ohlcv --count 200 --json
.venv\Scripts\python.exe cli\main.py tv_pine_save --help
```

## Design

One core, two entry points: the logic lives in `cdp-agent/tools/`; MCP server and CLI are thin shells over it and expose the same set of functions.

The suite **stores no data of its own** — no database, no cache. Every result comes back as an MCP response, on stdout, or in a file you name in the call. It writes to disk only what you explicitly assign to it: an export file, the screenshot directory or the task list from the configuration. It sends nothing anywhere and assumes no target system.

## Recommended setup: a separate browser for automation

**Do not use the browser you work in for automation.** This is not a precaution, it saves you daily trouble.

The reason lies in Chromium: the debug port opens only at start-up and only for the **first** instance of a profile. If you start your everyday browser a second time with the debug flag, it just hands the command to the already running instance and exits — you get a window, but no control. In practice that would mean closing your everyday browser every time before the tool starts. On top of that, the debug port would sit on your real, logged-in profile.

Two ways — the first is recommended:

**A — A second browser used only for automation (recommended).** For example Brave or Edge next to your everyday Chrome. The cleanest separation: own extensions, own settings, own login — and impossible to mix up when switching windows. Your everyday browser is never touched, and extensions such as ad blockers cannot interfere with the automation. Set up once, it stays set up.

**B — A separate profile in your existing browser (alternative).** Nothing to install: the tool starts your browser with a separate profile directory; your everyday profile stays untouched and keeps running in parallel. Technically equivalent — only both windows share the same application, look the same and are easier to confuse day to day.

Both work with any **Chromium** browser — Chrome, Brave, Edge, Vivaldi. Collisions happen only between two instances of the same profile, never between two profiles and never between two browsers.

In both cases you log in to TradingView **once** in the automation browser; the login stays in its profile. The window remains visible — you can watch what the tool does and intervene at any time.

> A valid TradingView subscription is required. The debug port stays on `127.0.0.1` and is never exposed to the network.

## Configuration

Only needed if several browsers are installed or you want to deviate from the defaults. If exactly one Chromium browser is present, it is found automatically and you configure nothing.

| Variable | Meaning | Default |
|---|---|---|
| `TV_BROWSER` | `chrome`, `brave`, `edge`, `vivaldi` — or a full path to the `.exe` | detected automatically |
| `TV_BROWSER_PROFILE` | Directory for the automation profile | own profile next to the application |
| `TV_DEBUG_PORT` | Port the browser listens on | `9222` |
| `TV_TODO_PATH` | File that `tv_dev_add_todo` appends its notes to | **none** |

If several browsers are installed and `TV_BROWSER` is not set, the tool aborts with a list of what it found instead of guessing.

The last variable exists only for `tv_dev_add_todo`, which records an observation in the author's task list. It has **no default**: without an entry the tool reports `nicht_eingerichtet` (not set up) and does nothing. Use absolute paths — a relative one depends on the working directory of the respective process.

Values are set in one of three places — whatever is higher wins:

1. **CLI flag** — `--browser`, `--profile`, `--port` for the one-off case
2. **The `env` block of your MCP server entry** — the normal case for the agent route
3. **`.env` in the application directory** — convenient for permanent CLI use

**Two browsers side by side** (for example a working and a development browser with separate TradingView accounts): `TV_TARGET=dev` or `prod` in `.env` selects a set of variables. Instead of the plain names, `TV_DEV_BROWSER_PROFILE`, `TV_DEV_DEBUG_PORT` and `TV_DEV_CHART_URL` or `TV_PROD_BROWSER_PROFILE` and `TV_PROD_DEBUG_PORT` then apply. Profile and port are then required, and each set needs its own port. Switch with `--tv-target prod` — as a CLI flag or as a start argument of the MCP server (`"args": ["...\\server.py", "--tv-target", "prod"]`). Without `TV_TARGET` the plain names above apply.

## Tests

Two levels, separated by what they can prove:

- **Mock suite** — pure Python logic against stored CDP responses, no browser. Runs anywhere and is the normal case:
  ```bat
  cd cdp-agent
  .venv\Scripts\python.exe -m pytest
  ```
- **Live tests** — check the JavaScript building blocks against the running browser with a logged-in TradingView page. They always run against the development set (`TV_DEV_BROWSER_PROFILE`, `TV_DEV_DEBUG_PORT`, `TV_DEV_CHART_URL` with a dedicated test layout; plus `TV_DEV_CHART_URL_2` for the layout switch), create their own scaffolding and clean it up afterwards. They act on the chart, take about ten minutes and are started by hand:
  ```bat
  .venv\Scripts\python.exe -m pytest -m live
  ```

Never two live runs at once, and never a live run next to your own CLI calls: there is only one chart state, and a second access makes both results worthless. Live tests never run on a layout you are working on.

## Available tools

Every tool is reachable through both entry points: as an MCP tool and as a CLI subcommand of the same name (`--help` shows the parameters). The **Status** column tells you what already exists: `built` is implemented and callable, `planned` is only an intention without code. Names follow the pattern `tv_<group>_<action>`. The tools' own descriptions and messages are in German.

<!-- TOOL-TABLE START — generated from the project's tool overview, do not edit by hand -->

**102 tools in 14 groups — 96 built, 6 planned.**

| Tool | What it does | Status |
|---|---|---|
| **Chart** (9 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_chart_get_state` | Reads the chart state | built |
| `tv_chart_set_symbol` | Changes the symbol of a chart | built |
| `tv_chart_set_timeframe` | Changes the timeframe | built |
| `tv_chart_set_candle_type` | Changes the chart style: candles, line, Renko | built |
| `tv_chart_get_visible_range` | Reads the visible time range | built |
| `tv_chart_set_visible_range` | Shows a specific time range | built |
| `tv_chart_scroll_to_date` | Jumps to a date without changing the zoom level | built |
| `tv_chart_symbol_info` | Reads the master data of the chart's symbol | built |
| `tv_symbol_search` | Searches symbols by keyword | built |
| | | |
| **Indicators** (10 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_indicator_chart_get_inputs` | Reads an indicator's settings, not its values | built |
| `tv_indicator_search_add_chart` | Puts the best search hit on the chart | built |
| `tv_indicator_chart_set_inputs` | Changes an indicator's settings | built |
| `tv_indicator_chart_set_visibility` | Shows or hides an indicator | built |
| `tv_indicator_chart_remove_by_id` | Removes a study from the chart | built |
| `tv_indicator_search_dialog_find` | Opens the indicator search, filters by a keyword and leaves it open | built |
| `tv_indicator_search_dialog_add` | Adds a selected row from the open indicator search to the chart | built |
| `tv_indicator_search_dialog_open` | Opens the indicator search without filtering | built |
| `tv_indicator_search_dialog_close` | Closes the indicator search | built |
| `tv_indicator_search_dialog_scroll` | Scrolls the result list of the open indicator search | built |
| | | |
| **Pine Script** (18 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_pine_set_editor_source` | Writes code into the editor | built |
| `tv_pine_get_editor_source` | Reads the code from the editor | built |
| `tv_pine_compile_and_add_to_chart` | Compiles the code and puts the script on the chart | built |
| `tv_pine_get_compile_errors` | Reads the compile errors of the last compile run without touching the chart | built |
| `tv_pine_get_runtime_errors` | Reads errors that occur while the script calculates on the chart | built |
| `tv_pine_lint_source_text_offline` | Checks given source text for typical mistakes, without browser or chart | built |
| `tv_pine_save` | Saves the script from the editor to the cloud | built |
| `tv_pine_create_editor_template` | Creates an empty script template in the editor | built |
| `tv_pine_get_script_source` | Reads the source of a saved script without touching the editor | built |
| `tv_pine_open_script_in_editor` | Opens a saved script and binds the editor session to it | built |
| `tv_pine_rename_editor_name` | Renames the editor name of a saved script (the library entry) | built |
| `tv_pine_list_scripts` | Lists all saved scripts | built |
| `tv_pine_get_editor_name` | Tells what the script open in the editor is called in the library | built |
| `tv_pine_get_code_name` | Reads the name from the indicator()/strategy() call in the editor text | built |
| `tv_pine_rename_code_name` | Sets the name in the indicator()/strategy() call in the editor text | built |
| `tv_pine_delete_script` | Permanently deletes a saved Pine script from the cloud | built |
| `tv_pine_create_copy_from_script` | Creates a copy of a saved script under a new name | built |
| `tv_pine_open_chart_indicator_source` | Reads the source of an indicator on the chart, including published open-source scripts by others | built |
| | | |
| **Data** (11 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_data_get_ohlcv` | Reads the chart's price bars | built |
| `tv_data_get_indicator_values` | Reads the numeric indicator values at the last bar | built |
| `tv_data_get_symbol_quote_by_chart_switch` | Reads the current price | built |
| `tv_data_get_market_depth` | Reads the order book | built |
| `tv_data_get_strategy_results` | Reads the strategy test metrics | built |
| `tv_data_get_strategy_trades` | Reads the strategy test trade list | built |
| `tv_data_get_strategy_equity_curve` | Builds the equity curve from the trades | built |
| `tv_data_get_pine_lines` | Reads the price lines a script has drawn | built |
| `tv_data_get_pine_labels` | Reads the labels a script has drawn | built |
| `tv_data_get_pine_tables` | Reads the tables a script displays | built |
| `tv_data_get_pine_boxes` | Reads the price zones a script has drawn | built |
| | | |
| **Multi-chart** (3 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_multichart_list_charts` | Lists the chart panes | built |
| `tv_multichart_set_grid` | Changes the chart pane grid | built |
| `tv_multichart_set_active_chart` | Makes a chart pane the active one | built |
| | | |
| **Browser tabs** (4 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_tab_list` | Lists the open tabs | built |
| `tv_tab_open_new_and_activate` | Opens a new tab and continues working there | built |
| `tv_tab_set_active_for_tools` | Sets which tab the tools address | built |
| `tv_tab_close` | Closes a tab | built |
| | | |
| **Layouts** (5 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_layout_list` | Lists the saved chart layouts | built |
| `tv_layout_switch` | Loads a saved chart layout | built |
| `tv_layout_new_and_activate` | Creates a new, empty chart layout | built |
| `tv_layout_save` | Saves the current chart into the bound layout | built |
| `tv_layout_rename` | Renames the bound chart layout | built |
| | | |
| **System** (4 built, 2 planned) | | |
| **Tool** | **What it does** | **Status** |
| `tv_system_ensure_chart_session_ready` | Brings browser and chart page into a working state | built |
| `tv_system_get_health` | Reports the connection state | built |
| `tv_system_launch_browser` | Starts the automation browser | built |
| `tv_system_get_object_inventory` | Counts scripts, lists, alerts and drawings in one call and reports what the Pine editor session is bound to | built |
| `tv_system_list_api_paths` | Lists the reachable TradingView interfaces for diagnosis | planned |
| `tv_system_update_server` | Updates the suite to the latest version | planned |
| | | |
| **UI** (6 built, 2 planned) | | |
| **Tool** | **What it does** | **Status** |
| `tv_ui_get_panel_state` | Reports which panels are open | built |
| `tv_ui_open_panel` | Opens a side panel | built |
| `tv_ui_click_element` | Clicks a UI element | built |
| `tv_ui_click_at_position` | Clicks at an exact screen position | built |
| `tv_ui_capture_screenshot` | Takes an image of the running chart page, whole or cropped | built |
| `tv_ui_close_panel` | Closes a side panel | built |
| `tv_ui_hover_element` | Moves the mouse over a UI element | planned |
| `tv_ui_press_keys` | Presses keys and shortcuts | planned |
| | | |
| **Replay** (7 built, 2 planned) | | |
| **Tool** | **What it does** | **Status** |
| `tv_replay_start` | Starts bar replay at a date | built |
| `tv_replay_step_bars` | Steps forward a number of bars | built |
| `tv_replay_set_autoplay` | Lets the replay run on its own | built |
| `tv_replay_get_status` | Reports position, profit and current date | built |
| `tv_replay_stop` | Ends the replay, back to real time | built |
| `tv_replay_reset_to_start` | Resets the replay to its starting point | built |
| `tv_replay_jump_to_end` | Jumps to the end of the replay but stays in replay mode | built |
| `tv_replay_place_order` | Buys or sells in replay | planned |
| `tv_replay_close_position` | Closes an open replay position | planned |
| | | |
| **Alerts** (4 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_alert_create_price_alert` | Creates a price alert | built |
| `tv_alert_list_definitions` | Lists the configured alerts | built |
| `tv_alert_delete_one_by_id` | Deletes exactly one alert | built |
| `tv_alert_list_triggered_events` | Lists the alerts that have fired | built |
| | | |
| **Watchlist** (8 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_watchlist_get_active_list_symbols` | Reads the symbols of a watchlist | built |
| `tv_watchlist_add` | Adds one or more symbols to a watchlist | built |
| `tv_watchlist_remove_symbols` | Removes symbols from a watchlist | built |
| `tv_watchlist_remove_all_symbols` | Empties a list; the list itself remains | built |
| `tv_watchlist_delete_entire_list` | Deletes a list including its contents | built |
| `tv_watchlist_new` | Creates a new, empty watchlist | built |
| `tv_watchlist_list_all_lists` | Lists all watchlists | built |
| `tv_watchlist_set_active_list` | Makes a named watchlist the active list permanently | built |
| | | |
| **Drawing** (6 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_draw_create_drawing` | Draws a tool on the chart | built |
| `tv_draw_list_drawings` | Lists all drawings on the chart | built |
| `tv_draw_get_properties` | Reads properties and points of a drawing | built |
| `tv_draw_remove_drawings` | Removes exactly one drawing | built |
| `tv_draw_remove_all_drawings` | Removes all drawings | built |
| `tv_draw_list_available_tools` | Names all drawable tools | built |
| | | |
| **Development of this suite** (1 built) | | |
| **Tool** | **What it does** | **Status** |
| `tv_dev_add_todo` | Appends an observation to the end of this project's task list: a defect, a missing tool or an extension | built |

<!-- TOOL-TABLE END -->

## Important notice

**This is an experimental learning platform, not a product.** It was built to understand how TradingView can be operated from an AI. It is not intended for, and not suitable for, trading real money.

**TradingView does not allow this.** The suite accesses undocumented internal interfaces of the web application and automates its user interface. TradingView's terms of use prohibit automated access and reverse engineering. **Anyone who uses this suite risks having their TradingView account suspended and losing their subscription.** This is not a theoretical clause; it is the rule this tool breaks.

**Every TradingView update can break everything.** The internal interfaces are not stable. A tool that works today may silently return wrong values tomorrow or do nothing at all.

**The tools write to your account.** Layouts, scripts, alerts, lists: whatever the AI creates, changes or deletes is real. Deleting a Pine script is irreversible on TradingView. Work with a separate account or on layouts you can afford to lose.

**No warranty.** No affiliation with TradingView Inc. No guarantee of correctness, completeness or availability. Backtest results are not trading advice. Use exclusively at your own risk and for personal, educational and research purposes. No TradingView data is transmitted, stored or redistributed. License: [MIT](LICENSE).


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
