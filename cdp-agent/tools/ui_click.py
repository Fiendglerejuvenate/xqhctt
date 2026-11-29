# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_ui_click_element` und `tv_ui_click_at_position` -- die beiden Klick-Tools
der UI-Gruppe.

Derselbe Klick, zwei Zielarten: ueber einen CSS-Selektor (bevorzugt
`[data-name="..."]` -- TradingViews `data-name`-System ist sprachunabhaengig,
textbasierte Selektoren brechen auf `de_DE`) oder ueber Bildschirmkoordinaten.
Fuer die Chartflaeche selbst (Canvas, keine Elemente) gibt es nur den
Koordinatenweg.

Zwei Klickarten beim Element-Tool, beide im Projekt nachweislich noetig:

- `mouse` (Vorgabe): echter CDP-Mausklick auf die Elementmitte
  (`cdp.keyboard.click_at`). `[data-name="set-alert-button"]` reagiert NUR
  darauf, ein synthetisches `.click()` blieb dort wirkungslos, ohne einen
  Fehler zu melden (gemessen 28.07.2026, `cdp/js/alert_create_open_button_rect.js`).
- `dom`: synthetisches `element.click()`. Der Ausweichweg fuer Elemente, die
  ausserhalb des Sichtbereichs liegen oder von einem Overlay verdeckt sind --
  fuer Dialog-Innereien im Projekt gemessen ausreichend
  (`cdp/js/alert_dialog_click_selector.js`, `ui_panel_widgetbar_click.js`).

**Was diese Tools nicht messen: ob die Anwendung auf den Klick reagiert hat.**
Gemeldet wird, dass der Klick an einer gemessenen Stelle abgesetzt wurde und
was dort lag. Ob daraufhin ein Dialog aufging, ein Symbol wechselte oder gar
nichts geschah, beantwortet ein lesendes Tool danach -- diese beiden behaupten
es nicht.

Was der `mouse`-Weg dagegen sehr wohl misst, statt es zu behaupten: dass an der
Elementmitte auch tatsaechlich dieses Element liegt (`cdp/js/ui_click_element_probe.js`).
Ist es verdeckt, sagt das Tool ab, statt einen Klick abzusetzen, der ein
fremdes Element trifft.

**Chart-Lock**: ein freier Klick kann alles treffen, auch Symbol, Timeframe
oder Study-Sichtbarkeit. Beide Tools nehmen deshalb das Chart-Lock -- anders
als `tools/ui_panel.py`, das genau fuenf Panels kennt und von keinem davon der
Chart-Zustand beruehrt wird.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import render_js
from cdp.keyboard import click_at
from cdp.sanitize import require_finite, safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeCall, SmokeSkip, tool

CLICK_METHODS = ("mouse", "dom")

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

# Feldauswahl. `x`/`y`
# bleiben bei `method='mouse'` Standard (Korrektur 20.08.2026):
# die Live-Tests lesen sie als Nachweis der getroffenen Stelle. `rect` und
# `viewport` beschreiben die Messung VOR dem Klick, nicht das Klickziel selbst
# -- Diagnose. `covered_by`/`detail` stehen nur in Fehlerantworten, die die
# Feldauswahl ohnehin nie anfasst (s. `field_selection.py`); als Diagnose
# angemeldet, damit eine explizite Anforderung nicht an "unknown_field"
# scheitert.
UI_CLICK_ELEMENT_FIELDS = FieldSpec(
    fields=(
        Field("selector", standard=True),
        Field("method", standard=True),
        Field("target", standard=True),
        Field("x", standard=True),
        Field("y", standard=True),
        Field("rect", kind=DIAGNOSTIC),
        Field("viewport", kind=DIAGNOSTIC),
        Field("covered_by", kind=DIAGNOSTIC),
        Field("detail", kind=DIAGNOSTIC),
    ),
)


async def _click_element_dom(client, selector: str) -> dict:
    """Synthetisches `element.click()` -- erreicht auch verdeckte und
    ausgescrollte Elemente, loest aber nicht ueberall aus (s. Moduldocstring)."""
    clicked = await client.evaluate(render_js("ui_click_element_dom", SELECTOR=safe_string(selector)))
    if not clicked.get("ok"):
        return build_result(
            False,
            clicked.get("reason", "click_failed"),
            data={
                "selector": selector,
                "method": "dom",
                "target": clicked.get("target"),
                "detail": clicked.get("error", ""),
            },
        )
    return build_result(
        True,
        "ok",
        data={"selector": selector, "method": "dom", "target": clicked.get("target")},
        side_effects=["element_geklickt"],
    )


async def _click_element_mouse(client, selector: str) -> dict:
    """Echter CDP-Mausklick auf die Elementmitte -- vorher wird gemessen, dass
    dort auch dieses Element liegt (kein Klick auf gut Glueck)."""
    probe = await client.evaluate(render_js("ui_click_element_probe", SELECTOR=safe_string(selector)))
    if not probe.get("ok"):
        return build_result(
            False,
            probe.get("reason", "element_probe_failed"),
            data={
                "selector": selector,
                "method": "mouse",
                "rect": probe.get("rect"),
                "target": probe.get("target"),
                "detail": probe.get("error", ""),
            },
        )

    common = {
        "selector": selector,
        "method": "mouse",
        "x": probe.get("x"),
        "y": probe.get("y"),
        "rect": probe.get("rect"),
        "target": probe.get("target"),
        "viewport": probe.get("viewport"),
    }

    if not probe.get("in_viewport"):
        return build_result(
            False,
            "element_out_of_viewport",
            data={
                **common,
                "detail": "Elementmitte liegt ausserhalb des Sichtbereichs -- method='dom' klickt auch dort",
            },
        )
    if probe.get("covered"):
        return build_result(
            False,
            "element_covered",
            data={
                **common,
                "covered_by": probe.get("hit"),
                "detail": "an der Elementmitte liegt ein anderes Element -- method='dom' klickt trotzdem",
            },
        )

    await click_at(client, probe["x"], probe["y"])
    return build_result(True, "ok", data=common, side_effects=["element_geklickt"])


@tool(
    name="tv_ui_click_element",
    description=(
        "Klickt ein Bedienelement der Oberfläche an, adressiert über einen "
        "CSS-Selektor -- bevorzugt über `data-name` "
        "(z. B. '[data-name=\"base\"]'), weil TradingViews data-name-System "
        "sprachunabhängig ist und textbasierte Selektoren auf deutscher "
        "Oberfläche brechen. method='mouse' (Vorgabe) setzt einen echten "
        "CDP-Mausklick auf die Elementmitte und misst vorher, dass dort auch "
        "wirklich dieses Element liegt: ist es verdeckt (reason "
        "'element_covered') oder ausgescrollt ('element_out_of_viewport'), "
        "sagt das Tool ab, statt einen Klick ins Blaue zu melden. "
        "method='dom' löst stattdessen ein synthetisches element.click() aus "
        "-- erreicht auch verdeckte Elemente, wird aber von manchen "
        "TradingView-Knöpfen nachweislich ignoriert. "
        "GRENZE: das Tool misst NICHT, ob die Anwendung reagiert hat -- die "
        "Wirkung mit einem lesenden Tool nachprüfen. Für die Chartfläche "
        "(Canvas) gibt es keine Elemente: dafür tv_ui_click_at_position. "
        "Liefert ohne weitere Angabe selector, method, target und bei "
        "method='mouse' zusätzlich x, y; rect und viewport (die Messung vor "
        "dem Klick) kommen nur auf Anforderung (fields, z. B. ['+diagnose'] "
        "oder ['alles']). Eine Fehlerantwort kommt immer vollständig, "
        "einschließlich covered_by/detail."
    ),
    side_effects=(
        "klickt in die laufende Oberfläche -- die Folge hängt am getroffenen "
        "Element und ist vom Tool nicht eingegrenzt (sie kann bis zu Symbol-, "
        "Timeframe- oder Kontoaenderungen reichen); nimmt deshalb das "
        "Chart-Lock. Die Wirkung des Klicks wird nicht gemessen, nur das "
        "Absetzen an der gemessenen Stelle"
    ),
    smoke=SmokeCall(params={"selector": '[data-name="tv-mcp-smoke-nicht-vorhanden"]'}),
    returns=(
        "Kontrakt-Ergebnis; data trägt selector, method, target "
        "(tag/data_name/id) und bei method='mouse' zusätzlich x, y, rect, "
        "viewport -- im Fehlerfall covered_by bzw. detail. Standard-Set: "
        "selector, method, target, bei method='mouse' zusätzlich x, y. "
        "Diagnose: rect, viewport, covered_by, detail"
    ),
    params=(
        Param(
            "selector",
            str,
            required=True,
            description='CSS-Selektor des Elements, bevorzugt [data-name="..."]',
        ),
        Param(
            "method",
            str,
            default="mouse",
            description="mouse = echter Mausklick (Vorgabe), dom = synthetisches element.click()",
        ),
        *_BROWSER_PARAMS,
    ),
    fields=UI_CLICK_ELEMENT_FIELDS,
)
async def ui_click_element(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    selector = overrides.get("selector")
    if not isinstance(selector, str) or not selector.strip():
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "selector ist Pflicht und muss ein nicht-leerer CSS-Selektor sein"},
        )
    method = overrides.get("method") or "mouse"
    if method not in CLICK_METHODS:
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": f"method muss einer von {CLICK_METHODS} sein"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        if method == "dom":
            return await _click_element_dom(client, selector)
        return await _click_element_mouse(client, selector)


@tool(
    name="tv_ui_click_at_position",
    description=(
        "Klickt mit einem echten CDP-Mausklick auf eine genaue Position im "
        "Sichtbereich der Seite (x/y in CSS-Pixeln, Ursprung links oben). "
        "Der einzige Weg auf die Chartfläche selbst -- die ist ein Canvas "
        "und hat keine anklickbaren Elemente. Vor dem Klick wird gemessen, ob "
        "der Punkt überhaupt im Fenster liegt (sonst reason "
        "'position_out_of_viewport') und welcher Knoten dort liegt; beides "
        "steht im Ergebnis. "
        "GRENZE: das Tool misst NICHT, ob die Anwendung reagiert hat -- die "
        "Wirkung mit einem lesenden Tool nachprüfen. Ist das Ziel ein "
        "Bedienelement, ist tv_ui_click_element der stabilere Weg: der "
        "adressiert über data-name und bricht nicht, wenn sich das Layout "
        "verschiebt."
    ),
    side_effects=(
        "klickt in die laufende Oberfläche -- die Folge hängt daran, was an "
        "der Position liegt, und ist vom Tool nicht eingegrenzt (sie kann bis "
        "zu Symbol-, Timeframe- oder Kontoaenderungen reichen); nimmt deshalb "
        "das Chart-Lock. Die Wirkung des Klicks wird nicht gemessen, nur das "
        "Absetzen an der gemessenen Stelle"
    ),
    smoke=SmokeSkip(
        "ein Klick auf eine feste Bildschirmposition trifft die laufende "
        "Oberfläche unkontrolliert -- es gibt keine Koordinate, von der "
        "gemessen wäre, dass sie nichts auslöst"
    ),
    returns="Kontrakt-Ergebnis; data trägt x, y, target (tag/data_name/id), viewport",
    params=(
        Param("x", float, required=True, description="X-Koordinate in CSS-Pixeln, vom linken Rand"),
        Param("y", float, required=True, description="Y-Koordinate in CSS-Pixeln, vom oberen Rand"),
        *_BROWSER_PARAMS,
    ),
)
async def ui_click_at_position(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    try:
        x = require_finite(overrides.get("x"))
        y = require_finite(overrides.get("y"))
    except (TypeError, ValueError) as exc:
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": f"x und y sind Pflicht und muessen endliche Zahlen sein: {exc}"},
        )

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        probe = await client.evaluate(render_js("ui_click_position_probe", X=str(x), Y=str(y)))
        if not probe.get("ok"):
            return build_result(
                False,
                probe.get("reason", "position_probe_failed"),
                data={"x": x, "y": y, "detail": probe.get("error", "")},
            )

        common = {"x": x, "y": y, "target": probe.get("target"), "viewport": probe.get("viewport")}
        if not probe.get("in_viewport"):
            return build_result(
                False,
                "position_out_of_viewport",
                data={**common, "detail": "Position liegt ausserhalb des Fensters"},
            )

        await click_at(client, x, y)
        return build_result(True, "ok", data=common, side_effects=["position_geklickt"])
