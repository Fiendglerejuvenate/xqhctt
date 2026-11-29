# free signals: https://194-242-56-10.sslip.io/m/gh
"""`tv_alert_list_triggered_events` -- liest das Alarmprotokoll: die tatsächlich ausgelösten
Alarme mit Zeitpunkt.

**Abgrenzung zu `tv_alert_list_definitions`.** Das Alarm-Panel hat zwei Reiter.
"Alarme" trägt die **Definitionen** (was überwacht wird) -- die liest
`tv_alert_list_definitions`. "Protokoll" trägt die **Auslösungen** (was passiert ist) --
die liest dieses Modul. Die beiden Listen haben keine gemeinsame Kennung:
`event_id` ist die Kennung des Auslöse-Ereignisses und eine andere Zahl als
die `alert_id` desselben Alarms (gemessen 30.07.2026: Alarm 5257918202 löste
Ereignis 11111111111 aus). Eine Zuordnung Ereignis zu Alarm wird deshalb
nicht behauptet; wer sie braucht, geht über `name`/`message`/`symbol`.

**Derselbe Leseweg wie die Alarmliste, anderer Anker.** Auch das Protokoll
liegt hinter `memoizedProps.value.viewModel` am React-Fiber eines
Kopfleisten-Knopfes -- dort als `log.state.events`, ein echtes Array
(s. `cdp/js/alert_log_read.js`). Der Anker ist ein anderer, weil
`clear-log-button` nur auf dem Protokoll-Reiter existiert und die Anker der
Alarmliste dort fehlen. Kein DOM-Scraping: die Roh-Einträge sind locale-frei
und unabhängig davon, wie viele Zeilen gerade gerendert sind.

**Zeitpunkt locale-frei.** `entry.date` ist eine echte `Date`-Instanz, kein
Anzeigestring -- daraus kommt `fired_at` als Unix-Sekunden und `fired_at_iso`
als UTC-Zeichenkette. Der gerenderte Anzeigestring des Panels wandert
unverändert als `fire_time_display` mit; **nichts wird aus ihm
zurückgerechnet**.

**Reiter-Zustand wird wiederhergestellt.** Das Tool schaltet auf "Protokoll",
liest und stellt den vorher aktiven Reiter danach wieder her -- auch wenn das
Lesen fehlschlägt. Wer das Panel auf "Alarme" stehen hatte, findet es danach
auf "Alarme". Der Wechsel selbst steht in `side_effects`, weil er während des
Aufrufs sichtbar ist.

**Die Filter des Protokolls können Einträge ausblenden** (Symbol, Auflösung,
Art -- vom Nutzer im Panel gesetzt). Ein gefiltertes Protokoll als
vollständig zu melden wäre eine falsche Erfolgsmeldung: sind Filter aktiv
oder ist die Liste noch nicht nachgeladen, sagt das eine Warnung.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js

from .alert_read import (
    LOG_TAB_ID,
    _BROWSER_PARAMS,
    _ensure_panel_open,
    switch_alert_tab,
)
from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import SmokeCall, tool

_Sleep = Optional[Callable[[float], Awaitable[None]]]

ALERT_LOG_EXPRESSION = load_js("alert_log_read")

# Feldauswahl. `filters` beschreibt den LESEVORGANG (welche
# Panel-Filter beim Lesen aktiv waren), nicht das Ereignis selbst --
# Diagnosefeld; die Kernaussage ("Protokoll gefiltert, unvollstaendig") steht
# ohnehin immer in `warnings`, unabhaengig von `fields` (s. Modulkopf
# `field_selection.py`: Fehlerantworten und Warnungen laufen an der Auswahl
# vorbei). `fully_loaded` bleibt dagegen Fachdatum im Standard-Set -- Gegenprobe:
# ein als vollstaendig gemeldetes, aber nicht fertig nachgeladenes Protokoll
# waere eine falsche Erfolgsmeldung (analog `truncated` bei
# `tv_data_get_strategy_trades`). Je Ereignis sind `fire_time_display`
# (redundanter Anzeigestring zu `fired_at_iso`), `ticker` (redundant zu
# `symbol`) und `webhook_status` nur auf Anforderung -- die Vorlage fuehrte die
# Ereignisfelder bislang nur pauschal als "events", hier erstmals einzeln
# aufgeschluesselt.
ALERT_LOG_FIELDS = FieldSpec(
    fields=(
        Field("event_id", standard=True, in_list="events"),
        Field("fired_at", standard=True, in_list="events"),
        Field("fired_at_iso", standard=True, in_list="events"),
        Field("fire_time_display", in_list="events"),
        Field("symbol", standard=True, in_list="events"),
        Field("ticker", in_list="events"),
        Field("name", standard=True, in_list="events"),
        Field("message", standard=True, in_list="events"),
        Field("webhook_status", in_list="events"),
        Field("count", standard=True),
        Field("filters", kind=DIAGNOSTIC),
        Field("fully_loaded", standard=True),
    ),
)


def _to_public_event(raw: dict) -> dict:
    """Übersetzt einen rohen Protokoll-Eintrag in die öffentliche Form dieses
    Tools -- englische Feldnamen, ungekürzt aus dem Rohmodell."""
    return {
        "event_id": raw.get("eventId"),
        "fired_at": raw.get("firedAt"),
        "fired_at_iso": raw.get("firedAtIso"),
        "fire_time_display": raw.get("fireTimeDisplay"),
        "symbol": raw.get("symbol"),
        "ticker": raw.get("ticker"),
        "name": raw.get("name"),
        "message": raw.get("message"),
        "webhook_status": raw.get("webhookStatus"),
    }


def _collect_warnings(filters: dict, fully_loaded: bool) -> list:
    """Ein gefiltertes oder nicht fertig geladenes Protokoll ist unvollständig
    -- das gehört gesagt, nicht verschwiegen."""
    warnings = []
    active = {key: value for key, value in filters.items() if value is not None}
    if active:
        warnings.append(
            f"Protokoll-Filter aktiv ({', '.join(sorted(active))}) -- "
            "die Liste zeigt nicht alle Auslösungen"
        )
    if not fully_loaded:
        warnings.append(
            "Protokoll noch nicht vollständig nachgeladen -- weitere Einträge "
            "erscheinen erst beim Scrollen im Panel"
        )
    return warnings


async def _restore_tab(client, previous_tab_id: Optional[str], *, sleep: _Sleep = None) -> list:
    """Stellt den vor dem Aufruf aktiven Reiter wieder her. Ist er schon der
    aktive (das Panel stand bereits auf "Protokoll"), passiert nichts."""
    if not previous_tab_id or previous_tab_id == LOG_TAB_ID:
        return []
    result = await switch_alert_tab(client, previous_tab_id, sleep=sleep)
    if not result.get("ok"):
        return [f"Reiter '{previous_tab_id}' ließ sich nicht wiederherstellen"]
    return [f"reiter_zurueckgestellt_auf_{previous_tab_id}"]


@tool(
    name="tv_alert_list_triggered_events",
    description=(
        "Liest das Alarmprotokoll -- die tatsächlich AUSGELÖSTEN Alarme mit "
        "Zeitpunkt, nicht ihre Definitionen (dafür tv_alert_list_definitions). Je "
        "Eintrag verfügbar: Ereignis-Kennung, Auslösezeitpunkt als "
        "Unix-Sekunden UND als ISO-Zeichenkette (echter Zeitwert, kein "
        "zurückgerechneter Anzeigestring) UND als Anzeigestring des Panels, "
        "voll qualifiziertes Symbol und Ticker, Name, Meldungstext und "
        "Webhook-Zustand. Gelesen wird die React-Fiber-Route des "
        "Protokoll-Reiters, nicht der gerenderte DOM. Ein leeres Protokoll "
        "ist ok:true mit leerer Liste. Sind im Panel Filter gesetzt oder ist "
        "die Liste noch nicht nachgeladen, sagt das eine Warnung -- die "
        "Liste ist dann unvollständig, unabhängig von 'fields'. Die Einträge "
        "tragen KEINE alert_id: eine Zuordnung zum auslösenden Alarm ist über "
        "diese Daten nicht möglich. Liefert ohne weitere Angabe je Eintrag "
        "event_id, fired_at, fired_at_iso, symbol, name und message, dazu "
        "count und fully_loaded; fire_time_display, ticker und "
        "webhook_status kommen je Eintrag nur auf Anforderung (fields, z. B. "
        "['+ticker']), ebenso 'filters' (['+diagnose'])."
    ),
    side_effects=(
        "öffnet bei Bedarf das Alarm-Panel und schaltet auf den Reiter "
        "'Protokoll'; der vorher aktive Reiter wird danach wiederhergestellt "
        "-- kein Chart-Zustand betroffen, kein Alarm verändert"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt events (Liste), count, filters, "
        "fully_loaded. Standard-Set je Eintrag: event_id, fired_at, "
        "fired_at_iso, symbol, name, message, dazu count, fully_loaded. Nur "
        "auf Anforderung je Eintrag: fire_time_display, ticker, "
        "webhook_status. Diagnosefeld: filters"
    ),
    params=_BROWSER_PARAMS,
    fields=ALERT_LOG_FIELDS,
)
async def alert_list_triggered_events(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    panel = await _ensure_panel_open(client, tab_id=LOG_TAB_ID)
    if not panel.get("ok"):
        return panel
    previous_tab_id = panel.get("previous_tab_id")
    side_effects: list = []

    try:
        result = await client.evaluate(ALERT_LOG_EXPRESSION)
    finally:
        # Der Ausgangsreiter wird auch dann zurückgestellt, wenn das Lesen
        # scheitert -- sonst bliebe das Panel auf einem Reiter stehen, den
        # der Nutzer nicht gewählt hat.
        restored = await _restore_tab(client, previous_tab_id)
    side_effects.extend(restored)

    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason", "alert_log_unavailable"),
            data={"detail": result.get("error", "Alarmprotokoll nicht lesbar")},
            side_effects=side_effects,
        )

    events = [_to_public_event(raw) for raw in result.get("entries", [])]
    filters = result.get("filters") or {}
    fully_loaded = bool(result.get("fully_loaded"))
    return build_result(
        True,
        "ok",
        data={
            "events": events,
            "count": len(events),
            "filters": filters,
            "fully_loaded": fully_loaded,
        },
        warnings=_collect_warnings(filters, fully_loaded),
        side_effects=side_effects,
    )
