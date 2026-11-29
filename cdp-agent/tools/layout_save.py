# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`layout_save` -- eigene Datei statt Anbau an `layout_manage.py`
(das haette die 350-Zeilen-Grenze gerissen).

**Messung 24.07.2026:** Speichern lief bis dahin nur ueber den UI-Pfad
(Strg+S im Browser) -- kein Tool dafuer. Quelltext-Introspektion (read-only
`evaluate`-Aufrufe gegen das Testlayout) von `TradingViewApi._saveChartService`
zeigt einen direkten API-Weg, ohne Klick:

- `_chartWidgetCollection.metaInfo.{id,uid,name}` sind reine Getter und
  tragen Cloud-ID, URL-Slug und Namen des Layouts, an das der Chart GERADE
  gebunden ist -- deckt sich exakt mit den gleichnamigen Feldern aus
  `layout_list` (gemessen: `uid.value()` == "aBcDeFgH", `id.value()` ==
  123456789, `name.value()` == "Testlayout", passend zum `layout_list`-Eintrag
  fuer das Testlayout). Das ist der Bindungsnachweis, den `layout_save` VOR
  jedem Speichervorgang liest (analog `pine_editor_binding_state.js`)
  -- `cdp/js/layout_save_binding_state.js`.
- `_saveChartService.saveExistentChart(undefined, onSuccess, onError)` loest
  den eigentlichen Schreibvorgang aus -- direkt aufrufbar wie
  `createEmptyChart()`, kein synthetischer Klick noetig
  (`cdp/js/layout_save_execute.js`).

**Anders als bei `pine_save`/Ctrl+S gibt es hier keinen premature Side-Effect:**
die API kennt kein Zielargument, sie speichert IMMER in das aktuell gebundene
Layout. Die Gefahr liegt deshalb nicht im Aufruf selbst, sondern darin, dass
der Chart an ein ANDERES Layout gebunden sein koennte, als der Aufrufer
erwartet (z. B. nach einem missglueckten `layout_switch` oder einem falschen
aktiven Tab). Reihenfolge: Bindung lesen, gegen einen optionalen `identifier`
abgleichen, bei Abweichung abbrechen -- ALLES vor `saveExistentChart`.

**Korrektur waehrend der Live-Abnahme (24.07.2026): `layout_list` ist HIER
KEIN brauchbarer Wirkungsnachweis -- gemessen, nicht angenommen.** Der
urspruengliche Entwurf (analog zum Wirkungsnachweis in `layout_new_and_activate`) las
nach dem Speichern erneut
`layout_list` und verglich Symbol/Aufloesung des Eintrags gegen den Live-
Chart-Zustand. Live-Messung: `_saveChartService.saveExistentChart()` meldete
`ok:true`, der lokale Bindungszustand zeigte `has_changes:false` (das
Speichern hatte also tatsaechlich stattgefunden) -- `layout_list`s Eintrag
fuer dasselbe Layout zeigte trotzdem weiterhin `symbol:""` und ein
unveraendertes `modified`-Datum, auch nach mehreren Sekunden Polling. Der
END-GUELTIGE Beweis kam erst ueber einen kompletten Tab-Neuaufbau (Tab
schliessen, `tv_system_ensure_chart_session_ready`/`tab_open_new_and_activate` neu oeffnen, `chart_get_state` lesen):
Symbol/Aufloesung/Chart-Typ/Study waren nach dem kompletten Neuladen
tatsaechlich persistent. `getSavedCharts()` (Quelle von `layout_list`) fragt
zwar bei jedem Aufruf frisch den Server (`ht.backend.getCharts()`, kein
Client-Cache) -- die dort gelieferten Summary-Felder `symbol`/`modified`
scheinen aber nicht (jedenfalls nicht innerhalb mehrerer Sekunden) durch einen
"stillen" Save aktualisiert zu werden, anders als der eigentliche Chart-
Inhalt. **Deshalb prueft `layout_save` die Wirkung stattdessen ueber den
lokalen Bindungszustand nach dem Aufruf:** `has_changes` muss von `true` auf
`false` wechseln (derselbe `_chartChangesWatcher`, den TradingView selbst vor
ungewolltem Datenverlust beim Navigieren befragt -- kein blosser Klick-Erfolg,
sondern ein eigenstaendiges internes Signal), UND die vom Erfolgs-Callback
gemeldete `uid` muss mit dem VOR dem Speichern gelesenen Ziel-Slug
uebereinstimmen (schuetzt gegen einen internen Redirect-Randfall).
Schlaegt eine der beiden Pruefungen fehl, meldet `layout_save` `ok:false` --
auch wenn die Speicher-API selbst `ok:true` zurueckgab (ihr Erfolgszweig ist
kein hinreichender Beweis fuer sich allein, s. Wirkungsnachweis-Prinzip)."""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js

from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .registry import Param, SmokeSkip, tool

BINDING_STATE_EXPRESSION = load_js("layout_save_binding_state")
SAVE_EXECUTE_EXPRESSION = load_js("layout_save_execute")

_Sleep = Optional[Callable[[float], Awaitable[None]]]

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)


def _identifier_matches_binding(identifier: str, binding: dict) -> bool:
    """Vergleicht einen optionalen Ziel-Bezeichner (Name/Slug/ID) case-
    insensitiv gegen den gelesenen Bindungszustand -- dieselbe Dreifach-
    Pruefung wie beim Aufloesen in `layout_switch.js` (id/url/name), hier in
    Python statt JS, weil der Bindungszustand schon vorliegt."""
    target = identifier.strip().lower()
    candidates = [
        str(binding.get("layout_id") or "").lower(),
        (binding.get("slug") or "").strip().lower(),
        (binding.get("name") or "").strip().lower(),
    ]
    return target in candidates and any(candidates)


@tool(
    name="tv_layout_save",
    description=(
        "Speichert den aktuellen Chart-Zustand (Symbol, Auflösung, Studies, "
        "Zeichnungen) in das Layout, an das der Chart GERADE gebunden ist -- "
        "über die interne API (_saveChartService.saveExistentChart()), kein "
        "Tastendruck. Optionaler 'identifier' (Name/Slug/ID aus layout_list) "
        "bestätigt das erwartete Ziel: hängt der Chart an einem ANDEREN "
        "Layout, bricht der Aufruf VOR jedem Schreibzugriff ab (status: "
        "bound_to_different_layout). Der Erfolg wird am lokalen Bindungs-"
        "zustand belegt (has_changes wechselt auf false, gemeldete uid passt "
        "zum Ziel) -- layout_list zeigt einen stillen Save gemessen NICHT "
        "sofort an und taugt hier nicht als Nachweis."
    ),
    side_effects=(
        "überschreibt den Inhalt des aktuell gebundenen Cloud-Layouts mit dem "
        "Live-Chart-Zustand -- irreversibel (kein Undo für den vorherigen "
        "Stand); bricht ohne jeden Schreibzugriff ab, wenn ein angegebener "
        "'identifier' nicht zum gebundenen Layout passt"
    ),
    smoke=SmokeSkip(
        reason=(
            "überschreibt beim generischen Konformitätslauf zwangsläufig das "
            "aktuell gebundene Cloud-Layout (kein Undo) -- layout_save läuft NUR "
            "gezielt gegen das Testlayout, nie im automatischen "
            "Sammel-Smoke-Test"
        )
    ),
    returns=(
        "Kontrakt-Ergebnis; data trägt layout (id/name/slug), symbol, "
        "resolution, verified (bool, ob der lokale Bindungszustand die "
        "Speicherung bestätigt)"
    ),
    params=(
        Param(
            "identifier",
            str,
            description="Erwarteter Ziel-Slug/-Name/-ID (aus layout_list) -- weicht die aktuelle Bindung ab, wird nichts gespeichert",
        ),
        *_BROWSER_PARAMS,
    ),
)
async def layout_save(
    overrides: Optional[dict] = None, *, config=None, sleep: _Sleep = None
) -> dict:
    overrides = overrides or {}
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
        # Bindungszustand VOR jedem Schreibzugriff lesen, nicht
        # danach (dieselbe Reihenfolge wie `pine_save.py::get_binding_state`,
        # auch wenn hier kein Tastendruck die Reihenfolge erzwingt: die API
        # selbst kennt kein Zielargument, sie schreibt immer in die aktuelle
        # Bindung -- die Verweigerung schuetzt vor einem falsch geladenen Chart).
        binding = await client.evaluate(BINDING_STATE_EXPRESSION)
        if not binding.get("ok"):
            return build_result(
                False,
                "binding_state_check_failed",
                data={"detail": binding.get("reason", "")},
                warnings=[
                    "Bindungszustand des Charts konnte nicht festgestellt werden -- "
                    "layout_save hat NICHTS gespeichert (im Zweifel scheitern statt raten)."
                ],
            )

        layout_id = binding.get("layout_id")
        if not layout_id:
            return build_result(
                False,
                "chart_not_bound_to_layout",
                data={"detail": "Chart traegt keine Cloud-Layout-Bindung (metaInfo.id ist leer)"},
                warnings=[
                    "Dieser Chart ist an kein gespeichertes Layout gebunden -- layout_save "
                    "aktualisiert nur ein BESTEHENDES Layout, legt keines an (dafuer: layout_new_and_activate)."
                ],
            )

        if identifier is not None and not _identifier_matches_binding(identifier, binding):
            return build_result(
                False,
                "bound_to_different_layout",
                data={
                    "requested_identifier": identifier,
                    "bound_layout_id": binding.get("layout_id"),
                    "bound_slug": binding.get("slug"),
                    "bound_name": binding.get("name"),
                },
                warnings=[
                    f"Der Chart ist an ein anderes Layout gebunden ({binding.get('name')!r}, "
                    f"Slug {binding.get('slug')!r}) als das angeforderte Ziel ({identifier!r}). "
                    "layout_save hat NICHTS gespeichert."
                ],
            )

        state = await read_chart_state(client)
        if not state.get("ok"):
            return build_result(False, "chart_state_unavailable", data={"detail": state.get("error", "")})
        symbol = state.get("symbol")
        resolution = state.get("resolution")

        save_result = await client.evaluate(SAVE_EXECUTE_EXPRESSION, await_promise=True, timeout=20.0)
        layout_data = {"id": layout_id, "name": binding.get("name"), "slug": binding.get("slug")}

        if not save_result.get("ok"):
            return build_result(
                False,
                "layout_save_failed",
                data={"layout": layout_data, "symbol": symbol, "resolution": resolution, "detail": save_result.get("error", "")},
                warnings=["_saveChartService.saveExistentChart() meldete keinen Erfolg -- nichts als gespeichert behauptet."],
            )

        # Wirkungsnachweis (s. Moduldocstring -- gemessen KEIN
        # layout_list-Diff, das zeigt einen stillen Save nicht rechtzeitig):
        # der lokale Bindungszustand muss nach dem Aufruf "gespeichert" sagen
        # (has_changes:false) UND die gemeldete uid muss zum vorher gelesenen
        # Ziel-Slug passen.
        after = await client.evaluate(BINDING_STATE_EXPRESSION)
        uid_matches = save_result.get("uid") == binding.get("slug")
        changes_cleared = after.get("ok") and after.get("has_changes") is False

        if not (uid_matches and changes_cleared):
            return build_result(
                False,
                "layout_save_not_verified",
                data={
                    "layout": layout_data,
                    "symbol": symbol,
                    "resolution": resolution,
                    "save_result": save_result,
                    "binding_after": after,
                },
                warnings=[
                    "Die Speicher-API meldete ok:true, aber der Bindungszustand danach bestaetigt "
                    "das nicht (uid-Abgleich oder has_changes) -- gemessenes Ergebnis, keine "
                    "Vermutung. layout_save meldet den Vorgang deshalb als nicht bestaetigt."
                ],
            )

        return build_result(
            True,
            "ok",
            data={
                "layout": layout_data,
                "symbol": symbol,
                "resolution": resolution,
                "verified": True,
            },
            side_effects=["layout_in_cloud_gespeichert"],
        )
