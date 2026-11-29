# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`ui_open_panel` -- oeffnet/schliesst eines von fuenf Panels.

Fachlich UI-Gruppe (Stufe C), hier mitgebaut, weil die drei Strategy-Tester-
Datentools (`tools/strategy_common.py`) genau den `strategy-tester`-Zweig als
Baustein brauchen -- zwei Anlaeufe fuer dieselbe Funktion waeren teurer als
einer.

**Kein Chart-Lock**: kein Panel hier aendert Symbol, Aufloesung oder
Study-Sichtbarkeit -- identisches Prinzip zu `data_depth.py` ("das Chart-Lock
betrifft den Chart-*Zustand*, nicht jedes UI-Panel").

Vier verschiedene, alle live gemessene (23.07.2026) Mechaniken je Panel:
- `pine-editor`: bestehende `tools/pine_common.py`, keine
  Duplikation.
- `watchlist`/`alerts`: rechte Widgetbar-Leiste, ein Klick auf `[data-name=
  "base"|"alerts"]` -- Klick auf die bereits aktive Seite schliesst die ganze
  Leiste, Klick auf eine andere Seite schaltet um (gemessen).
- `strategy-tester`: `window.TradingView.bottomWidgetBar.show()/hide()` --
  offizielle JS-API (dieselbe Familie wie `chart_depth_get.js`), kein
  DOM-Klick. Der im Vorgaenger defekte Zweig.
- `trading`: **Umschalt-Weg gemessen, aber bewusst nicht durchgeklickt**
  (23.07.2026, Nachpruefung -- widerlegt die urspruengliche
  Einschaetzung "kein erreichbarer Weg", s. `cdp/js/ui_panel_trading_probe.js`
  fuer den vollstaendigen Messweg). `#header-toolbar-trade-desktop` ist ein
  echter, klickbarer Knopf; ein Klick darauf oeffnet aber nur eine
  Broker-Auswahl, deren Auswahl wiederum eine explizite "Verbinden"-
  Bestaetigung verlangt -- ERST die wuerde tatsaechlich ein Broker/
  Papierhandel-Konto verbinden. Diese Kontoaenderung trifft das Tool nicht
  ungefragt. Meldet ehrlich `ok:false` mit `reason:"broker_connection_required"`.
  **Nachtrag 24.07.2026:** der Live-Test dazu wirkte zeitweise
  rot ("Dialog erscheint nicht mehr", auch bei einem Nachbartest
  beobachtet) -- Ursache war KEIN weggefallener Weg, sondern ein
  einmaliger Lazy-Load: der ALLERERSTE Klick auf diesen Knopf seit
  Tab-Start laedt offenbar erst einen JS-Chunk nach (bei isoliertem Testlauf
  reichten dafuer 3s Wartezeit nicht), jeder folgende Klick in derselben
  Tab-Sitzung oeffnete den Dialog danach zuverlaessig (5/5, je < 1s). Live
  erneut breit nachgemessen (Wegwerf-Skripte): kein
  struktureller Wegfall, s. Test fuer den robusten Poll-Wait.
  **KORRIGIERT 26.07.2026 -- der frueher hier
  behauptete "dauerhaft blockierte Broker-Dialog-Weg nach einem
  `pine_compile_and_add_to_chart`" existiert nicht.** Der fruehere Befund war eine
  Fehldeutung: gemessen wurde jeweils mit noch OFFENEM Pine-Editor. Dessen
  `position:fixed`-Dialog liegt geometrisch ueber dem Trade-Knopf --
  `document.elementFromPoint()` auf dem Knopf-Mittelpunkt liefert dann den
  Dialog-Kopf statt des Knopfs. Umschalt-Test auf EINEM Tab, fuenf Sonden:
  Editor zu -> Dialog nach 0,28 s; Editor auf -> keiner (12 s gepollt);
  Editor zu -> Dialog nach 0,02 s; nach vollem `pine_compile_and_add_to_chart` mit offenem
  Editor -> keiner; Editor zu -> Dialog nach 0,02 s. Weder neuer Tab noch
  Reload noetig; beide halfen frueher nur, weil sie den offenen Dialog
  mitentfernen. Dass reine Panel-Toggles "nicht vergifteten", passt dazu:
  die schlossen ihr Panel wieder. `pine_compile_and_add_to_chart` laesst den Editor offen.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from . import pine_common
from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool

PANELS = ("pine-editor", "strategy-tester", "watchlist", "alerts", "trading")

# data-name des Widgetbar-Buttons je Panel -- "watchlist" heisst dort "base"
# (Watchlist, Details & Nachrichten zusammen), gemessen 23.07.2026.
_WIDGETBAR_BUTTON = {"watchlist": "base", "alerts": "alerts"}

_WIDGETBAR_STATE_EXPRESSION = load_js("ui_panel_widgetbar_state")
_STRATEGY_TESTER_STATE_EXPRESSION = load_js("ui_panel_strategy_tester_state")
_TRADING_PROBE_EXPRESSION = load_js("ui_panel_trading_probe")


async def _toggle_pine_editor(client, action: str) -> dict:
    before = await pine_common.is_editor_open(client)
    if action == "open":
        after = True if before else await pine_common.ensure_editor_open(client)
    else:
        if before:
            await pine_common.close_editor(client)
            after = await pine_common.is_editor_open(client)
        else:
            after = False
    return {"ok": True, "before_open": before, "after_open": after}


async def _toggle_widgetbar_panel(client, panel: str, action: str) -> dict:
    button_name = _WIDGETBAR_BUTTON[panel]
    state = await client.evaluate(_WIDGETBAR_STATE_EXPRESSION)
    if not state.get("ok"):
        return {"ok": False, "reason": state.get("reason", "widgetbar_unavailable")}
    before_open = bool(state.get("open")) and state.get("active_page") == panel

    needs_click = (action == "open" and not before_open) or (action == "close" and before_open)
    if not needs_click:
        return {"ok": True, "before_open": before_open, "after_open": before_open}

    click_expression = render_js("ui_panel_widgetbar_click", BUTTON_NAME=safe_string(button_name))
    clicked = await client.evaluate(click_expression)
    if not clicked.get("ok"):
        return {"ok": False, "reason": clicked.get("reason", "click_failed")}

    after_state = await client.evaluate(_WIDGETBAR_STATE_EXPRESSION)
    after_open = bool(after_state.get("open")) and after_state.get("active_page") == panel
    return {"ok": True, "before_open": before_open, "after_open": after_open}


async def _toggle_strategy_tester(client, action: str) -> dict:
    state = await client.evaluate(_STRATEGY_TESTER_STATE_EXPRESSION)
    if not state.get("ok"):
        return {"ok": False, "reason": state.get("reason", "widget_bar_unavailable")}
    if action == "open" and not state.get("available"):
        # Kein Strategie-Report auf dem Chart -- es gibt nichts zu oeffnen
        # (Kriterium: kein leerer Erfolg vortaeuschen).
        return {"ok": False, "reason": "no_strategy_report"}

    before_open = bool(state.get("visible"))
    wanted_action = "show" if action == "open" else "hide"
    needs_toggle = (action == "open" and not before_open) or (action == "close" and before_open)
    if not needs_toggle:
        return {"ok": True, "before_open": before_open, "after_open": before_open}

    toggle_expression = render_js("ui_panel_strategy_tester_toggle", ACTION=safe_string(wanted_action))
    toggled = await client.evaluate(toggle_expression)
    if not toggled.get("ok"):
        return {"ok": False, "reason": toggled.get("reason", "toggle_failed")}

    after_state = await client.evaluate(_STRATEGY_TESTER_STATE_EXPRESSION)
    after_open = bool(after_state.get("visible")) if after_state.get("ok") else before_open
    return {"ok": True, "before_open": before_open, "after_open": after_open}


async def _toggle_trading_panel(client, action: str) -> dict:
    """`#header-toolbar-trade-desktop` ist real und klickbar, fuehrt aber nur
    zu einer Broker-Auswahl mit nachgelagerter "Verbinden"-Bestaetigung --
    diese Kontoaenderung trifft das Tool nicht ungefragt (s. Moduldocstring,
    `cdp/js/ui_panel_trading_probe.js` fuer den vollstaendigen Messweg).

    Der Broker-Sonderfall gilt nur fuers Oeffnen. Fuers Schliessen liest
    derselbe Baustein den tatsaechlichen Panel-Zustand mit (`panel_open`,
    ueber `.layout__area--tradingpanel` gemessen): ist er bereits zu, ist der
    Aufruf ein gemessener No-op; ist er offen -- etwa weil der Nutzer selbst
    eine Broker-/Paper-Trading-Verbindung hergestellt hat --, sagt das Tool
    ehrlich ab, statt einen ungemessenen Zustand zu behaupten. Es gibt keinen
    gebauten Klickpfad zum Schliessen: der Trade-Knopf oeffnet nachweislich
    nur den Broker-Dialog, kein Panel-Umschalter."""
    probe = await client.evaluate(_TRADING_PROBE_EXPRESSION)
    if action == "close":
        if probe.get("panel_open"):
            return {"ok": False, "reason": "trading_panel_close_not_built"}
        return {"ok": True, "before_open": False, "after_open": False}
    return {"ok": False, "reason": probe.get("reason", "broker_connection_required")}


async def ensure_strategy_tester_open(client) -> dict:
    """Best-effort: oeffnet das Strategie-Tester-Footer-Panel, falls ein
    Report vorhanden ist. Wirft nie -- der Report selbst rechnet unabhaengig
    vom Panel-Zustand im Hintergrund (gemessen), das hier ist nur
    die geforderte, deklarierte UI-Nebenwirkung. Wiederverwendet von
    `tools/strategy_common.py`, kein eigenes Chart-Lock (s. Moduldocstring)."""
    try:
        result = await _toggle_strategy_tester(client, "open")
    except Exception as exc:  # noqa: BLE001 -- best-effort, s. Docstring
        return {"ok": False, "reason": "exception", "detail": str(exc)}
    return result


async def _panel_toggle_body(overrides: Optional[dict], action: str, *, config=None) -> dict:
    """Gemeinsamer Koerper von `tv_ui_open_panel` und `tv_ui_close_panel` --
    beide Tools rufen ihn mit festem `action`-Wert auf, kein zweiter Nachbau
    der Panel-Mechanik (Vorbild: `chart_control.set_symbol_locked_body()`,
    das sich `tv_chart_set_symbol` und `tv_data_get_symbol_quote_by_chart_switch`
    teilen)."""
    overrides = overrides or {}
    panel = overrides.get("panel")
    if panel not in PANELS:
        return build_result(False, "invalid_parameter", data={"detail": f"panel muss einer von {PANELS} sein"})

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    if panel == "pine-editor":
        result = await _toggle_pine_editor(client, action)
    elif panel in ("watchlist", "alerts"):
        result = await _toggle_widgetbar_panel(client, panel, action)
    elif panel == "strategy-tester":
        result = await _toggle_strategy_tester(client, action)
    else:
        result = await _toggle_trading_panel(client, action)

    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason", "panel_toggle_failed"),
            data={"panel": panel, "detail": result.get("detail", "")},
        )

    applied = result.get("before_open") != result.get("after_open")
    side_effects = []
    if applied:
        side_effects.append("panel_geoeffnet" if action == "open" else "panel_geschlossen")

    return build_result(
        True,
        "ok",
        data={
            "panel": panel,
            "before_open": result.get("before_open"),
            "after_open": result.get("after_open"),
            "applied": applied,
        },
        side_effects=side_effects,
    )


@tool(
    name="tv_ui_open_panel",
    description=(
        "Öffnet eines von fünf Panels: 'pine-editor' (bestehende "
        "Editor-Mechanik), 'watchlist'/'alerts' (rechte Widgetbar-Leiste), "
        "'strategy-tester' (Footer-Panel über die offizielle "
        "bottomWidgetBar-API -- der im Vorgänger defekte Zweig), 'trading' "
        "(Handelspanel -- der Trade-Knopf im Header ist real und klickbar, "
        "führt aber nur zu einer Broker-Auswahl mit nachgelagerter "
        "'Verbinden'-Bestätigung; diese Kontoaenderung trifft das Tool nicht "
        "ungefragt, meldet ehrlich ok:false mit reason:"
        "'broker_connection_required'). Ist das Panel bereits offen, ist der "
        "Aufruf ein No-op (applied:false). Zum Schließen: tv_ui_close_panel."
    ),
    side_effects=(
        "öffnet ein UI-Panel -- kein Chart-Zustand betroffen (das "
        "Chart-Lock gilt nur Symbol/Timeframe/Study-Sichtbarkeit); "
        "tatsächlich eingetretene Änderung steht in side_effects des "
        "Ergebnisses"
    ),
    smoke=SmokeCall(params={"panel": "watchlist"}),
    returns="Kontrakt-Ergebnis; data trägt panel, before_open, after_open, applied",
    params=(
        Param("panel", str, required=True, description=f"einer von {', '.join(PANELS)}"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def ui_open_panel(overrides: Optional[dict] = None, *, config=None) -> dict:
    return await _panel_toggle_body(overrides, "open", config=config)


@tool(
    name="tv_ui_close_panel",
    description=(
        "Schließt eines von fünf Panels: 'pine-editor' (bestehende "
        "Editor-Mechanik), 'watchlist'/'alerts' (rechte Widgetbar-Leiste), "
        "'strategy-tester' (Footer-Panel über die offizielle "
        "bottomWidgetBar-API), 'trading' (misst den tatsächlichen "
        "Panel-Zustand -- ist er bereits zu, No-op; hat der Nutzer selbst "
        "eine Broker-/Paper-Trading-Verbindung hergestellt und das Panel "
        "steht offen, sagt das Tool ehrlich ab mit reason:"
        "'trading_panel_close_not_built', es gibt keinen gebauten "
        "Klickpfad zum Schließen). Ist das Panel bereits zu, ist der "
        "Aufruf ein No-op (applied:false). Zum Öffnen: tv_ui_open_panel."
    ),
    side_effects=(
        "schließt ein UI-Panel -- kein Chart-Zustand betroffen (das "
        "Chart-Lock gilt nur Symbol/Timeframe/Study-Sichtbarkeit); "
        "tatsächlich eingetretene Änderung steht in side_effects des "
        "Ergebnisses"
    ),
    smoke=SmokeCall(params={"panel": "watchlist"}),
    returns="Kontrakt-Ergebnis; data trägt panel, before_open, after_open, applied",
    params=(
        Param("panel", str, required=True, description=f"einer von {', '.join(PANELS)}"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def ui_close_panel(overrides: Optional[dict] = None, *, config=None) -> dict:
    return await _panel_toggle_body(overrides, "close", config=config)
