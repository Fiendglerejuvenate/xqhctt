# free signals: https://194-242-56-10.sslip.io/m/gh
"""`data_get_indicator_values`, `indicator_chart_get_inputs`.

Beide lesen ueber `model().model().dataSources()` (Roh-Objekte), kein
Chart-Lock noetig (reine Lesezugriffe). Zwei Fallen, die dieser Baustein
sicherstellt:

- **Locale-Falle** (Hauptbugquelle des Vorgaengers): `data_get_indicator_values`
  liest `study.plots()._items` -- echte, locale-freie Floats -- statt dem
  Fadenkreuz durchs gerenderte Data-Window zu folgen. Ausgeblendete Studies
  (`visible:false`) liefern eine leere `plots()`-Map (gemessen); das wird als
  `values: null` mit `visible: false` vermerkt, nie als leere Erfolgsliste
  behauptet.
- **Blob-Filter**: `study.inputs()` liefert je nach Skript-Typ rohe
  Werte direkt oder gewrappte `{v, f, t}`-Objekte (gemessen 22.07.2026,
  live: ein Pine-v5-Skript liefert `{"text": "<lange Zeichenkette>"}` direkt,
  eine Strategie liefert `{"in_5": {"v": 7, "f": true, "t": "integer"}, ...}`).
  `_filter_blob_strings()` laeuft generisch ueber JEDEN String > 500 Zeichen,
  unabhaengig vom Feldnamen -- nicht nur den bekannten `text`-Blob.

  Der Filter **verwirft** den Wert, er kuerzt ihn nicht. Damit ein langer,
  aber legitimer String trotzdem lesbar ist, hat `indicator_chart_get_inputs` den
  Schalter `raw_blobs` -- Vorgabe bleibt gefiltert, weil die uebliche Antwort
  sonst Kilobytes traegt. **Nur `indicator_chart_get_inputs` filtert**;
  `data_get_indicator_values` liest Plot-Werte (Floats) und ruft
  `_filter_blob_strings()` gar nicht auf -- dort gibt es entsprechend auch
  nichts zu schalten.

**Was im `text`-Feld steht -- gemessen 30.07.2026, nicht mehr vermutet.** Es
ist NICHT der Pine-Quelltext. An einem live auf das Testlayout gehaengten
Pine-Skript gegengehalten: der Editor-Quelltext war 1372 Zeichen lang, das
`text`-Feld derselben Study 838 -- und die beiden sind nicht gleich. Der
Inhalt ist eine undurchsichtige, base64-artige Zeichenkette mit einem
vorangestellten, durch `_` getrennten Kopf
(`bmI9Ks46_WhAsULCU631IvbrfU30mWw==_7uue...`), also ein von TradingView
kodiertes Transport-/Erkennungs-Artefakt des kompilierten Skripts, kein
lesbarer Text. Fuer den Nutzer ist daran nichts abzulesen -- die Filterung
als Vorgabe ist damit nachtraeglich begruendet, nicht nur uebernommen. Die
Schwelle von 500 Zeichen bleibt davon unberuehrt: sie ist weiterhin eine aus
dem Vorgaenger uebernommene Zahl ohne eigene Messung.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeCall, tool

# Altcode-Schwelle uebernommen (`data.js:200-205`): jeder String-Input
# ueber dieser Laenge gilt als Blob und wird gefiltert.
BLOB_THRESHOLD_CHARS = 500

# Feldauswahl. Alle
# Felder sind Fachdatum -- keines beschreibt den Vorgang, sondern den
# gemessenen Indikator-Zustand. `plot_ids` sind technische Kennungen, die
# neben `plot_titles` (Klartext) doppelt stehen, deshalb nur auf Anforderung.
# `visible` bleibt im Standard-Set (Korrektur 20.08.2026):
# ohne das Feld ist eine leere Werteliste einer ausgeblendeten Study nicht von
# einem Fehler zu unterscheiden. `count` fehlte in der urspruenglichen
# Aufstellung und wurde beim Bau ergaenzt -- ohne
# eigenen Field-Eintrag wuerde apply_selection() das Feld in jeder gefilterten
# Antwort stillschweigend verschlucken.
INDICATOR_VALUES_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True, in_list="indicators"),
        Field("description", standard=True, in_list="indicators"),
        Field("visible", standard=True, in_list="indicators"),
        Field("bar_time", standard=True, in_list="indicators"),
        Field("plot_ids", in_list="indicators"),
        Field("plot_titles", standard=True, in_list="indicators"),
        Field("values", standard=True, in_list="indicators"),
        Field("count", standard=True),
    ),
)


# Feldauswahl.
# `blobs_filtered` beschreibt, WIE der Wert zustande kam (ob gefiltert wurde),
# nicht den Indikator selbst -- ein Diagnosefeld. Die uebrigen vier Felder
# sind Fachdatum und bleiben Standard.
INDICATOR_INPUTS_FIELDS = FieldSpec(
    fields=(
        Field("indicator_id", standard=True),
        Field("description", standard=True),
        Field("visible", standard=True),
        Field("inputs", standard=True),
        Field("blobs_filtered", kind=DIAGNOSTIC),
    ),
)


def _filter_blob_strings(value):
    """Ersetzt rekursiv jeden String > `BLOB_THRESHOLD_CHARS` durch einen
    Platzhalter -- deckt sowohl rohe Werte (`{"text": "..."}`) als auch
    gewrappte `{v, f, t}`-Objekte ab, ohne den Feldnamen zu kennen."""
    if isinstance(value, str):
        if len(value) > BLOB_THRESHOLD_CHARS:
            return {"_filtered": True, "length": len(value)}
        return value
    if isinstance(value, dict):
        return {key: _filter_blob_strings(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [_filter_blob_strings(item) for item in value]
    return value


def _with_indicator_id(entry: dict) -> dict:
    """Ersetzt den rohen JS-Feldnamen `study_id` (aus `chart_study_values_get.js`)
    durch das eigene `indicator_id` -- reine Namensuebersetzung an der
    Python-Grenze, alle anderen Felder bleiben unveraendert."""
    renamed = dict(entry)
    renamed["indicator_id"] = renamed.pop("study_id", None)
    return renamed


@tool(
    name="tv_data_get_indicator_values",
    description=(
        "Liest aktuelle Zahlenwerte aller sichtbaren Indikatoren aus den "
        "Roh-Objekten (echte Floats, locale-frei) -- letzter geladener Bar, "
        "nicht das Fadenkreuz. Ausgeblendete Studies liefern 'visible: false' "
        "und 'values: null' statt einer leeren Erfolgsliste. Optional auf "
        "einen Indikator per 'indicator_id' einschränken (Indikator-ID aus "
        "chart_get_state). Liefert ohne weitere Angabe je Indikator "
        "indicator_id, description, visible, bar_time, plot_titles, values "
        "sowie count; plot_ids kommt nur auf Anforderung (fields, z. B. "
        "['+plot_ids'] oder ['alles']) -- technische Kennungen, die neben "
        "plot_titles doppelt stehen."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicators (indicator_id/visible/description/"
        "bar_time/plot_ids/plot_titles/values) und count. Standard-Set je Indikator: "
        "indicator_id, description, visible, bar_time, plot_titles, values -- dazu "
        "count. Nur auf Anforderung: plot_ids. Diagnosefelder hat dieses Tool keine. "
        "bar_time ist der Zeitstempel des Bars in UNIX-SEKUNDEN; plot_ids sind "
        "technische Kennungen (plot_0, plot_1, ...), plot_titles nennt dazu den "
        "Klartextnamen aus TradingViews Studien-Metadaten ('RSI', 'RSI-based MA', "
        "...) -- gleiche Reihenfolge und Länge wie plot_ids und values, also über "
        "den Index zuzuordnen. null steht dort, wo der Plot keinen eigenen Namen "
        "führt (Färbe-Plots vom Typ colorer)"
    ),
    params=(
        Param("indicator_id", str, description="Optionale Indikator-ID -- ohne Angabe alle sichtbaren Studies"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=INDICATOR_VALUES_FIELDS,
)
async def data_get_indicator_values(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    indicator_id = overrides.get("indicator_id")
    if indicator_id is not None and (not isinstance(indicator_id, str) or not indicator_id.strip()):
        return build_result(False, "invalid_parameter", data={"detail": "indicator_id muss, wenn angegeben, ein nicht-leerer str sein"})
    indicator_id = indicator_id.strip() if indicator_id else None

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    filter_literal = safe_string(indicator_id) if indicator_id else "null"
    expression = render_js("chart_study_values_get", STUDY_ID=filter_literal)
    result = await client.evaluate(expression)
    if not result.get("ok"):
        return build_result(False, result.get("reason", "study_values_unavailable"), data={"detail": result.get("error", "")})

    studies = result.get("studies", [])
    if indicator_id and not studies:
        return build_result(False, "study_not_found", data={"indicator_id": indicator_id})

    indicators = [_with_indicator_id(s) for s in studies]
    return build_result(True, "ok", data={"indicators": indicators, "count": len(indicators)})


def _resolve_target_study(overrides: dict) -> tuple[Optional[str], Optional[dict]]:
    """Validiert `indicator_id` -- reine Parameterpruefung, kein Browserzugriff."""
    indicator_id = overrides.get("indicator_id")
    if indicator_id is None:
        return None, None
    if not isinstance(indicator_id, str) or not indicator_id.strip():
        return None, build_result(False, "invalid_parameter", data={"detail": "indicator_id muss ein nicht-leerer str sein"})
    return indicator_id.strip(), None


@tool(
    name="tv_indicator_chart_get_inputs",
    description=(
        "Liest Einstellungen/Inputs einer Studie über die Roh-Objekt-API. "
        "Ohne 'indicator_id' wird automatisch die einzige aktuell sichtbare "
        "Study gewählt; sind mehrere oder keine sichtbar, meldet das Tool "
        "'ambiguous_study' bzw. 'no_visible_study' und verlangt eine explizite "
        "indicator_id (Indikator-ID aus chart_get_state). Liefert 'name' nie "
        "(Sweep-Befund) -- 'description' ist der Identifikator. Jeder "
        "String-Input über 500 Zeichen wird generisch gefiltert "
        "(Blob-Filter), nicht nur der bekannte 'text'-Blob -- statt des Werts "
        "steht dann {'_filtered': true, 'length': N} in der Antwort. Mit "
        "'raw_blobs': true kommt der vollständige, ungekürzte Wert zurück; "
        "das kann die Antwort um Kilobytes verlängern und ist deshalb nicht "
        "die Vorgabe. Liefert ohne weitere Angabe indicator_id, description, "
        "visible, inputs; blobs_filtered (ob gefiltert wurde) kommt nur auf "
        "Anforderung (fields, z. B. ['+diagnose'] oder ['alles']) -- es "
        "beschreibt den Lesevorgang, nicht die Einstellungen selbst."
    ),
    side_effects="keine (reiner Lesezugriff; stellt über tv_system_ensure_chart_session_ready höchstens Browser/Chartseite her)",
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt indicator_id, description, visible, "
        "inputs, blobs_filtered (ob gefiltert wurde). Standard-Set: "
        "indicator_id, description, visible, inputs. Diagnosefeld: "
        "blobs_filtered"
    ),
    params=(
        Param("indicator_id", str, description="Indikator-ID (aus chart_get_state) -- ohne Angabe Auto-Auswahl bei genau einer sichtbaren Study"),
        Param("raw_blobs", bool, default=False, description="String-Inputs über 500 Zeichen ungefiltert ausgeben statt sie durch einen Platzhalter zu ersetzen"),
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=INDICATOR_INPUTS_FIELDS,
)
async def indicator_chart_get_inputs(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    indicator_id, param_failure = _resolve_target_study(overrides)
    if param_failure is not None:
        return param_failure
    raw_blobs = bool(overrides.get("raw_blobs"))

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    if indicator_id is None:
        # Auto-Auswahl: genau eine sichtbare Study -- sonst explizit nachfragen
        # statt eine der mehreren zu erraten.
        overview_expression = render_js("chart_study_values_get", STUDY_ID="null")
        overview = await client.evaluate(overview_expression)
        if not overview.get("ok"):
            return build_result(False, overview.get("reason", "study_values_unavailable"), data={"detail": overview.get("error", "")})
        visible = [s for s in overview.get("studies", []) if s.get("visible") is True]
        if not visible:
            return build_result(False, "no_visible_study", data={"detail": "keine sichtbare Study -- indicator_id explizit angeben"})
        if len(visible) > 1:
            return build_result(
                False,
                "ambiguous_study",
                data={"visible_indicator_ids": [s["study_id"] for s in visible], "detail": "mehrere sichtbare Studies -- indicator_id explizit angeben"},
            )
        indicator_id = visible[0]["study_id"]

    expression = render_js("chart_indicator_get", STUDY_ID=safe_string(indicator_id))
    result = await client.evaluate(expression)
    if not result.get("ok"):
        return build_result(False, result.get("reason", "indicator_unavailable"), data={"detail": result.get("error", ""), "indicator_id": indicator_id})

    raw_inputs = result.get("inputs") or {}
    # `raw_blobs` schaltet den Filter ganz ab, nicht einzelne Felder --
    # der Filter kennt die Feldnamen bewusst nicht (s. Modulkopf).
    inputs = raw_inputs if raw_blobs else _filter_blob_strings(raw_inputs)

    return build_result(
        True,
        "ok",
        data={
            "indicator_id": result.get("study_id"),
            "description": result.get("description"),
            "visible": result.get("visible"),
            "inputs": inputs,
            "blobs_filtered": not raw_blobs,
        },
    )
