# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Low-Level-Dialogmechanik für `tv_alert_create_price_alert` (`tools/alert_write.py`)
-- ausgelagert aus reiner Zeilengrenze (350-Zeilen-Regel), keine fachliche
Trennung (Vorbild `draw_write.py`/`draw_remove.py`, `watchlist_manage.py`/
`watchlist_delete.py`): der generische Klick-Baustein (`_click_selector`)
und die Bedingungsart-Auswahl (`_set_condition`) sind hier, weil Letztere
mit Abstand der längste Einzelbaustein des Werkzeugs ist.

**"Kreuzend" ist KEINE zuverlässige Dialog-Vorgabe.** Gemessen 28.07.2026:
das Operator-Dropdown (`[data-qa-id="operator-dropdown"]`) merkt sich die
zuletzt gewählte Bedingungsart geräteweit über Dialog-Sitzungen hinweg --
auch nach einem abgebrochenen Dialog OHNE Speichern. Eine frühere Fassung
dieses Werkzeugs übersprang die Interaktion für `condition="crossing"`
ungeprüft (Annahme: das ist ohnehin die Vorgabe) -- das legte real einen
Alarm mit der zuvor (in einer ganz anderen, längst abgebrochenen
Dialog-Sitzung) probierten Bedingung `greater_than` an. Der Alarm löste
sofort aus, weil der Schwellenwert für `crossing` gewählt war, nicht für
`greater_than` (keine externe Benachrichtigung, da Mail/App-Push ohnehin
immer aus sind, aber ein echter, falsch konditionierter Alarm im Konto).
`_set_condition()` liest deshalb den IST-Zustand IMMER zuerst
(`alert_dialog_operator_state.js`) und klickt nur bei Abweichung -- nie
blind angenommen.

**Der Klick auf "Mehr anzeigen" kann wirkungslos bleiben, ohne das zu
melden.** `greater_than`/`less_than` liegen erst nach diesem Klick unter den
`secondary-operator-dropdown-item`-Einträgen; gemessen 28.07.2026: der
Klick meldet `ok:true` (Element gefunden, angeklickt), aber die Sekundär-
Einträge bleiben manchmal unmontiert -- ein "Klick ohne Wirkung" wie an
anderen Stellen der Suite (`watchlist_state_guard._restore_active_list`).
Ein Retry auf den KLICK allein hätte das nicht abgefangen (er meldet ja
`ok:true`); `_set_condition()` wiederholt deshalb Klick UND
Auswahlversuch GEMEINSAM je Runde -- ein wiederholter Klick auf einen
bereits aufgeklappten Bereich blieb in allen Messläufen folgenlos (kein
Zuklappen beobachtet).

Es gibt keinen lokalisierungsunabhängigen Marker je Bedingungsart (gemessene
Grenze) -- der deutsche Anzeigetext (`_CONDITION_LABELS`) ist der einzige Weg,
`crossing`/`greater_than`/`less_than` im Dropdown zu treffen.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

_Sleep = Optional[Callable[[float], Awaitable[None]]]

CONDITIONS = ("crossing", "greater_than", "less_than")
_CONDITION_LABELS = {"crossing": "Kreuzend", "greater_than": "Größer als", "less_than": "Kleiner als"}

OPERATOR_STATE_EXPRESSION = load_js("alert_dialog_operator_state")

# Bounded Retry fürs Operator-Dropdown -- React-State-Montage, analog
# `watchlist_read.MENU_CLICK_RETRY_ATTEMPTS`. Gemessen 28.07.2026: ein
# einzelner Klick auf "Mehr anzeigen" blieb wiederholt ohne Wirkung, kein
# exaktes Timing ermittelt -- derselbe Sicherheitsabstand wie an
# vergleichbaren Stellen im Projekt.
DROPDOWN_RETRY_ATTEMPTS = 5
DROPDOWN_RETRY_INTERVAL = 0.2


async def _click_selector(client, selector: str) -> dict:
    """Klickt ein Element per CSS-Selektor -- synthetisches `.click()` genügt
    für alle Klicks innerhalb des Alarm-Dialogs bzw. seiner Unterdialoge
    (gemessen 28.07.2026). NUR der initiale Öffnen-Klick auf
    `[data-name="set-alert-button"]` und die Lösch-Bestätigung brauchen
    einen echten CDP-Mausklick (s. `tools/alert_write.py`/`alert_delete.py`)."""
    return await client.evaluate(render_js("alert_dialog_click_selector", SELECTOR=safe_string(selector)))


async def _set_condition(client, condition: str, *, sleep: _Sleep = None) -> dict:
    """Wählt die Bedingungsart -- IMMER aktiv geprüft und bei Bedarf
    gesetzt, NIE als "Vorgabe passt schon" angenommen (s. Moduldocstring)."""
    sleeper = sleep or asyncio.sleep
    label = _CONDITION_LABELS[condition]

    current = await client.evaluate(OPERATOR_STATE_EXPRESSION)
    if current.get("ok") and current.get("text") == label and not current.get("expanded"):
        return {"ok": True}

    opened = await _click_selector(
        client, '[data-qa-id="alerts-create-edit-dialog"] [data-qa-id="operator-dropdown"]'
    )
    if not opened.get("ok"):
        return {"ok": False, "reason": opened.get("reason", "operator_dropdown_not_found")}

    select_result: dict = {"ok": False}
    if condition == "crossing":
        # "Kreuzend" ist ein primary-Eintrag, ohne "Mehr anzeigen" direkt wählbar.
        for attempt in range(DROPDOWN_RETRY_ATTEMPTS):
            select_result = await client.evaluate(render_js("alert_dialog_operator_select", LABEL=safe_string(label)))
            if select_result.get("ok"):
                break
            if attempt + 1 < DROPDOWN_RETRY_ATTEMPTS:
                await sleeper(DROPDOWN_RETRY_INTERVAL)
    else:
        # Klick + Auswahl gemeinsam je Runde -- s. Moduldocstring ("Klick
        # ohne Wirkung").
        for attempt in range(DROPDOWN_RETRY_ATTEMPTS):
            more_result = await _click_selector(client, '[data-qa-id="ui-lib-title-list-item"]')
            if more_result.get("ok"):
                select_result = await client.evaluate(
                    render_js("alert_dialog_operator_select", LABEL=safe_string(label))
                )
                if select_result.get("ok"):
                    break
            if attempt + 1 < DROPDOWN_RETRY_ATTEMPTS:
                await sleeper(DROPDOWN_RETRY_INTERVAL)
    if not select_result.get("ok"):
        return {"ok": False, "reason": select_result.get("reason", "operator_option_not_found")}

    for attempt in range(DROPDOWN_RETRY_ATTEMPTS):
        state = await client.evaluate(OPERATOR_STATE_EXPRESSION)
        if state.get("ok") and state.get("text") == label and not state.get("expanded"):
            return {"ok": True}
        if attempt + 1 < DROPDOWN_RETRY_ATTEMPTS:
            await sleeper(DROPDOWN_RETRY_INTERVAL)
    return {"ok": False, "reason": "operator_not_confirmed"}
