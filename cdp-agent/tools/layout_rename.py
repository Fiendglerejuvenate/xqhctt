"""`layout_rename` -- benennt das aktuell geladene Cloud-Layout um.

**Warum der UI-Weg und nicht die interne API:** `TradingViewApi` kennt keinen
Umbenenn-Aufruf; `_saveChartService` deckt Anlegen (`createEmptyChart`) und
Speichern (`saveExistentChart`) ab, mehr nicht. Der einzige Weg ist
TradingViews eigener Menuepunkt "Umbenennen..." mit dem Dialog dahinter.

**Der Menuepunkt wird ueber sein Icon gefunden.** Er traegt weder `data-name`
noch `data-qa-id` noch ein Tastenkuerzel -- bliebe nur der deutsche
Anzeigetext, und der bricht auf englischer Oberflaeche. Dieselbe Mechanik wie
in `pine_rename.py` und `watchlist_read.py`; die Auswahl liegt geteilt in
`menu_icons.locate_single_by_signature()`, die Signatur-Konstante bleibt nach
der dortigen Regel in diesem Modul.

**Der Dialog ist derselbe wie beim Pine-Speichern** -- gemessen 18.08.2026:
`[data-name="rename-dialog"]` mit einem `input`, `[data-qa-id="save-btn"]`
("Umbenennen") und `[data-qa-id="cancel-btn"]`. Deshalb werden die vier
`pine_save_dialog_*`-Bausteine unveraendert mitbenutzt statt kopiert; ihr
Name traegt die Herkunft, nicht die Zustaendigkeit. Das Feld kommt mit dem
aktuellen Layoutnamen vorbelegt, `set_editor_source`-artiges Leeren ist nicht
noetig: der React-Setter ersetzt den Wert vollstaendig.

**Wirkungsnachweis ueber den lokalen Bindungszustand, nicht ueber
`layout_list`.** Fuer `layout_save` ist gemessen (24.07.2026), dass
`getSavedCharts()` einen stillen Schreibvorgang nicht rechtzeitig
widerspiegelt. Maessgeblich ist deshalb `metaInfo.name` aus
`layout_save_binding_state.js`; die Liste wird zusaetzlich gelesen und ihr
Ergebnis als `list_confirmed` mitgegeben, ohne den Erfolg daran zu binden.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js, render_js
from cdp.keyboard import press_escape
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .contract import build_result
from .layout_save import _identifier_matches_binding
from .menu_icons import locate_single_by_signature
from .registry import Param, SmokeSkip, tool

BINDING_STATE_EXPRESSION = load_js("layout_save_binding_state")
MENU_OPEN_EXPRESSION = load_js("layout_menu_open")
MENU_ITEMS_EXPRESSION = load_js("layout_menu_items")
DIALOG_STATE_EXPRESSION = load_js("pine_save_dialog_state")
DIALOG_CONFIRM_EXPRESSION = load_js("pine_save_dialog_confirm")
DIALOG_CANCEL_EXPRESSION = load_js("pine_save_dialog_cancel")
LAYOUT_LIST_EXPRESSION = load_js("layout_list_get")

# Der Stift von "Umbenennen..." -- SHA1 ueber die `d`-Attribute seiner
# SVG-Pfade, auf 12 Stellen gekuerzt. Am 18.08.2026 im Layout-Menue gemessen
# und dort genau einmal vorhanden; bitgleich mit demselben Eintrag im Pine-
# Titelmenue und im Watchlist-Kopfzeilenmenue (31.07.2026, in de_DE und en
# identisch). Die Konstante steht bewusst hier und nicht in `menu_icons.py`:
# dasselbe Icon in mehreren Menues heisst nicht dieselbe Zustaendigkeit.
RENAME_ICON_SIGNATURE = "dbad49e3a0be"

# Das Popup entsteht per React-State-Update, der Dialog ebenso -- beide stehen
# nicht zwingend im naechsten CDP-Roundtrip im DOM. Gepollt statt einmal nach
# fester Frist gemessen: ein einzelner zu frueher Blick ist von "nicht
# eingetreten" nicht zu unterscheiden.
POLL_ATTEMPTS = 12
POLL_INTERVAL = 0.25

# Der Cloud-Liste wird mehr Zeit gegeben als der Oberflaeche: sie propagiert
# ueber den Server, nicht ueber ein React-Update. Gemessen 18.08.2026 rund zwei
# Sekunden; 20 x 0,3 s = 6 s ist das Dreifache davon -- dieselbe Auslegung wie
# in `alert_delete` (dort das Vierfache des beobachteten Maximums).
LIST_POLL_ATTEMPTS = 20
LIST_POLL_INTERVAL = 0.3

_Sleep = Optional[Callable[[float], Awaitable[None]]]

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)


async def _default_sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)


async def _poll(
    client,
    expression: str,
    treffer,
    *,
    sleep,
    await_promise: bool = False,
    attempts: Optional[int] = None,
    interval: Optional[float] = None,
) -> dict:
    """Fragt denselben Zustand mehrfach ab, bis `treffer(antwort)` zutrifft.
    Liefert die letzte Antwort -- auch die erfolglose, damit der Aufrufer den
    tatsaechlich gemessenen Zustand melden kann statt eines leeren Fehlschlags."""
    runden = POLL_ATTEMPTS if attempts is None else attempts
    pause = POLL_INTERVAL if interval is None else interval
    antwort: dict = {}
    for _versuch in range(runden):
        antwort = await client.evaluate(expression, await_promise=await_promise)
        if treffer(antwort):
            return antwort
        await sleep(pause)
    return antwort


async def _aufraeumen(client) -> None:
    """Best-effort: offenen Dialog abbrechen, danach ein evtl. offenes Menue
    schliessen. Wirft nie -- das Aufraeumen darf den gemeldeten Grund des
    Fehlschlags nicht ueberschreiben."""
    try:
        await client.evaluate(DIALOG_CANCEL_EXPRESSION)
        await press_escape(client)
    except Exception:  # noqa: BLE001 -- best-effort Aufraeumen
        pass


@tool(
    name="tv_layout_rename",
    description=(
        "Benennt das Cloud-Layout um, an das der Chart GERADE gebunden ist -- "
        "über TradingViews Menüpunkt 'Umbenennen...', der über die Signatur "
        "seines Icons gefunden wird (sprachunabhängig, kein Anzeigetext). "
        "Optionaler 'identifier' (Name/Slug/ID aus layout_list) bestätigt das "
        "erwartete Ziel: hängt der Chart an einem ANDEREN Layout, bricht der "
        "Aufruf ab, bevor ein Menü geoeffnet wird (status: "
        "bound_to_different_layout). Trägt das Layout den gewünschten Namen "
        "bereits, passiert nichts (status: name_unchanged). Der Erfolg wird am "
        "lokalen Bindungszustand belegt (metaInfo.name); layout_list wird "
        "zusätzlich gelesen und als 'list_confirmed' gemeldet, ohne dass der "
        "Erfolg daran hängt -- die Liste spiegelt einen frischen Schreibvorgang "
        "gemessen nicht immer sofort. Benennt IMMER das geladene Layout: ein "
        "anderes wird nicht erreicht, dafür vorher layout_switch."
    ),
    side_effects=(
        "ändert den Namen des aktuell gebundenen Cloud-Layouts sofort und "
        "ohne weiteres Speichern (kein Undo für den vorherigen Namen); "
        "öffnet dafür kurzzeitig das Layout-Menü und den Umbenenn-Dialog "
        "und schließt beide wieder"
    ),
    smoke=SmokeSkip(
        reason=(
            "benennt beim generischen Konformitätslauf zwangsläufig das gerade "
            "geladene Cloud-Layout um (kein Undo) -- layout_rename läuft NUR "
            "gezielt gegen ein Testlayout, nie im automatischen Sammel-Smoke-Test"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt layout (id/slug), previous_name, "
        "new_name und list_confirmed (bool oder null, wenn die Liste nicht "
        "gelesen werden konnte)"
    ),
    params=(
        Param("new_name", str, required=True, description="Der neue Layoutname"),
        Param(
            "identifier",
            str,
            description="Erwarteter Ziel-Slug/-Name/-ID (aus layout_list) -- weicht die aktuelle Bindung ab, wird nichts umbenannt",
        ),
        *_BROWSER_PARAMS,
    ),
)
async def layout_rename(overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None) -> dict:
    overrides = overrides or {}
    sleeper = sleep or _default_sleep

    new_name = overrides.get("new_name")
    if not isinstance(new_name, str) or not new_name.strip():
        return build_result(
            False, "invalid_parameter", data={"detail": "new_name muss ein nicht-leerer str sein"}
        )
    new_name = new_name.strip()

    identifier = overrides.get("identifier")
    if identifier is not None and (not isinstance(identifier, str) or not identifier.strip()):
        return build_result(
            False, "invalid_parameter", data={"detail": "identifier muss, wenn angegeben, ein nicht-leerer str sein"}
        )
    identifier = identifier.strip() if identifier else None

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        # Bindung lesen, bevor irgendein Menue aufgeht -- dieselbe Reihenfolge
        # wie in `layout_save`: erst wissen, worauf man zielt, dann handeln.
        binding = await client.evaluate(BINDING_STATE_EXPRESSION)
        if not binding.get("ok"):
            return build_result(
                False,
                "binding_state_check_failed",
                data={"detail": binding.get("reason", "")},
                warnings=[
                    "Bindungszustand des Charts konnte nicht festgestellt werden -- "
                    "layout_rename hat NICHTS umbenannt (im Zweifel scheitern statt raten)."
                ],
            )

        layout_id = binding.get("layout_id")
        if not layout_id:
            return build_result(
                False,
                "chart_not_bound_to_layout",
                data={"detail": "Chart traegt keine Cloud-Layout-Bindung (metaInfo.id ist leer)"},
                warnings=[
                    "Dieser Chart ist an kein gespeichertes Layout gebunden -- es gibt nichts umzubenennen."
                ],
            )

        previous_name = binding.get("name")
        layout_data = {"id": layout_id, "slug": binding.get("slug")}

        if identifier is not None and not _identifier_matches_binding(identifier, binding):
            return build_result(
                False,
                "bound_to_different_layout",
                data={
                    "requested_identifier": identifier,
                    "bound_layout_id": layout_id,
                    "bound_slug": binding.get("slug"),
                    "bound_name": previous_name,
                },
                warnings=[
                    f"Der Chart ist an ein anderes Layout gebunden ({previous_name!r}, "
                    f"Slug {binding.get('slug')!r}) als das angeforderte Ziel ({identifier!r}). "
                    "layout_rename hat NICHTS umbenannt."
                ],
            )

        if previous_name == new_name:
            return build_result(
                True,
                "name_unchanged",
                data={"layout": layout_data, "previous_name": previous_name, "new_name": new_name},
            )

        # Der Menueknopf schaltet um: ein bereits offenes Popup wuerde ein Klick
        # schliessen. Und ein offenes Popup gehoert womoeglich dem Nutzer --
        # dann wird nicht hineingeklickt, sondern abgebrochen.
        vorher = await client.evaluate(MENU_ITEMS_EXPRESSION)
        if not vorher.get("ok"):
            return build_result(False, "menu_check_failed", data={"detail": vorher.get("reason", "")})
        if vorher.get("container_count"):
            return build_result(
                False,
                "menu_already_open",
                data={"container_count": vorher.get("container_count")},
                warnings=[
                    "Es steht bereits ein TradingView-Menue offen -- layout_rename hat nichts "
                    "angeklickt, weil nicht feststeht, ob es das Layout-Menue ist."
                ],
            )

        geoeffnet = await client.evaluate(MENU_OPEN_EXPRESSION)
        if not geoeffnet.get("ok"):
            return build_result(False, "menu_open_failed", data={"detail": geoeffnet.get("reason", "")})

        menu = await _poll(
            client,
            MENU_ITEMS_EXPRESSION,
            lambda a: a.get("ok") and a.get("container_count") == 1 and a.get("entries"),
            sleep=sleeper,
        )
        if not (menu.get("ok") and menu.get("container_count") == 1):
            await _aufraeumen(client)
            return build_result(
                False,
                "menu_not_open",
                data={"container_count": menu.get("container_count"), "detail": menu.get("reason", "")},
                warnings=["Das Layout-Menue ist nach dem Klick nicht (eindeutig) erschienen."],
            )

        item, grund = locate_single_by_signature(menu.get("entries") or [], RENAME_ICON_SIGNATURE)
        if item is None:
            await _aufraeumen(client)
            return build_result(
                False,
                f"rename_item_{grund}",
                data={
                    "expected_icon_signature": RENAME_ICON_SIGNATURE,
                    "entry_count": len(menu.get("entries") or []),
                },
                warnings=[
                    "Der Menuepunkt 'Umbenennen...' wurde ueber seine Icon-Signatur nicht "
                    "eindeutig gefunden -- es wurde nichts angeklickt."
                ],
            )

        klick = await client.evaluate(
            render_js("layout_menu_click_by_icon", ICON_PATH=safe_string(item.get("icon_path") or ""))
        )
        if not klick.get("ok"):
            await _aufraeumen(client)
            return build_result(False, "rename_item_click_failed", data={"detail": klick.get("reason", "")})

        dialog = await _poll(
            client, DIALOG_STATE_EXPRESSION, lambda a: a.get("ok") and a.get("present"), sleep=sleeper
        )
        if not (dialog.get("ok") and dialog.get("present")):
            await _aufraeumen(client)
            return build_result(
                False,
                "rename_dialog_not_open",
                data={"detail": dialog.get("reason", "")},
                warnings=["Der Umbenenn-Dialog ist nach dem Klick nicht erschienen."],
            )

        getippt = await client.evaluate(render_js("pine_save_dialog_type_name", NAME=safe_string(new_name)))
        if not getippt.get("ok"):
            await _aufraeumen(client)
            return build_result(False, "dialog_type_failed", data={"detail": getippt.get("reason", "")})

        # Erst lesen, dann bestaetigen: der React-Setter kann den Wert
        # uebernehmen, ohne dass der Knopf freigegeben wird -- ein Klick auf
        # einen deaktivierten Knopf waere ein Fehlschlag ohne Meldung.
        gefuellt = await _poll(
            client,
            DIALOG_STATE_EXPRESSION,
            lambda a: a.get("ok") and a.get("input_value") == new_name and a.get("save_disabled") is not True,
            sleep=sleeper,
        )
        if gefuellt.get("input_value") != new_name:
            await _aufraeumen(client)
            return build_result(
                False,
                "dialog_value_not_confirmed",
                data={"expected": new_name, "measured": gefuellt.get("input_value")},
                warnings=["Das Namensfeld traegt nicht den angeforderten Namen -- nicht bestaetigt."],
            )

        bestaetigt = await client.evaluate(DIALOG_CONFIRM_EXPRESSION)
        if not bestaetigt.get("ok"):
            await _aufraeumen(client)
            return build_result(False, "dialog_confirm_failed", data={"detail": bestaetigt.get("reason", "")})

        # Wirkungsnachweis: der lokale Bindungszustand muss den neuen Namen
        # tragen. Der Dialog schliesst sich dabei von selbst; bleibt er offen,
        # ist nichts umbenannt.
        nachher = await _poll(
            client, BINDING_STATE_EXPRESSION, lambda a: a.get("ok") and a.get("name") == new_name, sleep=sleeper
        )
        if nachher.get("name") != new_name:
            await _aufraeumen(client)
            return build_result(
                False,
                "rename_not_verified",
                data={
                    "layout": layout_data,
                    "previous_name": previous_name,
                    "new_name": new_name,
                    "measured_name": nachher.get("name"),
                },
                warnings=[
                    "Der Dialog wurde bestaetigt, aber der Bindungszustand traegt weiterhin "
                    "nicht den neuen Namen -- gemessenes Ergebnis, keine Vermutung."
                ],
            )

        # Zweitbeleg aus der Cloud-Liste -- gepollt, nicht einmal gelesen.
        # Gemessen 18.08.2026 ueber vier Live-Laeufe: in dreien trug
        # `getSavedCharts()` unmittelbar nach dem Bestaetigen noch den alten
        # Namen, rund zwei Sekunden spaeter den neuen; in einem war er sofort
        # da. Ein einzelner Blick unterscheidet "noch nicht propagiert" nicht
        # von "nicht angekommen" -- dasselbe Muster wie in
        # `layout_new._find_created_layout` und `alert_delete`.
        def _liste_zeigt_neuen_namen(antwort: dict) -> bool:
            if not antwort.get("ok"):
                return False
            treffer = [e for e in (antwort.get("layouts") or []) if str(e.get("id")) == str(layout_id)]
            return bool(treffer) and treffer[0].get("name") == new_name

        liste = await _poll(
            client,
            LAYOUT_LIST_EXPRESSION,
            _liste_zeigt_neuen_namen,
            sleep=sleeper,
            await_promise=True,
            attempts=LIST_POLL_ATTEMPTS,
            interval=LIST_POLL_INTERVAL,
        )
        list_confirmed = None
        if liste.get("ok"):
            list_confirmed = _liste_zeigt_neuen_namen(liste)

        warnings = []
        if list_confirmed is False:
            warnings.append(
                "layout_list fuehrt das Layout auch nach dem Warten noch unter dem alten "
                "Namen -- der lokale Bindungszustand ist bereits umgestellt. Der Nachlauf der "
                "Liste ist gemessen, ein Fehlschlag ist das nicht; sie zeigt es spaeter."
            )

        return build_result(
            True,
            "ok",
            data={
                "layout": layout_data,
                "previous_name": previous_name,
                "new_name": new_name,
                "list_confirmed": list_confirmed,
            },
            side_effects=["layout_in_cloud_umbenannt"],
            warnings=warnings,
        )
