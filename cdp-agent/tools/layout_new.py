"""`layout_new_and_activate` -- eigene Datei statt Anbau an `layout_manage.py`
(das ueberschritt sonst die 350-Zeilen-Grenze; derselbe Schnitt wie zuvor bei
`layout_save.py`). Zustaendigkeit: der UI-Anlegepfad fuer ein neues Layout
samt Wirkungsnachweis -- `layout_manage.py` behaelt die API-Wege
(`layout_list`, `layout_switch`).

`layout_new_and_activate` braucht den UI-Pfad (`_saveChartService
.createEmptyChart()` zeigt nur einen Dialog, legt nichts an) UND oeffnet nach
Bestaetigung MANCHMAL einen NEUEN Tab (die Ziel-Frage dieser Tool-Gruppe, hier
ueber den Layout-Weg statt ueber `tab_open_new_and_activate`) -- deshalb der
Wechsel des aktiven CDP-Ziels ueber `tab_state`, identisch zum Muster in
`tab_manage.py`.

Cloud-Aufraeumen ist hier heikler als sonst: kein verlaesslicher Loeschweg
fuer ein einmal angelegtes Layout gefunden. Der generische Konformitaetslauf
prueft `layout_new_and_activate` deshalb NUR mit leerem Namen
(`invalid_parameter`, kein Cloud-Zugriff) -- live bricht der zugehoerige
Mechanismus-Test unmittelbar vor dem Bestaetigen ab (`layout_new_cancel.js`).
Ein dedizierter Live-Test des tatsaechlichen Erfolgspfads existiert, ist aber
standardmaessig uebersprungen (Opt-in `TV_DEV_ALLOW_LAYOUT_CREATE=1`) -- jeder
echte Lauf legt ein irreversibles Cloud-Layout an.

**Wirkungsnachweis statt Tab-Nachweis:** Gemessen 24.07.2026
(zweites Testlayout): TradingView legt das Cloud-Layout an, OHNE
zwingend ein neues Tab-Target zu oeffnen -- "ein neuer Tab ist aufgegangen"
war KEIN verlaesslicher Erfolgsnachweis mehr. `layout_new_and_activate` liest
nach dem Absenden `layout_list` erneut und vergleicht per ID-Diff gegen den
Stand vor dem Absenden: kommt ein Layout mit dem angeforderten Namen NEU dazu,
gilt das Anlegen als erfolgreich (Slug/ID zurueckgegeben, in `side_effects`
vermerkt) -- unabhaengig davon, ob dabei ein neues Tab aufging. Ob ein Tab
entstand, ist reine Zusatzinformation in `data`, keine Erfolgsbedingung mehr.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from cdp import connection, discovery, wait
from cdp.client import PAGE_PING
from cdp.errors import CdpError
from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

from . import tab_state
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .health import TRADINGVIEW_URL_FRAGMENT
from .layout_manage import _BROWSER_PARAMS, LAYOUT_LIST_EXPRESSION, _Sleep
from .registry import Param, SmokeCall, tool

# Gemessen (22.07.2026): `_saveChartService.createEmptyChart()` zeigt den Dialog
# per React-State-Update -- der DOM-Knoten `[data-name="create-dialog"]` steht
# nicht zwingend schon beim allernaechsten CDP-Roundtrip. Derselbe Retry wie
# beim Indikator-Dialog (`indicator_dialog.py:TYPE_RETRY_ATTEMPTS`),
# statt eines festen Sleeps.
TYPE_NAME_RETRY_ATTEMPTS = 5
TYPE_NAME_RETRY_INTERVAL = 0.2


async def _wait_for_new_chart_target(
    config, before_ids: set, *, sleep: _Sleep, attempts: int = 25, interval: float = 0.3
) -> Optional[dict]:
    """Pollt, bis ein bisher unbekannter Chart-Tab auftaucht (die Ziel-Frage
    ueber den Layout-Weg) -- kein festes Sleep, gerundet wie `cdp/wait.py`."""
    sleeper = sleep or asyncio.sleep
    for _ in range(attempts):
        targets = await discovery.fetch_targets(config.debug_port)
        charts = [
            p
            for p in discovery.find_page_targets(targets, TRADINGVIEW_URL_FRAGMENT)
            if "/chart" in (p.get("url") or "")
        ]
        new_ones = [p for p in charts if p.get("id") not in before_ids]
        if new_ones:
            return new_ones[0]
        await sleeper(interval)
    return None


# Gemessen (24.07.2026): ein neuer Tab ist keine verlaessliche
# Erfolgsbedingung mehr -- der Wirkungsnachweis laeuft stattdessen ueber
# `layout_list`: nach dem Absenden wird erneut gelesen und per ID-Diff
# geprueft, ob ein Layout mit dem angeforderten Namen NEU dazugekommen ist.
# Poll statt fixer Sleep, weil die Cloud-Antwort propagieren kann.
LAYOUT_VERIFY_RETRY_ATTEMPTS = 10
LAYOUT_VERIFY_RETRY_INTERVAL = 0.3

# Grosszuegiger als der CDP-Standard, aus demselben Grund wie bei
# `tv_layout_switch`: `loadChartFromServer()` holt Studies und Zeichnungen vom
# Server nach. Ein frisch angelegtes Layout ist zwar leer, der Roundtrip bleibt
# aber derselbe.
LAYOUT_ACTIVATE_TIMEOUT_SECONDS = 30.0


async def _activate_created_layout(client, created: dict, *, sleep: _Sleep = None) -> tuple[bool, str]:
    """Laedt das eben angelegte Layout im laufenden Tab -- derselbe interne Weg,
    den `tv_layout_switch` benutzt (`loadChartFromServer()`).

    Liefert `(aktiviert, warnung)`. Ein Fehlschlag kippt das Anlegen NICHT: das
    Layout steht dann in der Cloud, nur der Chart haengt noch am alten. Das ist
    ein wahres Teilergebnis und wird als Warnung benannt, statt ein gelungenes
    Anlegen nachtraeglich zu einem Fehlschlag zu erklaeren -- es gibt keinen
    Loeschweg, ein `ok:false` hier waere fuer den Aufrufer irrefuehrend.
    """
    identifier = created.get("url") or created.get("id")
    if identifier is None:
        return False, (
            "Das Layout wurde angelegt, liess sich aber nicht aktivieren: die Layout-Liste "
            "lieferte weder Slug noch ID. Der Chart haengt weiter am bisherigen Layout -- "
            "mit tv_layout_switch dorthin wechseln."
        )
    try:
        result = await client.evaluate(
            render_js("layout_switch", IDENTIFIER=safe_string(str(identifier))),
            await_promise=True,
            timeout=LAYOUT_ACTIVATE_TIMEOUT_SECONDS,
        )
    except CdpError as exc:
        return False, (
            "Das Layout wurde angelegt, das Laden im laufenden Tab brach aber ab "
            f"({exc}). Der Chart haengt weiter am bisherigen Layout -- mit "
            "tv_layout_switch dorthin wechseln."
        )
    if not (result or {}).get("ok"):
        return False, (
            "Das Layout wurde angelegt, liess sich aber nicht laden "
            f"({(result or {}).get('error', 'unbekannt')}). Der Chart haengt weiter am "
            "bisherigen Layout -- mit tv_layout_switch dorthin wechseln."
        )
    return True, ""


async def _find_created_layout(
    client,
    ids_before: set,
    name: str,
    *,
    sleep: _Sleep,
    attempts: int = LAYOUT_VERIFY_RETRY_ATTEMPTS,
    interval: float = LAYOUT_VERIFY_RETRY_INTERVAL,
) -> Optional[dict]:
    """Wirkungsnachweis: sucht in `layout_list` ein Layout, das
    seit `ids_before` NEU dazugekommen ist und den angeforderten Namen traegt
    -- unabhaengig davon, ob dabei ein neues Tab-Target aufging (kein
    verlaessliches Kriterium mehr, s. Moduldocstring). Case-insensitiver
    Namensvergleich, analog zum Bindungsabgleich in `pine_save.py`. Liefert
    den vollen Layout-Eintrag (id/name/url=Slug/...) oder `None`, wenn nach
    allen Versuchen kein passendes neues Layout auftaucht."""
    sleeper = sleep or asyncio.sleep
    target_name = name.strip().lower()
    for attempt in range(attempts):
        result = await client.evaluate(LAYOUT_LIST_EXPRESSION, await_promise=True)
        if result.get("ok"):
            for layout in result.get("layouts", []):
                if layout.get("id") in ids_before:
                    continue
                if (layout.get("name") or "").strip().lower() == target_name:
                    return layout
        if attempt + 1 < attempts:
            await sleeper(interval)
    return None


@tool(
    name="tv_layout_new_and_activate",
    description=(
        "Legt ein neues, leeres, benanntes Layout an -- nur über den UI-Pfad "
        "möglich (kein API-Save-Weg gefunden): öffnet den 'Layout erstellen'-"
        "Dialog, tippt den Namen, bestätigt. TradingView öffnet das neue "
        "Layout dabei MANCHMAL in einem neuen Tab (kein verlässliches "
        "Erfolgskriterium, gemessen) -- der Erfolg wird stattdessen "
        "über layout_list nachgewiesen: kam seit dem Absenden ein Layout mit "
        "dem angeforderten Namen dazu, gilt das Anlegen als erfolgreich, "
        "unabhängig vom Tab. Öffnet TradingView doch einen neuen Tab, "
        "wechselt das aktive CDP-Ziel automatisch dorthin. Der Chart hängt "
        "danach am NEUEN Layout: kam kein Tab, wird es im laufenden Tab "
        "geladen (derselbe interne Weg wie tv_layout_switch) -- vorher blieb "
        "der Chart in diesem Fall am alten Layout hängen, während das Tool "
        "Erfolg meldete, und ein anschließender Schreibzugriff traf das "
        "falsche Layout. 'activated' im Ergebnis sagt gemessen, ob das "
        "gelungen ist; scheitert nur das Laden, bleibt es beim Erfolg für "
        "das Anlegen (das Layout steht in der Cloud) und eine Warnung nennt "
        "den offenen Rest."
    ),
    side_effects=(
        "legt ein neues, irreversibles Layout in der TradingView-Cloud an "
        "(kein Löschweg) und macht es zum geladenen Layout des Charts -- "
        "öffnet dabei manchmal zusätzlich einen neuen Browser-Tab und "
        "wechselt dann das aktive CDP-Ziel auf diesen Tab; sonst wird im "
        "laufenden Tab dorthin gewechselt (der bisherige Chart-Zustand ist "
        "damit nicht mehr geladen -- Ungespeichertes vorher sichern)"
    ),
    smoke=SmokeCall(params={"name": ""}),
    returns=(
        "Kontrakt-Ergebnis; data trägt name, slug, layout_id, "
        "new_tab_opened, activated sowie -- nur wenn ein neues Tab aufging -- "
        "target_id und url; wait und symbol, sobald das neue Layout geladen ist"
    ),
    params=(
        Param("name", str, required=True, description="Name des neuen Layouts"),
        *_BROWSER_PARAMS,
    ),
)
async def layout_new_and_activate(
    overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None
) -> dict:
    overrides = overrides or {}
    name = overrides.get("name")
    if not isinstance(name, str) or not name.strip():
        return build_result(False, "invalid_parameter", data={"detail": "name ist Pflicht (nicht-leerer str)"})
    name = name.strip()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        opened = await client.evaluate(load_js("layout_new_open_dialog"))
        if not opened.get("ok"):
            return build_result(False, "dialog_open_failed", data={"detail": opened.get("error", "")})

        sleeper = sleep or asyncio.sleep
        type_expression = render_js("layout_new_type_name", NAME=safe_string(name))
        typed = {"ok": False}
        for attempt in range(TYPE_NAME_RETRY_ATTEMPTS):
            typed = await client.evaluate(type_expression)
            if typed.get("ok"):
                break
            if attempt + 1 < TYPE_NAME_RETRY_ATTEMPTS:
                await sleeper(TYPE_NAME_RETRY_INTERVAL)
        if not typed.get("ok"):
            await client.evaluate(load_js("layout_new_cancel"))
            return build_result(False, "dialog_type_failed", data={"detail": typed.get("reason", "")})

        targets_before = await discovery.fetch_targets(_config.debug_port)
        ids_before = {
            p["id"]
            for p in discovery.find_page_targets(targets_before, TRADINGVIEW_URL_FRAGMENT)
            if "/chart" in (p.get("url") or "")
        }

        # Referenzstand der Layout-Liste VOR dem Absenden -- der
        # eigentliche Wirkungsnachweis laeuft per ID-Diff dagegen, nicht mehr
        # allein ueber den Tab. Schlaegt der Lesezugriff hier fehl, bleibt
        # ids_before leer -- der Diff verliert Praezision, bricht aber nicht
        # ab.
        layouts_before = await client.evaluate(LAYOUT_LIST_EXPRESSION, await_promise=True)
        layout_ids_before = (
            {layout.get("id") for layout in layouts_before.get("layouts", [])}
            if layouts_before.get("ok")
            else set()
        )

        submitted = await client.evaluate(load_js("layout_new_submit"))
        if not submitted.get("ok"):
            await client.evaluate(load_js("layout_new_cancel"))
            return build_result(False, "dialog_submit_failed", data={"detail": submitted.get("reason", "")})

        new_target = await _wait_for_new_chart_target(_config, ids_before, sleep=sleep)

        # Verifikation laeuft ueber denselben Client, auf dem gerade aktiv
        # gearbeitet wird: ist ein neues Tab aufgegangen, ist das der neue
        # Client (dieselbe interne API/derselbe Account, kein zweiter
        # Verbindungsaufbau noetig); sonst der bisherige.
        verify_client = client
        new_client = None
        if new_target is not None:
            tab_state.set_active_target_id(new_target["id"])
            new_client = await connection.get_client(new_target["webSocketDebuggerUrl"], ping=PAGE_PING)
            verify_client = new_client

        created = await _find_created_layout(verify_client, layout_ids_before, name, sleep=sleep)
        if created is None:
            return build_result(
                False,
                "layout_creation_not_verified",
                data={"name": name, "new_tab_opened": new_target is not None},
                warnings=[
                    "Nach dem Absenden wurde in layout_list KEIN neu dazugekommenes Layout "
                    f"mit dem Namen {name!r} gefunden -- gemessenes Ergebnis, keine Vermutung. "
                    "Von Hand in TradingView pruefen, bevor erneut aufgerufen wird (kein "
                    "Loeschweg fuer bereits angelegte Layouts)."
                ],
            )

        side_effects = ["layout_angelegt_in_cloud"]
        wait_state = None
        symbol = None
        warnings: list[str] = []
        activated = False
        if new_target is not None:
            wait_state = await wait.wait_for_chart_ready(new_client, sleep=sleep)
            state = await read_chart_state(new_client)
            symbol = state.get("symbol")
            side_effects += ["neuer_tab_geoeffnet", "aktives_ziel_gewechselt"]
            activated = True
        else:
            # Seit 21.08.2026 oeffnet TradingView KEINEN neuen Tab, wird
            # das neue Layout jetzt im laufenden Tab geladen -- vorher blieb der
            # Chart am alten Layout haengen, waehrend das Tool ok:true meldete
            # (gemessen: Layout TN0N6BNm angelegt, chart_get_state zeigte
            # unveraendert das Testlayout). Der Name sagt "and_activate" zu, und ein
            # anschliessender Schreibzugriff traf sonst das ALTE Layout des
            # Nutzers -- genau die Verwechslung, vor der der Skill warnt.
            # Adressiert wird ueber den Slug des eben angelegten Layouts, nicht
            # ueber den Namen: der ist zu diesem Zeitpunkt eindeutig gemessen.
            activated, activation_warning = await _activate_created_layout(
                client, created, sleep=sleep
            )
            if activated:
                wait_state = await wait.wait_for_chart_ready(client, sleep=sleep)
                state = await read_chart_state(client)
                symbol = state.get("symbol")
                side_effects.append("layout_gewechselt")
            else:
                warnings.append(activation_warning)

        return build_result(
            True,
            "ok",
            data={
                "name": name,
                "slug": created.get("url"),
                "layout_id": created.get("id"),
                "new_tab_opened": new_target is not None,
                # Sagt gemessen, ob der Chart nach diesem Aufruf am
                # NEUEN Layout haengt -- der Aufrufer muss das nicht mehr selbst
                # ueber chart_get_state nachpruefen, um es zu wissen.
                "activated": activated,
                "target_id": new_target["id"] if new_target else None,
                "url": new_target.get("url") if new_target else None,
                "wait": wait_state,
                "symbol": symbol,
            },
            side_effects=side_effects,
            warnings=warnings,
        )
