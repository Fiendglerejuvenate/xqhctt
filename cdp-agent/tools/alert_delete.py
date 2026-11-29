# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_delete_one_by_id` -- löscht einen benannten Alarm über seine `alert_id`.

**Zeilen tragen keine `alertId` als DOM-Attribut, aber als React-Fiber-Prop.**
Der Zeilen-Wrapper führt in seiner `.return`-Kette zu einem Vorfahren-Knoten
mit `memoizedProps.state.id` -- demselben Rohmodell-Feld, das auch die
Fiber-Collection liefert (`tools/alert_read._read_alerts_collection`,
gleiche Familie wie der Fiber-Zugriff in `tools/watchlist_remove.py`). Der
Zeilen-Klick (`cdp/js/alert_delete_row_click.js`) läuft die Kette deshalb
Knoten für Knoten hoch und nimmt den ERSTEN Treffer, statt auf eine feste
Tiefe zu springen -- die Tiefe hängt am internen Aufbau der Zeilenkomponente
und würde bei jedem Umbau verrutschen. Damit trägt die Zuordnung über die
`alertId` selbst, nicht mehr über den angezeigten Text: zwei Alarme mit
identischem Anzeigetext (gleiches Symbol, gleiche Bedingungsart, gleiche
Schwelle, unterschiedlicher Name) sind jetzt einzeln adressierbar. Bei mehr
oder weniger als genau einer Treffer-Zeile wird NICHTS angeklickt (kein
Raten bei Mehrdeutigkeit, s. `cdp/js/alert_delete_row_click.js`) -- 0
Treffer heißt: der Alarm existiert laut Collection, aber keine aktuell
gerenderte Zeile trägt seine `id` (`row_not_in_dom`); >1 Treffer wäre eine
doppelte DOM-Zeile mit identischer `id`, ein struktureller Rendering-Defekt
(`row_ambiguous`) -- beide Fälle sind jetzt anders begründet als früher, wo
`row_ambiguous` auch bei bloß identischem Anzeigetext auftrat.

**Der Bestätigungsdialog ("Diesen Alarm löschen?") braucht einen echten
CDP-Mausklick** -- ein synthetisches `.click()` blieb hier gemessen
wirkungslos. Er teilt sich Struktur und
Button-Kennung mit dem gleichnamigen Dialog der Beobachtungsliste
(`[data-name="confirm-dialog"]`, `data-qa-id="yes-btn"`/`"no-btn"`), bekommt
aber bewusst einen EIGENEN Baustein (`cdp/js/alert_confirm_dialog_button_
rect.js`) statt `tools/watchlist_read._click_confirm_dialog` blind
wiederzuverwenden -- eine Tool-Gruppe soll nicht an der Selektor-Wahl einer
anderen hängen.

**Löschen wirkt asynchron**, anders als Anlegen. Gemessen (28.07.2026, drei
unabhängige Läufe, jeweils per Alarm-Collection gepollt): 0.59s noch da /
1.44s weg (Auflösung 0.3s), 1.36s weg, 1.35s weg (Auflösung 0.2s) -- die
Werte liegen konsistent zwischen rund 0.9s und 1.5s. `ALERT_DELETE_VERIFY_
ATTEMPTS`/`_INTERVAL` unten geben dem gemessenen Maximum (1.44s) mit
20 x 0.3s = 6s einen gut vierfachen Sicherheitsabstand.

**Dieses Werkzeug löscht GENAU EINEN Alarm über seine `alert_id` -- einen
Sammel-Löschweg ("alle löschen") gibt es bewusst nicht, auch
nicht mehr als toten Parameter im Schema.** Der einzige im Konto verfügbare
Sammelweg ist der Menüpunkt "Alle Inaktiven löschen" (`[data-name="alerts-
settings-button"]`-Menü) -- er trifft ALLE inaktiven Alarme auf einen Schlag,
ohne Auswahl, und ist unwiderruflich (kein Papierkorb bekannt). Dieser
Menüpunkt wurde bewusst NIE angeklickt, auch nicht zum Messen -- ob
TradingView dabei überhaupt rückfragt, ist deshalb ausdrücklich ungemessen.
Ein Klickpfad dorthin wäre damit spekulativer Code auf einer irreversiblen
Aktion, kein gemessener Weg. Die Begründung steht seither allein in der
Tool-`description` (Registry) -- vormals gab es dafür einen eigenen
Verweigerungszweig (`all=True` ohne `confirm=True` -> `confirm_required`,
mit `confirm=True` -> `bulk_delete_not_built`), der in keinem Fall eine
Löschung ausführte und samt seiner zwei Parameter entfernt
wurde.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import render_js
from cdp.sanitize import require_finite, safe_string

from . import alert_verify
from .alert_read import _ensure_panel_open, _read_alerts_collection
from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool

_Sleep = Optional[Callable[[float], Awaitable[None]]]

# Gemessen 28.07.2026 (drei unabhängige Läufe): 0.59s noch da / 1.44s weg,
# 1.36s weg, 1.35s weg -- s. Moduldocstring. 20 x 0.3s = 6s Deckel, gut das
# Vierfache des beobachteten Maximums.
ALERT_DELETE_VERIFY_ATTEMPTS = 20
ALERT_DELETE_VERIFY_INTERVAL = 0.3


async def _click_confirm_dialog(client, *, confirm: bool) -> dict:
    """Bestätigt/verneint den offenen Alarm-Lösch-Bestätigungsdialog per
    echtem CDP-Mausklick -- s. Moduldocstring."""
    button = "yes-btn" if confirm else "no-btn"
    rect_result = await client.evaluate(render_js("alert_confirm_dialog_button_rect", BUTTON=safe_string(button)))
    if not rect_result.get("ok"):
        return rect_result
    rect = rect_result["rect"]
    x = rect["left"] + rect["width"] / 2
    y = rect["top"] + rect["height"] / 2
    await keyboard.click_at(client, x, y)
    return {"ok": True}


async def _delete_single_alert(client, alert_id: int, *, sleep: _Sleep = None) -> dict:
    sleeper = sleep or asyncio.sleep

    before = await _read_alerts_collection(client)
    if before is None:
        return build_result(False, "alerts_unavailable", data={"detail": "Alarmliste nicht lesbar"})
    target = next((a for a in before if a.get("alertId") == alert_id), None)
    if target is None:
        return build_result(False, "alert_not_found", data={"alert_id": alert_id})
    # GEÄNDERT: das Panel kann veralten -- führt der Server den Alarm nicht
    # (mehr), wird nichts angeklickt (s. `tools/alert_verify.py`).
    server_before = await alert_verify.read_server_alert_ids(client)
    if server_before is not None and alert_id not in server_before:
        return build_result(
            False,
            "alert_not_on_server",
            data={
                "alert_id": alert_id,
                "detail": "Panel zeigt den Alarm, der Server führt ihn nicht -- Panel veraltet, Seite neu laden",
            },
        )
    before_count = len(server_before) if server_before is not None else len(before)

    click_result = await client.evaluate(
        render_js("alert_delete_row_click", ALERT_ID=str(int(require_finite(alert_id))))
    )
    if not click_result.get("ok"):
        reason = click_result.get("reason", "delete_click_failed")
        if reason == "row_not_unique":
            match_count = click_result.get("match_count", 0)
            mapped = "row_ambiguous" if match_count > 1 else "row_not_in_dom"
            return build_result(False, mapped, data={"alert_id": alert_id, "match_count": match_count})
        return build_result(False, reason, data={"alert_id": alert_id})

    await sleeper(0.3)
    confirmed = await _click_confirm_dialog(client, confirm=True)
    if not confirmed.get("ok"):
        return build_result(False, confirmed.get("reason", "confirm_dialog_not_found"), data={"alert_id": alert_id})

    # GEÄNDERT: Erfolg am Server geprüft, das Panel nur als Rückfall.
    verdict = await alert_verify.poll_deleted(
        client,
        alert_id,
        attempts=ALERT_DELETE_VERIFY_ATTEMPTS,
        interval=ALERT_DELETE_VERIFY_INTERVAL,
        sleeper=sleeper,
    )
    if not verdict["readable"]:
        return build_result(
            False, "alerts_unavailable", data={"alert_id": alert_id, "detail": "Alarmliste nach dem Löschen nicht lesbar"}
        )
    if not verdict["gone"]:
        return build_result(False, "delete_failed", data={"alert_id": alert_id, "detail": "Alarm nach Bestätigung noch vorhanden"})

    return build_result(
        True,
        "ok",
        data={"alert_id": alert_id, "before_count": before_count, "after_count": verdict["after_count"]},
        warnings=verdict["warnings"],
        side_effects=["alarm_gelöscht"],
    )


@tool(
    name="tv_alert_delete_one_by_id",
    description=(
        "Löscht GENAU EINEN Alarm über seine alert_id (`tv_alert_list_definitions`) "
        "-- eine Kennung, die es nicht gibt, ist ok:false mit Grund. Der "
        "Erfolg wird an der Alarmliste des SERVERS geprüft, nicht am Panel: "
        "das Panel kann veralten und Alarme zeigen, die der Server nicht mehr "
        "führt. Führt der Server den Alarm schon vorher nicht, wird nichts "
        "angeklickt (status alert_not_on_server; ein Neuladen der Seite "
        "gleicht das Panel an). Ist die Serverliste nicht lesbar, urteilt das "
        "Panel, mit Warnung. Löschen wirkt asynchron, wird "
        "deshalb in Runden abgewartet. Es gibt KEINEN Sammel-Löschweg ('alle "
        "löschen') -- weder als Parameter noch sonst: der einzige im Konto "
        "verfügbare Sammelweg (Menüpunkt 'Alle Inaktiven löschen') ist "
        "unwiderruflich und wurde bewusst nie angeklickt, auch nicht zum "
        "Messen. Ein Klickpfad dorthin wäre spekulativer Code auf einer "
        "irreversiblen Aktion -- das Fehlen des Sammelwegs ist deshalb "
        "Absicht, kein Lückenfall."
    ),
    side_effects="löscht EINEN Alarm im Konto unwiderruflich (kein Papierkorb bekannt); kein Sammel-Löschen",
    smoke=SmokeCall(params={"alert_id": -1}),
    returns="Kontrakt-Ergebnis; data trägt alert_id, before_count, after_count",
    params=(
        Param("alert_id", int, required=True, description="Kennung des zu löschenden Alarms (aus tv_alert_list_definitions)"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def alert_delete_one_by_id(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    alert_id = overrides.get("alert_id")

    if alert_id is None:
        return build_result(False, "invalid_parameter", data={"detail": "alert_id ist Pflicht"})
    if not isinstance(alert_id, int) or isinstance(alert_id, bool):
        return build_result(False, "invalid_parameter", data={"detail": "alert_id muss ein int sein"})

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    panel = await _ensure_panel_open(client, sleep=sleep)
    if not panel.get("ok"):
        return panel

    return await _delete_single_alert(client, alert_id, sleep=sleep)
