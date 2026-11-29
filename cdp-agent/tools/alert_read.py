# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_list_definitions` -- liest die vollständige Alarmliste des Kontos.

**Es gibt keinen Objektweg über `window.TradingViewApi`.** `_alerts` und
`_alertService` lösen dort gemessen dauerhaft zu `null` auf, bei
geschlossenem Panel wie bei offenem Dialog. Ein zweiter Ort trägt aber:
der React-Fiber, der am Kopfleisten-Knopf des Alarm-Panels hängt, führt in
seiner `.return`-Kette zu `memoizedProps.value.viewModel`. `_alertsCollection`
hängt nicht direkt an diesem `viewModel`, sondern eine Ebene tiefer
(gemessen: `viewModel.manage.collection._alertsCollection`) -- die JS-Seite
sucht deshalb, statt einen festen Pfad zu verdrahten (s.
`cdp/js/alert_read_collection.js`). Dort liegt jeder Alarm als
vollständiges Rohmodell, locale-frei.

**Panel-Vorbedingung.** Die drei Kopf-Anker (`alerts-settings-button`,
`alert-sort-button`, `set-alert-button`) existieren NUR, wenn die rechte
Widgetbar auf der Alarm-Seite steht -- steht sie auf der Watchlist, fehlen
sie vollständig im DOM. Dieses Modul stellt die Vorbedingung deshalb selbst
her, über `_toggle_widgetbar_panel(client, "alerts", "open")` direkt
importiert (Vorbild `watchlist_read._ensure_panel_open`), statt sie
vorauszusetzen. Bewusst **kein** Zeilen-Anker als Voraussetzung -- ein
Zeilen-Element gibt es bei einem Konto ohne Alarme gar nicht im DOM, die
Kopf-Anker tragen den Leer-Fall mit.

**Reiter-Vorbedingung.** Das Alarm-Panel hat zwei Reiter, "Alarme" und
"Protokoll" -- `set-alert-button` und die Collection-Anker liegen NUR auf
"Alarme". Der Reiter "Protokoll" wird automatisch aktiv, sobald ein Alarm
auslöst, und dieser Zustand überlebt sowohl `Browser.close` als auch einen
neuen `system_ensure_chart_session_ready` (dieselbe Sitzungs-Wiederherstellung des
Browserprofils wie beim Panel-Zustand selbst) -- ein Konto mit einem
kürzlich ausgelösten Alarm öffnet das Panel deshalb u. U. direkt auf
"Protokoll", und die Collection liefert dort nichts. `_ensure_panel_open()`
stellt deshalb NEBEN dem Panel-Zustand auch den Reiter selbst her
(`switch_alert_tab()` über `cdp/js/alert_switch_tab.js`, sprachunabhängig
über die stabile Element-`id` und `aria-selected`, nie über den
Anzeigetext) -- an dieser EINEN Stelle, damit `alert_write.py`,
`alert_delete.py` und `alert_log.py` sie nicht nachbauen müssen.
`alert_log.py` geht denselben Weg in die Gegenrichtung (Reiter
"Protokoll") und stellt den Ausgangsreiter danach wieder her; dafür nennt
der Baustein den vorher aktiven Reiter mit.

**`_alertsCollection._alerts` ist kein Array, sondern eine `Map`** --
gemessen über `instanceof`/die vorhandenen Methoden (`get`/`set`/`values`/
...). Die JS-Seite prüft die Form (`Array.from(x.values())`), statt
`Array.isArray` anzunehmen, mit zusätzlichem Fallback auf eine
verschachtelte `._alerts`-Eigenschaft bzw. `Object.values()`.

**Locale-Regel:** `threshold` ist ein Float direkt aus `conditions[0].
series[1].value`, nichts wird aus einem Anzeigestring zurückgerechnet.
Trägt die Bedingung keinen `{type:"value"}`-Eintrag in `series` (z. B. ein
Alarm auf eine Trendlinie, der eine `line`-Serie trägt), ist `threshold`
`null` -- kein Fehler.

**Kein Chart-Lock.** Das Alarm-Panel ändert weder Symbol noch Auflösung
noch Study-Sichtbarkeit des Charts.

**Nicht in diesem Modul:** Anlegen und Löschen von Alarmen laufen über
einen anderen, ebenfalls gemessenen Weg (die sichtbare Oberfläche des
Anlegen-/Bearbeiten-Dialogs) und sind hier bewusst nicht gebaut.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import Field, FieldSpec
from .registry import Param, SmokeCall, tool
from .ui_panel import _toggle_widgetbar_panel

_BROWSER_PARAMS = (
    Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

_Sleep = Optional[Callable[[float], Awaitable[None]]]

ALERT_COLLECTION_EXPRESSION = load_js("alert_read_collection")

# Die beiden Reiter des Alarm-Panels: stabile Element-`id` als Anker, die
# Position nur als Rückfallweg (gemessen 30.07.2026, s. Moduldocstring).
ALERTS_TAB_ID = "list"
LOG_TAB_ID = "log"
_TAB_FALLBACK_INDEX = {ALERTS_TAB_ID: 0, LOG_TAB_ID: 1}

# Bounded Retry für den Reiter-Wechsel -- gemessen 28.07.2026: der
# Klick-Effekt (aria-selected-Wechsel) ist synchron (drei Läufe, 0.004s-
# 0.016s bis zum nächsten Lesezugriff), ein Retry fängt trotzdem einen
# seltenen langsamen Render ab, ohne den Normalfall zu verlangsamen.
TAB_VERIFY_ATTEMPTS = 5
TAB_VERIFY_INTERVAL = 0.1

# Feldauswahl. Keine
# Diagnosefelder: jede Angabe beschreibt den Alarm selbst, keine den
# Lesevorgang. Standard-Set: Kennung, Name, Symbol, Bedingung,
# Zustand -- die uebrigen neun (Aufloesung, Alarmart, Stop-Grund, Nachricht,
# Schwellenwert, vier Benachrichtigungsschalter) nur auf Anforderung.
ALERT_DEFINITIONS_FIELDS = FieldSpec(
    fields=(
        Field("alert_id", standard=True, in_list="alerts"),
        Field("symbol", standard=True, in_list="alerts"),
        Field("resolution", in_list="alerts"),
        Field("alert_type", in_list="alerts"),
        Field("active", standard=True, in_list="alerts"),
        Field("stop_reason", in_list="alerts"),
        Field("name", standard=True, in_list="alerts"),
        Field("message", in_list="alerts"),
        Field("condition", standard=True, in_list="alerts"),
        Field("threshold", in_list="alerts"),
        Field("notify_email", in_list="alerts"),
        Field("notify_mobile_push", in_list="alerts"),
        Field("notify_popup", in_list="alerts"),
        Field("notify_webhook", in_list="alerts"),
        Field("count", standard=True),
    ),
)


async def switch_alert_tab(client, tab_id: str, *, sleep: _Sleep = None) -> dict:
    """Stellt sicher, dass der Reiter `tab_id` des Alarm-Panels aktiv ist.

    Liefert bei Erfolg `{"ok": True, "previous_tab_id": <id oder None>}` --
    der Aufrufer kann damit den Ausgangszustand wiederherstellen. Eine
    fehlende Reiterleiste (`tabs_not_found`/`tabs_empty`) ist ein sauberer,
    benannter Fehlschlag, kein stiller Erfolg."""
    sleeper = sleep or asyncio.sleep
    expression = render_js(
        "alert_switch_tab",
        TAB_ID=safe_string(tab_id),
        FALLBACK_INDEX=str(_TAB_FALLBACK_INDEX.get(tab_id, 0)),
    )
    previous: Optional[str] = None
    for attempt in range(TAB_VERIFY_ATTEMPTS):
        result = await client.evaluate(expression)
        if not result.get("ok"):
            return result
        # Der Ausgangsreiter ist nur im ERSTEN Durchlauf der echte -- ab dem
        # zweiten hat der eigene Klick ihn schon verschoben.
        if attempt == 0:
            previous = result.get("previous_tab_id")
        if result.get("now_active"):
            return {"ok": True, "previous_tab_id": previous}
        if attempt + 1 < TAB_VERIFY_ATTEMPTS:
            await sleeper(TAB_VERIFY_INTERVAL)
    return {"ok": False, "reason": "tab_switch_failed", "previous_tab_id": previous}


async def _ensure_alerts_tab_active(client, *, sleep: _Sleep = None) -> dict:
    """Stellt den Reiter "Alarme" her, nicht "Protokoll" -- s. Moduldocstring."""
    return await switch_alert_tab(client, ALERTS_TAB_ID, sleep=sleep)


async def _ensure_panel_open(
    client, *, tab_id: str = ALERTS_TAB_ID, sleep: _Sleep = None
) -> dict:
    """Öffnet das Alarm-Panel (rechte Widgetbar-Leiste), falls noch zu, UND
    stellt den gewünschten Reiter her -- wiederverwendet
    `tools/ui_panel.py`s Baustein direkt statt das registrierte
    `tv_ui_open_panel` erneut aufzurufen (kein zweiter
    `resolve_chart_client()`, s. Moduldocstring). Vorgabe ist "Alarme"; der
    Protokoll-Leseweg reicht `LOG_TAB_ID` durch und bekommt im Erfolgsfall
    `previous_tab_id` zurück, um den Ausgangszustand wiederherzustellen."""
    result = await _toggle_widgetbar_panel(client, "alerts", "open")
    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason", "panel_open_failed"),
            data={"detail": "Alarm-Panel ließ sich nicht öffnen"},
        )
    tab = await switch_alert_tab(client, tab_id, sleep=sleep)
    if not tab.get("ok"):
        return build_result(
            False,
            tab.get("reason", "tab_switch_failed"),
            data={"detail": f"Reiter '{tab_id}' ließ sich nicht herstellen"},
        )
    return {"ok": True, "previous_tab_id": tab.get("previous_tab_id")}


async def _read_alerts_collection(client) -> Optional[list]:
    """Liest die vollständige Alarmliste über die React-Fiber-Collection
    (`cdp/js/alert_read_collection.js`). Liefert die rohen Einträge, `[]`
    bei einem Konto ohne Alarme, `None` bei einem echten Lesefehlschlag."""
    result = await client.evaluate(ALERT_COLLECTION_EXPRESSION)
    if result.get("ok"):
        return list(result.get("alerts", []))
    return None


def _to_public_alert(raw: dict) -> dict:
    """Übersetzt einen rohen Collection-Eintrag in die öffentliche Form
    dieses Tools -- englische Feldnamen, ungekürzt aus dem Rohmodell."""
    return {
        "alert_id": raw.get("alertId"),
        "symbol": raw.get("symbol"),
        "resolution": raw.get("resolution"),
        "alert_type": raw.get("type"),
        "active": bool(raw.get("active")),
        "stop_reason": raw.get("lastStopReason"),
        "name": raw.get("name"),
        "message": raw.get("message"),
        "condition": raw.get("conditionType"),
        "threshold": raw.get("threshold"),
        "notify_email": bool(raw.get("email")),
        "notify_mobile_push": bool(raw.get("mobilePush")),
        "notify_popup": bool(raw.get("popup")),
        "notify_webhook": bool(raw.get("webhook")),
    }


@tool(
    name="tv_alert_list_definitions",
    description=(
        "Liest alle Alarme des Kontos über die React-Fiber-Collection des "
        "Alarm-Panels, nicht über den gerenderten DOM -- vollständig, "
        "unabhängig von einer Virtualisierung der Panel-Liste. Je Alarm "
        "verfügbar: Kennung, voll qualifiziertes Symbol, Auflösung, Alarmart, "
        "Zustand, Stop-Grund, Name, Nachricht, Bedingungsart und "
        "Schwellenwert (echter Float, kein lokalisierter Anzeigestring), "
        "sowie die Benachrichtigungsschalter einzeln. Ein Konto ohne Alarme "
        "ist ok:true mit leerer Liste. Liefert ohne weitere Angabe je Alarm "
        "Kennung, Symbol, Zustand, Name und Bedingungsart, dazu count; "
        "Auflösung, Alarmart, Stop-Grund, Nachricht, Schwellenwert und die "
        "vier Benachrichtigungsschalter kommen nur auf Anforderung (fields, "
        "z. B. ['+threshold'])."
    ),
    side_effects="öffnet bei Bedarf das Alarm-Panel -- kein Chart-Zustand betroffen",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt alerts (Liste), count. Standard-Set je "
        "Alarm: alert_id, symbol, active, name, condition, dazu count. Nur "
        "auf Anforderung je Alarm: resolution, alert_type, stop_reason, "
        "message, threshold, notify_email, notify_mobile_push, notify_popup, "
        "notify_webhook. Diagnosefelder hat dieses Tool keine"
    ),
    params=_BROWSER_PARAMS,
    fields=ALERT_DEFINITIONS_FIELDS,
)
async def alert_list_definitions(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    panel = await _ensure_panel_open(client)
    if not panel.get("ok"):
        return panel

    raw_alerts = await _read_alerts_collection(client)
    if raw_alerts is None:
        return build_result(False, "alerts_unavailable", data={"detail": "Alarmliste nicht lesbar"})

    alerts = [_to_public_alert(raw) for raw in raw_alerts]
    return build_result(True, "ok", data={"alerts": alerts, "count": len(alerts)})
