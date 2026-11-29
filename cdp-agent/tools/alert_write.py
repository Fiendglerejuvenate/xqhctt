# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_create_price_alert` -- legt einen Preis-Alarm auf dem aktuell offenen
Chart-Symbol an. `window.TradingViewApi._alerts`/`._alertService` lösen
dauerhaft zu `null` auf -- kein Objektweg vorhanden, Anlegen läuft
ausschließlich über die Oberfläche.

**Mail und App-Push werden IMMER aktiv abgeschaltet, nicht als Option.**
`send-email` und `notify-on-app` sind im Alarm-Dialog von Haus aus
eingeschaltet -- ein Tool, das das nicht aktiv ausknipst, verschickt echte
Benachrichtigungen an den Kontoinhaber. Sichergestellt über
`_ensure_notifications_off()`: der Benachrichtigungs-Unterdialog wird IMMER
geöffnet, der IST-Zustand beider Schalter gelesen (`input.checked`), und nur
ein tatsächlich eingeschalteter Schalter wird per Klick auf sein `<label>`
umgelegt (gemessen 28.07.2026: in einer laufenden Sitzung waren beide schon
aus -- ein blinder Klick hätte sie fälschlich wieder eingeschaltet, s.
`cdp/js/alert_dialog_ensure_notifications_off.js`). `webhook` bleibt
unangetastet (von Haus aus aus).

**Die Schwellenwert-Kopplung an den Live-Kurs ist schärfer, als ein reines
DOM-Setzen vermuten ließe.** Ein nativer Value-Setter + `input`-Event wird
vom nächsten Kurs-Tick überschrieben. Zusätzlich, gemessen 28.07.2026:
selbst ein per `Input.insertText` echt eingetippter Wert, der im Feld optisch
stabil stehen bleibt, wird vom zugrundeliegenden Alarm-MODELL verworfen,
wenn der Dialog per synthetischem `.click()` auf den Erstellen-Knopf
abgeschickt wird -- der erzeugte Alarm trägt dann den zuletzt gezeigten
Live-Kurs statt des getippten Werts, OBWOHL das Feld weiter den getippten
Text anzeigt (ein rein optischer Stand ohne Wirkung, mehrfach reproduziert,
auch in völliger Isolation ohne Zwischenschritte). **Der einzige gemessene
Weg, der den Wert zuverlässig ins Modell übernimmt, ist ein echter
Enter-Tastendruck** (`cdp.keyboard.press_enter`) direkt nach dem Eintippen --
Enter committet den Wert UND schickt den Dialog gleich mit ab (das Formular
hat keinen sichtbaren zweiten Schritt danach). Deshalb wird der
Schwellenwert in diesem Werkzeug IMMER als LETZTER Schritt gesetzt, nach
Bedingungsart, Name/Nachricht und Benachrichtigungen -- Enter schließt den
Dialog. Format: Komma als Dezimaltrennzeichen (`1,5`, NICHT `1.5` -- ein
Punkt wurde gemessen als Trennzeichen ignoriert und der Rest als Ganzzahl
gelesen, `"1.5"` wurde so zu `15`).

**Bedingungsart:** die Auswahl im Operator-Dropdown ist ein eigener,
längerer Baustein mit eigener gemessener Falle (geräteweit gemerkter
Zustand, wirkungsloser "Mehr anzeigen"-Klick) -- ausgelagert nach
`tools/alert_write_dialog.py` (`_set_condition()`), reine Zeilengrenze.

**Symbol ist fest an das offene Chart-Symbol gebunden**, der Dialog hat
keine Freitextsuche (gemessen 28.07.2026). Ein abweichender
`symbol`-Parameter ist deshalb `ok:false` NOCH VOR dem Öffnen des
Alarm-Panels -- der Chart-Symbol-Lesezugriff selbst greift nicht auf
Alarmdaten zu.

**Panel- und Reiter-Vorbedingung** laufen über `alert_read._ensure_panel_
open()` (an dieser EINEN Stelle gebaut, s. dortiger Moduldocstring) --
dieses Modul baut sie nicht nach. Das Alarm-Panel hat zwei Reiter
("Alarme"/"Protokoll"); ohne den richtigen Reiter liefert weder das
Lesen der Collection noch das Öffnen des Erstellen-Dialogs etwas.

**Erfolg wird über `tv_alert_list_definitions` zurückgelesen**, nie über den
Rücklaufwert eines Klicks: neue Alarm-IDs = Menge nach dem Anlegen minus
Menge davor. Genau eine neue ID gilt als Erfolg; keine neue ID ist
`create_failed`; mehr als eine ist der unerwartete Fall `create_ambiguous`
(wird gemeldet, nicht geraten).

**Das Auftauchen des neuen Alarms in der Collection ist ein echter
Server-Roundtrip, kein rein lokaler DOM-Effekt -- deshalb wird darauf
gepollt, nicht einmalig fest gewartet.** Gemessen (29.07.2026, 30
Anlegevorgänge in frischer Sitzung, Poll alle 50ms): 28 von 30 Werten lagen
eng zwischen 0,290s und 0,304s (Median 0,296s), zwei Ausreißer bei 0,359s
und 0,679s -- Letzterer ÜBER der vormals festen Wartezeit von 0,6s und damit
die direkte Erklärung für den sporadischen Fehlschlag `create_failed`: wer
nur einmal nach 0,6s liest, verpasst einen Alarm, der erst danach ankommt.
`CREATE_VERIFY_ATTEMPTS x CREATE_VERIFY_INTERVAL` gibt dem gemessenen
Maximum gut das Vierfache Sicherheitsabstand (derselbe Sicherheitsfaktor wie
beim gemessenen Löschen, s. `alert_delete.ALERT_DELETE_VERIFY_ATTEMPTS`) und
kehrt im Erfolgsfall sofort zurück, statt die vollen 0,6s abzuwarten --
dadurch ist der Normalfall nach dieser Änderung schneller, nicht langsamer,
als zuvor.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp import keyboard
from cdp.js_loader import load_js, render_js
from cdp.sanitize import require_finite, safe_string

from . import alert_verify
from .alert_read import _ensure_panel_open, _read_alerts_collection
from .alert_write_dialog import CONDITIONS, _click_selector, _set_condition
from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool

_Sleep = Optional[Callable[[float], Awaitable[None]]]

SYMBOL_INFO_EXPRESSION = load_js("chart_symbol_info")
OPEN_BUTTON_RECT_EXPRESSION = load_js("alert_create_open_button_rect")
VALUE_FIELD_RECT_EXPRESSION = load_js("alert_dialog_value_field_rect")
ENSURE_NOTIFICATIONS_OFF_EXPRESSION = load_js("alert_dialog_ensure_notifications_off")

_MESSAGE_DIALOG = "alerts-message-edit-dialog"
_NOTIFICATIONS_DIALOG = "alerts-notifications-edit-dialog"

# Wartezeit nach einem Dialog-/Unterdialog-Öffnen-Klick, bevor der nächste
# Schritt folgt (React-Übergang, kein Polling gemessen -- gleiche
# Vorgehensweise wie `watchlist_delete.ACTIVATE_SETTLE_SECONDS`).
SETTLE_SECONDS = 0.3

# Rundenbasiertes Nachlesen der Alarm-Collection nach dem Absenden --
# gemessenes Maximum 0,679s (s. Moduldocstring), 30 x 0,1s = 3,0s Deckel,
# knapp das Vierfache. Kehrt sofort zurück, sobald der neue Alarm auftaucht.
CREATE_VERIFY_ATTEMPTS = 30
CREATE_VERIFY_INTERVAL = 0.1


def _format_threshold(value: float) -> str:
    """Formatiert einen Schwellenwert für das Tastatur-Eintippen -- Komma
    als Dezimaltrennzeichen (gemessen: ein Punkt wird ignoriert und der Rest
    als Ganzzahl gelesen, s. Moduldocstring). Ganzzahlige Werte werden ohne
    Nachkommastellen getippt (kein `"999999,0"`, entspricht dem gemessenen
    `"999999"`)."""
    if float(value).is_integer():
        return str(int(value))
    text = f"{value:.10f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


async def _open_create_dialog(client) -> dict:
    """Öffnet den "Alarm erstellen"-Dialog -- NUR echter CDP-Mausklick
    wirkt (`[data-name="set-alert-button"]`, ein synthetisches `.click()`
    blieb gemessen wirkungslos)."""
    rect_result = await client.evaluate(OPEN_BUTTON_RECT_EXPRESSION)
    if not rect_result.get("ok"):
        return rect_result
    rect = rect_result["rect"]
    await keyboard.click_at(client, rect["left"] + rect["width"] / 2, rect["top"] + rect["height"] / 2)
    return {"ok": True}


async def _check_symbol(client, wanted_symbol: Optional[str]) -> dict:
    """Liest das aktuelle Chart-Symbol (kein Alarm-Zugriff) und vergleicht es
    gegen einen gewünschten Symbol-Parameter -- VOR jedem Zugriff aufs
    Alarm-Panel, s. Moduldocstring."""
    info = await client.evaluate(SYMBOL_INFO_EXPRESSION)
    if not info.get("ok"):
        return {"ok": False, "reason": info.get("reason", "symbol_not_resolved")}
    chart_symbol = info.get("full_name")
    if wanted_symbol is not None and (chart_symbol or "").strip().upper() != wanted_symbol.strip().upper():
        return {
            "ok": False,
            "reason": "symbol_mismatch",
            "detail": {"chart_symbol": chart_symbol, "wanted_symbol": wanted_symbol},
        }
    return {"ok": True, "chart_symbol": chart_symbol}


async def _set_name_and_message(client, name: str, message: Optional[str], *, sleep: _Sleep = None) -> dict:
    """Setzt Name (Pflicht) und optional Nachricht über den eigenen
    Unterdialog (`alert-message-button`) -- native Setter, kein Live-Feed-
    Problem wie beim Schwellenwert (gemessen)."""
    sleeper = sleep or asyncio.sleep
    opened = await _click_selector(
        client, '[data-qa-id="alerts-create-edit-dialog"] [data-qa-id="alert-message-button"]'
    )
    if not opened.get("ok"):
        return {"ok": False, "reason": opened.get("reason", "message_button_not_found")}
    await sleeper(SETTLE_SECONDS)

    name_result = await client.evaluate(render_js("alert_dialog_set_name_field", NAME=safe_string(name)))
    if not name_result.get("ok"):
        return name_result
    if message:
        message_result = await client.evaluate(
            render_js("alert_dialog_set_message_field", MESSAGE=safe_string(message))
        )
        if not message_result.get("ok"):
            return message_result

    submit_result = await client.evaluate(
        render_js("alert_dialog_subdialog_submit", CONTAINER=safe_string(_MESSAGE_DIALOG))
    )
    if not submit_result.get("ok"):
        return {"ok": False, "reason": submit_result.get("reason", "message_submit_failed")}
    return {"ok": True}


async def _ensure_notifications_off(client, *, sleep: _Sleep = None) -> dict:
    """Öffnet den Benachrichtigungs-Unterdialog und schaltet Mail/App-Push
    aktiv aus, sofern gerade an -- s. Moduldocstring."""
    sleeper = sleep or asyncio.sleep
    opened = await _click_selector(
        client, '[data-qa-id="alerts-create-edit-dialog"] [data-qa-id="alert-notifications-button"]'
    )
    if not opened.get("ok"):
        return {"ok": False, "reason": opened.get("reason", "notifications_button_not_found")}
    await sleeper(SETTLE_SECONDS)

    ensured = await client.evaluate(ENSURE_NOTIFICATIONS_OFF_EXPRESSION)
    if not ensured.get("ok"):
        return ensured

    submit_result = await client.evaluate(
        render_js("alert_dialog_subdialog_submit", CONTAINER=safe_string(_NOTIFICATIONS_DIALOG))
    )
    if not submit_result.get("ok"):
        return {"ok": False, "reason": submit_result.get("reason", "notifications_submit_failed")}
    return {"ok": True, "before": ensured.get("before"), "flipped": ensured.get("flipped")}


async def _set_threshold_and_submit(client, threshold: float) -> dict:
    """Setzt den Schwellenwert per echter Tastatureingabe und schickt den
    Dialog per Enter ab -- IMMER letzter Schritt, s. Moduldocstring."""
    rect_result = await client.evaluate(VALUE_FIELD_RECT_EXPRESSION)
    if not rect_result.get("ok"):
        return {"ok": False, "reason": rect_result.get("reason", "value_field_not_found")}
    rect = rect_result["rect"]
    x = rect["left"] + rect["width"] / 2
    y = rect["top"] + rect["height"] / 2
    await keyboard.click_at(client, x, y)
    await keyboard.select_focused_field(client)  # GEÄNDERT: statt Ctrl+A, macOS-tauglich
    await keyboard.insert_text(client, _format_threshold(threshold))
    await keyboard.press_enter(client)
    return {"ok": True}


async def _abort_dialog(client) -> None:
    """Best-effort-Abbruch über Escape, wenn der Dialog mittendrin
    fehlschlägt -- vor dem finalen Enter ist nichts gespeichert, ein
    offen bleibender Dialog ist nur ein transienter UI-Zustand, kein
    Datenrisiko (Vorbild `watchlist_read._close_lists_dialog`)."""
    try:
        await keyboard.press_escape(client)
    except Exception:  # noqa: BLE001 -- best-effort, s. Docstring
        pass


@tool(
    name="tv_alert_create_price_alert",
    description=(
        "Legt einen Preis-Alarm auf dem aktuell offenen Chart-Symbol an "
        "('crossing', 'greater_than', 'less_than'). Mail- und App-Push-"
        "Benachrichtigung werden IMMER aktiv abgeschaltet, unabhängig von "
        "Parametern -- keine externe Benachrichtigung geht nach außen. "
        "Ein abweichender symbol-Parameter ist ok:false NOCH VOR dem "
        "Alarm-Zugriff (der Dialog hat keine Symbolsuche, er ist an das "
        "Chart-Symbol gebunden). Erfolg wird an der Alarmliste des SERVERS "
        "zurückgelesen, nie über den Klick-Rücklaufwert; das Panel zählt nur, "
        "wenn die Serverliste nicht lesbar ist (dann mit Warnung). Veraltet "
        "das Panel, kann TradingView selbst das Anlegen am Alarm-Limit "
        "ablehnen, obwohl der Server Platz hätte -- ein Neuladen der Seite "
        "gleicht das an."
    ),
    side_effects="legt einen Preis-Alarm im Konto an -- Mail/App-Push immer abgeschaltet",
    smoke=SmokeCall(params={"condition": "unbekannte_bedingung", "threshold": 1.0, "name": "zz_smoke"}),
    returns="Kontrakt-Ergebnis; data trägt alert_id, condition, threshold, symbol, name",
    params=(
        Param("condition", str, required=True, description=f"einer von {', '.join(CONDITIONS)}"),
        Param("threshold", float, required=True, description="Schwellenwert (echte Zahl)"),
        Param("name", str, required=True, description="Alarmname (nicht-leer)"),
        Param("message", str, description="Alarmnachricht (optional, sonst automatischer Text)"),
        Param("symbol", str, description="voll qualifiziertes Wunschsymbol -- muss dem Chart-Symbol entsprechen"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def alert_create_price_alert(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    sleeper = sleep or asyncio.sleep

    condition = overrides.get("condition")
    if condition not in CONDITIONS:
        return build_result(
            False, "invalid_parameter", data={"detail": f"condition muss einer von {CONDITIONS} sein"}
        )
    raw_threshold = overrides.get("threshold")
    try:
        threshold = require_finite(raw_threshold)
    except (TypeError, ValueError) as exc:
        return build_result(False, "invalid_parameter", data={"detail": str(exc)})
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()
    message = overrides.get("message")
    if message is not None and not isinstance(message, str):
        return build_result(False, "invalid_parameter", data={"detail": "message muss ein str sein"})
    wanted_symbol = overrides.get("symbol")

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    symbol_check = await _check_symbol(client, wanted_symbol)
    if not symbol_check.get("ok"):
        return build_result(False, symbol_check.get("reason", "symbol_not_resolved"), data=symbol_check.get("detail", {}))
    chart_symbol = symbol_check["chart_symbol"]

    panel = await _ensure_panel_open(client, sleep=sleep)
    if not panel.get("ok"):
        return panel

    before = await _read_alerts_collection(client)
    if before is None:
        return build_result(False, "alerts_unavailable", data={"detail": "Alarmliste vor dem Anlegen nicht lesbar"})
    before_ids = {a.get("alertId") for a in before}
    server_before = await alert_verify.read_server_alert_ids(client)  # GEÄNDERT: Server ist maßgeblich

    opened = await _open_create_dialog(client)
    if not opened.get("ok"):
        return build_result(False, opened.get("reason", "dialog_open_failed"), data={})
    await sleeper(SETTLE_SECONDS * 2)

    condition_result = await _set_condition(client, condition, sleep=sleep)
    if not condition_result.get("ok"):
        await _abort_dialog(client)
        return build_result(False, condition_result.get("reason", "condition_failed"), data={})

    name_result = await _set_name_and_message(client, name, message, sleep=sleep)
    if not name_result.get("ok"):
        await _abort_dialog(client)
        return build_result(False, name_result.get("reason", "name_failed"), data={})

    notifications_result = await _ensure_notifications_off(client, sleep=sleep)
    if not notifications_result.get("ok"):
        await _abort_dialog(client)
        return build_result(False, notifications_result.get("reason", "notifications_failed"), data={})

    submit_result = await _set_threshold_and_submit(client, threshold)
    if not submit_result.get("ok"):
        await _abort_dialog(client)
        return build_result(False, submit_result.get("reason", "threshold_failed"), data={})

    # GEÄNDERT: neuer Alarm am Server geprüft, das Panel nur als Rückfall.
    verdict = await alert_verify.poll_created(
        client,
        before_ids,
        server_before,
        attempts=CREATE_VERIFY_ATTEMPTS,
        interval=CREATE_VERIFY_INTERVAL,
        sleeper=sleeper,
    )
    if not verdict["readable"]:
        return build_result(False, "alerts_unavailable", data={"detail": "Alarmliste nach dem Anlegen nicht lesbar"})
    new_ids = verdict["new_ids"]

    if len(new_ids) == 0:
        return build_result(False, "create_failed", data={"detail": "kein neuer Alarm in der Liste"})
    if len(new_ids) > 1:
        return build_result(False, "create_ambiguous", data={"new_alert_ids": sorted(new_ids)})

    new_id = next(iter(new_ids))
    return build_result(
        True,
        "ok",
        data={
            "alert_id": new_id,
            "symbol": chart_symbol,
            "condition": condition,
            "threshold": threshold,
            "name": name,
            "notifications_before": notifications_result.get("before"),
            "notifications_flipped": notifications_result.get("flipped"),
        },
        warnings=verdict["warnings"],
        side_effects=["alarm_angelegt"],
    )
