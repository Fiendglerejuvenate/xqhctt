"""`indicator_chart_set_inputs`, `indicator_chart_set_visibility`.

Beide sind reine JS-Injektion ueber die offizielle Study-API -- kein Dialog
noetig (anders als `indicator_add`). `indicator_chart_set_inputs`
setzt die Werte NACH dem Anlegen separat und liest sie zurueck: das
Inputs-Argument von `createStudy()` gilt als unzuverlaessig (Issue #249 des
Altprojekts, gemessen im Vorgaenger-Code uebernommen).

**Wirkungsnachweis (seit dem Befund vom 20.08.2026):** Das Setzen
laeuft ueber `getStudyById().getInputValues()/setInputValues()`, also ueber die
`{id, value}`-Liste der DEKLARIERTEN Inputs. Das Roh-Input-Objekt einer
Pine-Studie (`dataSources()[i].inputs()`, die Quelle von
`indicator_chart_get_inputs`) traegt darueber hinaus technische Felder --
`text` mit dem kompilierten Quelltext, `pineId`, `pineVersion` --, die in
dieser Liste nicht vorkommen. Gemessen an `trend_viewer_001_inc_1` (37 Inputs):
nach einem `setInputValues()` stand das Roh-Objekt leer da, die Studie meldete
"Can't parse pine", und zu retten war sie nur durch Entfernen und Neuauflegen
(neue ID, alle Eingaben auf Vorgabe).

Der frueher gepruefte Nachweis konnte das nicht sehen: `studies_unchanged`
vergleicht Study-IDs (die aendert sich nicht) und `confirmed` liest die
gesetzten Werte ueber dieselbe `getInputValues()` zurueck (dort steht der neue
Wert wirklich). Beide Pruefungen blieben gruen, waehrend die Studie zerbrach --
gemessen wurde die falsche Sache. Deshalb wird jetzt die SCHLUESSELMENGE des
Roh-Objekts vor und nach dem Setzen verglichen
(`cdp/js/chart_indicator_input_keys.js`); verschwundene Schluessel sind ein
Fehlschlag, kein Beiwerk.

**Verhindert ist der Verlust damit nicht, nur gemeldet.** Ob und wie sich
`setInputValues()` aufrufen laesst, ohne die technischen Felder zu verlieren,
ist an TradingViews Interna nicht abzulesen und am laufenden Chart nicht
gemessen. Bis dahin gilt: lieber ein ehrliches `ok:false` mit dem Reparaturweg
als ein `ok:true` ueber einer zerstoerten Studie.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import require_finite, safe_string

from . import pine_runtime_errors
from .chart_common import resolve_chart_client
from .chart_lock import chart_lock
from .chart_state import read_chart_state
from .contract import build_result
from .registry import Param, SmokeCall, tool


# Ein ungueltiger Input-WERT bricht die Studie, ohne dass ein Schluessel
# verschwindet -- gemessen 21.08.2026 an einer Test-Strategie mit
# `in_5: "percent"` (ein Auswahl-Input, der diesen Wert
# nicht kennt): `unknown_inputs` blieb leer, `confirmed` trug den neuen Wert,
# die Schluesselmenge blieb vollstaendig, und die Studie meldete
# "Internal server study error" und rechnete nicht mehr. Reversibel durch
# Zuruecksetzen auf einen gueltigen Wert, aber vom Ergebnis her nicht zu
# erkennen.
#
# Der Fehler erscheint nicht sofort: er entsteht, waehrend TradingViews Server
# das Skript rechnet. Vier Messungen ergaben 0,642 / 0,645 / 0,645 / 0,781 s.
# Deckel auf dem rund Vierfachen des gemessenen Maximums -- gepollt, nicht
# einmal nach fester Frist gemessen.
RUNTIME_POLL_INTERVAL = 0.25
RUNTIME_POLL_ATTEMPTS = 12


async def _read_runtime_error(client, indicator_id: str) -> tuple[Optional[dict], bool]:
    """Ein Blick auf den Laufzeit-Status einer Studie. `(fehler, gelesen)` --
    `fehler` ist `None`, wenn keiner anliegt, `gelesen` sagt, ob die Messung
    ueberhaupt zustande kam. Ein misslungener Lesezugriff ist nicht
    "kein Fehler"."""
    try:
        raw = await pine_runtime_errors._fetch_status_entries(client, indicator_id)
    except Exception:  # noqa: BLE001 -- Beiwerk, darf das Setz-Ergebnis nicht kippen
        return None, False
    if not raw.get("ok"):
        return None, False
    # Schluessel heisst `studies` (s. `cdp/js/pine_runtime_errors_get.js`),
    # nicht `entries` -- ein falscher Name liefe hier still ins Leere und
    # meldete jede kaputte Studie als unauffaellig.
    for entry_raw in (raw.get("studies") or []):
        entry = pine_runtime_errors._build_entry(entry_raw)
        if entry.get("has_runtime_error"):
            return {
                "code": entry.get("code"),
                "message": entry.get("message"),
                "line": entry.get("line"),
            }, True
    return None, True


async def _poll_runtime_error(
    client, indicator_id: str, *, war_vorher: bool, sleep=None
) -> tuple[Optional[dict], float, bool]:
    """Wartet auf die Aenderung, die DIESER Aufruf ausgeloest haben kann, und
    gibt den Laufzeitfehler am Ende des Fensters zurueck
    (`(fehler, sekunden, gelesen)`).

    **Die Richtung haengt vom Ausgangszustand ab** -- ohne diese
    Unterscheidung ist die Messung wertlos, und das ist live aufgefallen
    (21.08.2026): Nach einem Aufruf, der die Studie gebrochen hatte, meldete
    der REPARIERENDE Aufruf denselben Fehler nach 0,001 s zurueck -- es war
    der alte, der noch anlag. Das Zuruecksetzen lief in Wahrheit sauber durch.
    Wer nur hinterher misst, kann "verursacht" nicht von "bestand schon"
    unterscheiden -- derselbe Fehlertyp, gegen den dieses Tool antritt.

    - `war_vorher=False`: gewartet wird auf das ERSCHEINEN eines Fehlers.
      Erscheint keiner, war der Aufruf unauffaellig.
    - `war_vorher=True`: gewartet wird auf sein VERSCHWINDEN -- der Aufruf
      kann die Reparatur sein. Bleibt er stehen, ist er kein Befund ueber
      diesen Aufruf, sondern ein fortbestehender Zustand.

    Der Poll bricht ab, sobald der erwartete Wechsel eingetreten ist -- im
    Schadensfall kostet er nur die gemessenen rund 0,7 s; das volle Fenster
    laeuft nur, wenn nichts passiert.
    """
    sleeper = sleep or asyncio.sleep
    start = time.monotonic()
    gelesen = False
    aktuell: Optional[dict] = None
    for _attempt in range(RUNTIME_POLL_ATTEMPTS):
        aktuell, konnte_lesen = await _read_runtime_error(client, indicator_id)
        if not konnte_lesen:
            break
        gelesen = True
        if war_vorher:
            if aktuell is None:
                break
        elif aktuell is not None:
            break
        await sleeper(RUNTIME_POLL_INTERVAL)
    return aktuell, round(time.monotonic() - start, 3), gelesen


async def _read_input_keys(client, indicator_id: str) -> tuple[bool, set, bool]:
    """Liest die SCHLUESSEL des Roh-Input-Objekts einer Studie -- der
    Wirkungsnachweis fuer `indicator_chart_set_inputs` (s. Moduldocstring).

    Rueckgabe `(gelesen, keys, is_pine)`. `gelesen` sagt, ob die Messung
    ueberhaupt zustande kam; nur dann tragen die beiden anderen Werte eine
    Aussage. Eine leere Menge aus einem gelungenen Lesezugriff heisst "das
    Objekt ist leer" -- und genau das ist der Schadensfall, nicht ein
    Lesefehler."""
    expression = render_js("chart_indicator_input_keys", STUDY_ID=safe_string(indicator_id))
    try:
        result = await client.evaluate(expression)
    except Exception:  # noqa: BLE001 -- nicht gemessen ist nicht "unveraendert"
        return False, set(), False
    if not result.get("ok"):
        return False, set(), False
    return True, set(result.get("keys", [])), bool(result.get("is_pine"))


def _parse_inputs(raw) -> tuple[Optional[dict], Optional[dict]]:
    """Nimmt einen JSON-String (CLI/MCP) oder ein bereits geparstes dict
    (direkte Python-Aufrufer/Tests) entgegen. Liefert bei Fehlschlag ein
    fertiges `build_result`-Ergebnis als zweites Tupel-Element."""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return None, build_result(
                False, "invalid_parameter", data={"detail": f"inputs ist kein gueltiges JSON: {exc}"}
            )
    elif isinstance(raw, dict):
        parsed = raw
    else:
        return None, build_result(
            False, "invalid_parameter", data={"detail": "inputs ist Pflicht (JSON-Objekt oder JSON-String)"}
        )
    if not isinstance(parsed, dict) or not parsed:
        return None, build_result(
            False, "invalid_parameter", data={"detail": "inputs muss ein nicht-leeres Objekt sein"}
        )
    return parsed, None


def _sanitize_inputs(overrides: dict) -> dict:
    """Wandelt jeden Wert einzeln durch den passenden Sanitizer: Zahlen
    durch `require_finite()` (NaN/Infinity abgewiesen), Strings/Bools bleiben
    unveraendert -- das abschliessende `json.dumps(..., ensure_ascii=True)`
    des gesamten Dicts uebernimmt fuer sie dieselbe Escaping-Garantie wie
    `safe_string()` fuer einen einzelnen String. Wirft `TypeError`/`ValueError`
    auf einen nicht unterstuetzten Typ bzw. eine unendliche/NaN-Zahl -- der
    Aufrufer wandelt das in `invalid_parameter` um, bevor irgendein
    Browserzugriff stattfindet."""
    sanitized: dict = {}
    for key, value in overrides.items():
        if isinstance(value, bool):
            sanitized[key] = value
        elif isinstance(value, (int, float)):
            sanitized[key] = require_finite(value)
        elif isinstance(value, str):
            sanitized[key] = value
        else:
            raise TypeError(f"Input '{key}': nicht unterstuetzter Typ {type(value).__name__}")
    return sanitized


@tool(
    # Umbenannt von `tv_indicator_set_inputs` -- das `chart`-Segment
    # sagt, dass der Indikator auf dem Chart gemeint ist und nicht ein Eintrag
    # im Katalog -- den durchsuchen die `tv_indicator_search_dialog_*`-Tools,
    # ohne den Chart anzufassen.
    name="tv_indicator_chart_set_inputs",
    description=(
        "Ändert Einstellungen einer Studie (Länge, Source, Periode, ...). "
        "Geprüft wird, ob es den Schlüssel gibt -- sonst steht er in "
        "unknown_inputs. NICHT geprüft wird, ob der WERT zulässig ist: "
        "welche Werte ein Auswahl-Input annimmt, steht nur im Quelltext des "
        "Skripts. Eine Pine-Studie kann dabei kaputtgehen. Verliert sie ihre "
        "technischen Felder (text, pineId, pineVersion), meldet das Tool "
        "study_inputs_lost -- sie ist dann nur durch Entfernen "
        "(tv_indicator_chart_remove_by_id) und erneutes "
        "tv_pine_compile_and_add_to_chart zu retten, mit neuer ID und "
        "Vorgabe-Eingaben. Nimmt sie den gesetzten Wert nicht an, meldet das "
        "Tool study_runtime_error -- das ist durch Zurücksetzen auf den "
        "vorherigen Wert reversibel. Einen unzulässigen Wert kann sie aber "
        "auch klaglos annehmen und still falsch weiterrechnen. Beides wird "
        "gemeldet, nicht verhindert."
    ),
    side_effects=(
        "ändert die Einstellungen einer Studie auf dem gemeinsamen "
        "Chart-Zustand; kann dabei eine Pine-Studie unbrauchbar machen -- "
        "Verlust des Quelltextes ist nur durch Neuauflegen zu beheben, ein "
        "unzulässiger Wert durch Zurücksetzen. Gemeldet, nicht verhindert"
    ),
    smoke=SmokeCall(params={"indicator_id": "9MwEkq", "inputs": "{}"}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicator_id, applied, "
        "unknown_inputs, confirmed, studies_unchanged, inputs_intact und "
        "runtime_error_seen samt runtime_checked_seconds. inputs_intact: "
        "false heißt UNGEPRUEFT, nicht beschädigt. runtime_error_seen: "
        "false heißt, im beobachteten Fenster wurde keiner GESEHEN -- kein "
        "Beweis für Fehlerfreiheit. Bei study_inputs_lost kommen "
        "lost_input_keys und is_pine dazu, bei study_runtime_error das Feld "
        "runtime_error (code/message/line)"
    ),
    params=(
        Param("indicator_id", str, required=True, description="Indikator-ID der Studie (aus chart_get_state)"),
        Param("inputs", str, required=True, description='JSON-Objekt als String, z. B. \'{"length": 21, "source": "close"}\''),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_chart_set_inputs(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    indicator_id = overrides.get("indicator_id")
    if not isinstance(indicator_id, str) or not indicator_id.strip():
        return build_result(False, "invalid_parameter", data={"detail": "indicator_id ist Pflicht (nicht-leerer str)"})
    indicator_id = indicator_id.strip()

    parsed, failure = _parse_inputs(overrides.get("inputs"))
    if failure is not None:
        # Deckt u. a. den Registry-Smoke-Aufruf (`inputs: "{}"`) ab:
        # ein leeres Objekt scheitert hier, VOR jedem Browserzugriff.
        return failure
    assert parsed is not None  # fuer Typpruefer -- failure waere sonst gesetzt

    try:
        sanitized = _sanitize_inputs(parsed)
    except (TypeError, ValueError) as exc:
        return build_result(False, "invalid_parameter", data={"detail": str(exc)})

    client, _config, client_failure = await resolve_chart_client(overrides, config=config)
    if client_failure is not None:
        return client_failure

    async with chart_lock():
        before_state = await read_chart_state(client)
        if not before_state.get("ok"):
            return build_result(False, "chart_state_unavailable", data={"detail": before_state.get("error", "")})
        before_ids = {s["id"] for s in before_state.get("studies", [])}
        if indicator_id not in before_ids:
            return build_result(False, "study_not_found", data={"indicator_id": indicator_id})

        # Befund vom 20.08.2026 (s. Moduldocstring): Schluesselmenge
        # des Roh-Input-Objekts VOR dem Setzen, damit sich hinterher belegen
        # laesst, dass die Studie noch vollstaendig ist. Ein misslungener
        # Lesezugriff ist hier kein Abbruchgrund -- er nimmt nur den Nachweis
        # weg, und das steht dann als Warnung im Ergebnis. Anders als beim
        # Speichern gibt es hier nichts zu ueberschreiben, was die Vorsicht
        # rechtfertigen wuerde.
        keys_read_before, keys_before, is_pine = await _read_input_keys(client, indicator_id)
        # Live aufgefallen 21.08.2026: auch der Laufzeit-Zustand
        # wird VORHER gelesen. Ohne ihn laesst sich hinterher nicht sagen, ob
        # ein Fehler von diesem Aufruf stammt oder schon anlag -- der
        # reparierende Aufruf meldete sonst den Fehler, den er gerade behebt.
        error_before, _ = await _read_runtime_error(client, indicator_id)

        expression = render_js(
            "chart_indicator_set_inputs",
            STUDY_ID=safe_string(indicator_id),
            INPUTS=json.dumps(sanitized, ensure_ascii=True),
        )
        result = await client.evaluate(expression)
        if not result.get("ok"):
            return build_result(
                False, result.get("reason", "set_inputs_failed"), data={"detail": result.get("error", ""), "indicator_id": indicator_id}
            )

        after_state = await read_chart_state(client)
        after_ids = {s["id"] for s in after_state.get("studies", [])} if after_state.get("ok") else set()

        keys_read_after, keys_after, _ = await _read_input_keys(client, indicator_id)
        # Verloren sind die Schluessel, die vorher da waren und jetzt fehlen --
        # bei einer Pine-Studie faellt darunter `text`, an dem haengt, ob sie
        # ueberhaupt noch rechnen kann.
        lost = sorted(keys_before - keys_after) if (keys_read_before and keys_read_after) else []

        if lost:
            return build_result(
                False,
                "study_inputs_lost",
                data={
                    "indicator_id": indicator_id,
                    "applied": result.get("applied", {}),
                    "unknown_inputs": result.get("unknown", []),
                    "confirmed": result.get("confirmed", {}),
                    "studies_unchanged": after_ids == before_ids,
                    "lost_input_keys": lost,
                    "is_pine": is_pine,
                },
                warnings=[
                    "Die Studie hat beim Setzen Felder ihres Roh-Input-Objekts VERLOREN: "
                    f"{', '.join(lost)}. Das Setzen selbst hat gegriffen (die Werte stehen in "
                    "'confirmed'), aber die Studie ist dadurch beschaedigt.",
                ]
                + (
                    [
                        "Bei einer Pine-Studie traegt 'text' den kompilierten Quelltext -- ohne ihn "
                        "meldet sie \"Can't parse pine\" und liefert keine Werte mehr. Reparatur nur "
                        "ueber tv_indicator_chart_remove_by_id und erneutes "
                        "tv_pine_compile_and_add_to_chart; die Studie bekommt dabei eine NEUE ID und "
                        "faellt auf die Vorgabe-Eingaben zurueck."
                    ]
                    if is_pine
                    else []
                ),
            )

        # Live-Messung 21.08.2026 (s. Kommentar an RUNTIME_POLL_INTERVAL):
        # Die Schluessel koennen vollstaendig sein und
        # die Studie trotzdem stehen -- ein Wert, den das Skript nicht annimmt,
        # reicht. Erst danach gepollt, nicht statt des Schluesselvergleichs:
        # es sind zwei verschiedene Schaeden mit zwei verschiedenen Rueckwegen.
        runtime_error, runtime_checked, runtime_read = await _poll_runtime_error(
            client, indicator_id, war_vorher=error_before is not None
        )

        if runtime_error is not None and error_before is None:
            return build_result(
                False,
                "study_runtime_error",
                data={
                    "indicator_id": indicator_id,
                    "applied": result.get("applied", {}),
                    "unknown_inputs": result.get("unknown", []),
                    "confirmed": result.get("confirmed", {}),
                    "studies_unchanged": after_ids == before_ids,
                    "inputs_intact": keys_read_before and keys_read_after,
                    "runtime_error": runtime_error,
                    "runtime_checked_seconds": runtime_checked,
                },
                warnings=[
                    "Die Studie meldet nach dem Setzen einen LAUFZEITFEHLER "
                    f"({runtime_error.get('message')!r}) und rechnet nicht mehr. Die Werte "
                    "wurden uebernommen (siehe 'confirmed') und alle Input-Felder sind "
                    "vorhanden -- der Schaden liegt am WERT, nicht an der Struktur: das "
                    "Skript nimmt ihn nicht an. Gemessen an einem Auswahl-Input, dem ein "
                    "Wert ausserhalb seiner Optionsliste zugewiesen wurde.",
                    "Rueckweg: denselben Input auf seinen vorherigen Wert zuruecksetzen -- "
                    "der Fehler verschwindet dann wieder (gemessen). Die gueltigen Werte "
                    "stehen im Quelltext des Skripts, nicht in der Input-Liste; "
                    "tv_indicator_chart_get_inputs zeigt nur den aktuellen Wert und seinen Typ.",
                ],
                side_effects=["inputs_geaendert"],
            )

        if runtime_error is not None:
            # Der Fehler lag schon vor dem Aufruf an und steht immer noch --
            # das ist kein Befund UEBER diesen Aufruf. Trotzdem ok:false: die
            # Studie rechnet nicht, und wer darauf aufbaut, soll es wissen.
            return build_result(
                False,
                "study_runtime_error_persists",
                data={
                    "indicator_id": indicator_id,
                    "applied": result.get("applied", {}),
                    "unknown_inputs": result.get("unknown", []),
                    "confirmed": result.get("confirmed", {}),
                    "studies_unchanged": after_ids == before_ids,
                    "inputs_intact": keys_read_before and keys_read_after,
                    "runtime_error": runtime_error,
                    "runtime_error_preexisting": True,
                    "runtime_checked_seconds": runtime_checked,
                },
                warnings=[
                    "Die Studie meldete schon VOR diesem Aufruf einen Laufzeitfehler "
                    f"({runtime_error.get('message')!r}) und meldet ihn weiterhin. Die Werte "
                    "dieses Aufrufs wurden uebernommen (siehe 'confirmed') -- der Fehler "
                    "stammt nicht von ihm, ist durch ihn aber auch nicht behoben.",
                ],
                side_effects=["inputs_geaendert"],
            )

        warnings = []
        if error_before is not None:
            warnings.append(
                "Die Studie meldete VOR diesem Aufruf einen Laufzeitfehler "
                f"({error_before.get('message')!r}); nach dem Setzen ist er verschwunden -- "
                "dieser Aufruf hat sie also wieder zum Rechnen gebracht."
            )
        if not runtime_read:
            warnings.append(
                "Ob die Studie nach dem Setzen noch rechnet, konnte NICHT geprueft werden "
                "(Laufzeit-Status nicht lesbar) -- runtime_error_seen steht deshalb auf null, "
                "nicht auf false."
            )
        if not (keys_read_before and keys_read_after):
            warnings.append(
                "Ob die Studie nach dem Setzen noch vollstaendig ist, konnte NICHT geprueft werden "
                "(Roh-Input-Objekt vor oder nach dem Setzen nicht lesbar). Die gesetzten Werte "
                "stehen in 'confirmed'; bei einer Pine-Studie im Zweifel "
                "tv_pine_get_runtime_errors nachschlagen."
            )

        return build_result(
            True,
            "ok",
            data={
                "indicator_id": indicator_id,
                "applied": result.get("applied", {}),
                "unknown_inputs": result.get("unknown", []),
                "confirmed": result.get("confirmed", {}),
                "studies_unchanged": after_ids == before_ids,
                "inputs_intact": keys_read_before and keys_read_after,
                # Heisst, was es ist: in diesem Fenster wurde keiner GESEHEN.
                # Ein Laufzeitfehler entsteht, waehrend TradingView rechnet --
                # "noch nicht erschienen" und "gibt es nicht" sehen im Moment
                # der Abfrage gleich aus.
                "runtime_error_seen": False if runtime_read else None,
                "runtime_checked_seconds": runtime_checked,
            },
            warnings=warnings,
            side_effects=["inputs_geaendert"],
        )


@tool(
    # In zwei Schritten umbenannt.
    # Zuerst `tv_indicator_toggle_visibility` -> `..._set_visibility`: das Tool
    # SETZT die Sichtbarkeit auf den übergebenen Wert (Pflichtparameter
    # `visible`), es schaltet nichts um; der Aufruf ist wiederholbar. Danach das
    # `chart`-Segment wie in der übrigen Gruppe -- der Indikator liegt auf dem
    # Chart, gemeint ist kein Katalogeintrag.
    name="tv_indicator_chart_set_visibility",
    description=(
        "Setzt die Sichtbarkeit einer Studie auf den übergebenen Wert "
        "(visible true/false) -- Voraussetzung für die Datentools, da eine "
        "ausgeblendete Studie leere Werte liefert. Es wird gesetzt, nicht "
        "umgeschaltet: derselbe Aufruf zweimal führt zum selben Zustand. "
        "Verifiziert per chart_get_state vor/nach dem Setzen."
    ),
    side_effects="ändert die Sichtbarkeit einer Studie auf dem gemeinsamen Chart-Zustand",
    smoke=SmokeCall(params={"indicator_id": "9MwEkq", "visible": True}),
    returns="Kontrakt-Ergebnis; data trägt indicator_id, before, after",
    params=(
        Param("indicator_id", str, required=True, description="Indikator-ID der Studie (aus chart_get_state)"),
        Param("visible", bool, required=True, description="true zum Einblenden, false zum Ausblenden"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
)
async def indicator_chart_set_visibility(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    indicator_id = overrides.get("indicator_id")
    if not isinstance(indicator_id, str) or not indicator_id.strip():
        return build_result(False, "invalid_parameter", data={"detail": "indicator_id ist Pflicht (nicht-leerer str)"})
    indicator_id = indicator_id.strip()
    visible = overrides.get("visible")
    if not isinstance(visible, bool):
        return build_result(False, "invalid_parameter", data={"detail": "visible ist Pflicht (bool)"})

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    async with chart_lock():
        before_state = await read_chart_state(client)
        if not before_state.get("ok"):
            return build_result(False, "chart_state_unavailable", data={"detail": before_state.get("error", "")})
        before_ids = {s["id"] for s in before_state.get("studies", [])}
        if indicator_id not in before_ids:
            return build_result(False, "study_not_found", data={"indicator_id": indicator_id})

        expression = render_js(
            "chart_indicator_set_visible",
            STUDY_ID=safe_string(indicator_id),
            VISIBLE="true" if visible else "false",
        )
        result = await client.evaluate(expression)
        if not result.get("ok"):
            return build_result(
                False, result.get("reason", "toggle_failed"), data={"detail": result.get("error", ""), "indicator_id": indicator_id}
            )

        after_state = await read_chart_state(client)
        after_visible = None
        if after_state.get("ok"):
            after_visible = next(
                (s["visible"] for s in after_state.get("studies", []) if s["id"] == indicator_id), None
            )

        if after_visible != visible:
            return build_result(
                False,
                "visibility_not_applied",
                data={"indicator_id": indicator_id, "requested": visible, "actual": after_visible},
            )

        return build_result(
            True,
            "ok",
            data={"indicator_id": indicator_id, "before": result.get("before"), "after": after_visible},
            side_effects=["sichtbarkeit_geaendert"],
        )
