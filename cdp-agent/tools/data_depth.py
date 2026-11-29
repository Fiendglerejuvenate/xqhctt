# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`data_get_market_depth`: Order Book / Markttiefe.

Reines DOM-Scraping mit Heuristik -- das einzige Datentool ohne interne
Objekt-API (`data.js:452-494`). Kein Chart-Lock: das Tool aendert weder
Symbol noch Aufloesung noch Sichtbereich, es versucht hoechstens, ein
bereits vorhandenes Panel zu oeffnen (das Chart-Lock betrifft den
Chart-*Zustand*, nicht jedes UI-Panel).

Scheitert ein Symbol ohne Markttiefe (kein verbundener Broker mit
Level-2-Daten) vorbildlich mit `ok:false` und einem verwertbaren Grund --
keine Ausnahme, kein leerer Erfolg.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import load_js

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .registry import Param, SmokeCall, tool

DEPTH_EXPRESSION = load_js("chart_depth_get")

# Feldauswahl. `bids`/
# `asks` sind das Fachdatum. `open_attempted` beschreibt den Vorgang (ob das
# Tool versucht hat, das DOM-Panel zu oeffnen) -- Diagnose, nur auf
# Anforderung.
MARKET_DEPTH_FIELDS = FieldSpec(
    fields=(
        Field("bids", standard=True),
        Field("asks", standard=True),
        Field("open_attempted", kind=DIAGNOSTIC),
    ),
)


@tool(
    name="tv_data_get_market_depth",
    description=(
        "Liefert den Anzeigetext der Markttiefe (Order Book, Bid/Ask) des "
        "aktuellen Chart-Symbols -- lokalisiert und nicht als Zahl, wer damit "
        "rechnet, rechnet falsch (Locale-Falle). Per DOM-Scraping gelesen -- "
        "das einzige Datentool ohne interne Objekt-API, Preis/Größe stehen "
        "deshalb in '*_display'-Feldern. Meldet ok:false mit "
        "'no_depth_data', wenn für das aktuelle Symbol/Konto keine "
        "Markttiefe verfügbar ist (kein verbundener Broker mit "
        "Level-2-Daten) -- das ist kein Fehler, sondern der Normalfall bei "
        "vielen Symbolen. Liefert ohne weitere Angabe bids und asks; "
        "open_attempted (Diagnose: ob das Tool versucht hat, das DOM-Panel zu "
        "öffnen) kommt nur auf Anforderung (fields, z. B. "
        "['+open_attempted'] oder ['+diagnose'])."
    ),
    side_effects=(
        "versucht, das DOM-Panel über die Panel-Leiste zu öffnen -- ob das "
        "tatsächlich ein Panel geoeffnet hat, steht in data.open_attempted "
        "(reiner Versuch) plus dem Ergebnis selbst (Zeilen vorhanden = offen)"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt bids, asks (je price_display/size_display), "
        "open_attempted. Standard-Set: bids, asks. Diagnosefeld (nur auf "
        "Anforderung): open_attempted"
    ),
    params=(
        Param("browser", str, description="Schlüssel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
        Param("profile", str, description="Verzeichnis des Automationsprofils"),
        Param("port", str, description="Debug-Port des Browsers"),
    ),
    fields=MARKET_DEPTH_FIELDS,
)
async def data_get_market_depth(overrides: Optional[dict] = None, *, config=None) -> dict:
    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    result = await client.evaluate(DEPTH_EXPRESSION)
    if not result.get("ok"):
        return build_result(
            False,
            result.get("reason", "depth_unavailable"),
            data={"detail": result.get("error", ""), "open_attempted": result.get("open_attempted", False)},
        )

    return build_result(
        True,
        "ok",
        data={
            "bids": result.get("bids", []),
            "asks": result.get("asks", []),
            "open_attempted": result.get("open_attempted", False),
        },
    )
