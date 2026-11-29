"""`tv_ui_capture_screenshot` -- ein Bild der laufenden Chartseite.

Anlass (22.08.2026): ein fremdes Skript sollte im Editor
geoeffnet werden. Statt hinzusehen wurde drei Aufrufe lang sondiert
(verschluesselter Input-Blob, `script_not_found`, leere `data-name`-Suche)
und daraus faelschlich geschlossen, der Quelltext sei nicht lesbar. Ein
Screenshot haette die Frage in einem Zug beantwortet: in der Legendenzeile
sitzt ein `{}`-Icon. Die Suite steuert eine SICHTBARE Seite -- ein Werkzeug,
das sie zeigt, ist Grundausstattung, nicht Komfort.

**CDP-Weg:** `Page.captureScreenshot` ueber den bestehenden Chart-Client
(gemessen 22.08.2026: PNG, 147 KB, Viewport 1920 breit, Device-Pixel-Ratio 1,
Koordinaten deckungsgleich mit `getBoundingClientRect()`). Braucht keine
zusaetzliche CDP-Domain und fasst den Chart-Zustand nicht an -- kein
Chart-Lock, wie bei `ui_panel_state.py` ("kein Panel und kein Chart-Zustand
wird beruehrt").

**Rueckgabeweg ist ausschliesslich die Datei.** Kein Base64 im `data`-Feld --
das waeren je nach Bildgroesse Hunderttausende Zeichen im Kontextfenster. Der
Ablageort folgt demselben Muster wie `tools/dev.py` (`TV_TODO_PATH`):
`out_file` (absoluter Pfad) schlaegt alles; sonst das
Verzeichnis aus `TV_SCREENSHOT_DIR` (`config.resolve_project_file()`,
Eintrag `screenshot_dir`). Fehlt beides, meldet das Tool `nicht_eingerichtet`
und nennt die Variable -- kein OS-Temp, kein projektrelativer Ersatzwert,
kein stiller Default (bewusste Entscheidung). Bei
`TV_SCREENSHOT_DIR` erzeugt das Tool selbst einen Dateinamen mit Zeitstempel
(Mikrosekunden-Aufloesung, kollisionssicher genug fuer diesen Anwendungsfall).

**Ausschnitt:** ganze sichtbare Seite (Vorgabe) oder ein einzelnes Element
ueber `selector` (CSS, bevorzugt `data-name`). Der Selektor wird VOR dem
Screenshot-Aufruf gemessen (`cdp/js/ui_capture_screenshot_element_rect.js`,
`getBoundingClientRect()`) und als `clip` an `Page.captureScreenshot`
uebergeben. Kein Treffer -> `ok:false` mit `selector_not_found`, **es wird
keine Datei geschrieben** -- dieselbe Reihenfolge wie bei `ui_click.py`: erst
messen, dann erst die Wirkung.

**Ein leeres `data`-Feld der CDP-Antwort ist ein Fehlschlag, keine leere
Datei.** `Page.captureScreenshot` liefert das Bild base64-kodiert in
`result.data` -- fehlt oder ist das leer, bricht das Tool VOR dem Schreiben
ab (`leere_antwort`). Eine 0-Byte-Datei waere ein stiller, falscher Erfolg.

Die Bildmasse (`width`/`height`) kommen aus dem PNG selbst (`IHDR`-Chunk,
Bytes 16..24), nicht aus dem angefragten `clip` -- Chrome liefert bei
Device-Pixel-Ratio != 1 ein Bild mit anderen Pixelmassen als angefragt, die
zurueckgelesenen Masse sind die einzig gemessene Wahrheit.
"""

from __future__ import annotations

import base64
import binascii
import struct
from datetime import datetime
from pathlib import Path
from typing import Optional

from cdp.js_loader import render_js
from cdp.sanitize import safe_string
from config import ConfigError, resolve_project_file

from .chart_common import resolve_chart_client
from .contract import build_result
from .registry import Param, SmokeCall, tool

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

# PNG-Signatur (8 Byte) + Laenge(4) + Chunk-Typ "IHDR"(4) -- danach folgen
# vier Byte Breite, vier Byte Hoehe, beide big-endian (PNG-Spezifikation).
_PNG_IHDR_OFFSET = 16


def _png_dimensions(rohbytes: bytes) -> Optional[tuple[int, int]]:
    """Liest Breite/Hoehe direkt aus dem PNG-Header -- kein Bildpaket noetig."""
    if len(rohbytes) < _PNG_IHDR_OFFSET + 8 or not rohbytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    breite, hoehe = struct.unpack(">II", rohbytes[_PNG_IHDR_OFFSET:_PNG_IHDR_OFFSET + 8])
    return breite, hoehe


def _zeitstempel_dateiname() -> str:
    """Kollisionsarmer Dateiname fuer `TV_SCREENSHOT_DIR` -- Mikrosekunden,
    weil zwei Aufrufe kurz hintereinander sonst dieselbe Sekunde treffen."""
    return f"tv_screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.png"


@tool(
    name="tv_ui_capture_screenshot",
    description=(
        "Macht ein Bild der laufenden Chartseite -- ganze sichtbare Seite "
        "(Vorgabe) oder ein einzelnes Element über selector (CSS, bevorzugt "
        "data-name). GRENZE, wann dieses Tool die erste Handlung ist: bei "
        "'geht das überhaupt' oder 'wo ist das' -- statt aus mehreren "
        "API-Antworten auf die Oberfläche zu schließen, hinsehen. "
        "RUECKGABEWEG IST AUSSCHLIESSLICH DIE DATEI, kein Base64 im "
        "data-Feld. Ablageort: out_file (absoluter Pfad) schlägt alles; "
        "sonst das Verzeichnis aus der Umgebungsvariable TV_SCREENSHOT_DIR "
        "(dort erzeugt das Tool selbst einen Dateinamen mit Zeitstempel). "
        "Fehlt beides, ok:false mit status nicht_eingerichtet -- kein "
        "OS-Temp, kein projektrelativer Ersatzwert. Ein selector ohne "
        "Treffer liefert ok:false mit status selector_not_found, es wird "
        "KEINE Datei geschrieben. Berührt den Chart-Zustand nicht (kein "
        "Symbol-, Auflösungs- oder Study-Wechsel, kein Chart-Lock)."
    ),
    side_effects=(
        "keine -- reiner Lesezugriff auf die dargestellte Seite, Chart-Zustand "
        "bleibt unverändert. Einzige Wirkung außerhalb der Antwort: die "
        "geschriebene Bilddatei"
    ),
    smoke=SmokeCall(params={"selector": '[data-name="tv-mcp-smoke-nicht-vorhanden"]'}),
    returns=(
        "Kontrakt-Ergebnis; data trägt out_file (geschriebener Pfad), width, "
        "height (aus dem PNG-Header), byte_size und selector (null bei "
        "ganzer Seite). Scheitert der Selektor: ok:false mit "
        "selector_not_found, keine Datei. Fehlt der Ablageort: ok:false mit "
        "nicht_eingerichtet. Liefert die CDP-Antwort kein data-Feld: "
        "ok:false mit leere_antwort, ebenfalls keine Datei"
    ),
    params=(
        Param(
            "out_file",
            str,
            description=(
                "Absoluter Pfad der Zieldatei (Windows-nativ, z. B. "
                "D:\\...\\bild.png) -- schlägt TV_SCREENSHOT_DIR"
            ),
        ),
        Param(
            "selector",
            str,
            description='CSS-Selektor für einen Ausschnitt, bevorzugt [data-name="..."]; ohne Angabe die ganze Seite',
        ),
        *_BROWSER_PARAMS,
    ),
)
async def ui_capture_screenshot(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}

    out_file = overrides.get("out_file")
    if out_file is not None and (not isinstance(out_file, str) or not out_file.strip()):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "out_file muss ein nicht-leerer str sein (absoluter Pfad)"},
        )
    out_file = out_file.strip() if isinstance(out_file, str) else None

    selector = overrides.get("selector")
    if selector is not None and (not isinstance(selector, str) or not selector.strip()):
        return build_result(
            False,
            "invalid_parameter",
            data={"detail": "selector muss ein nicht-leerer CSS-Selektor sein"},
        )
    selector = selector.strip() if isinstance(selector, str) else None

    # Ablageort VOR jedem Chart-Zugriff bestimmen -- eine fehlende
    # Einrichtung faellt so auf, bevor ueberhaupt ein Browser bemueht wird.
    if out_file is not None:
        ziel_pfad = Path(out_file)
    else:
        try:
            verzeichnis = resolve_project_file("screenshot_dir")
        except ConfigError as fehler:
            return build_result(False, "nicht_eingerichtet", data={"grund": str(fehler)})
        ziel_pfad = verzeichnis / _zeitstempel_dateiname()

    client, _config, failure = await resolve_chart_client(overrides, config=config)
    if failure is not None:
        return failure

    clip = None
    if selector is not None:
        probe = await client.evaluate(
            render_js("ui_capture_screenshot_element_rect", SELECTOR=safe_string(selector))
        )
        if not probe.get("ok"):
            return build_result(
                False,
                probe.get("reason", "selector_not_found"),
                data={"selector": selector, "detail": probe.get("error", "")},
            )
        rect = probe["rect"]
        clip = {
            "x": rect["left"],
            "y": rect["top"],
            "width": rect["width"],
            "height": rect["height"],
            "scale": 1,
        }

    params = {"format": "png"}
    if clip is not None:
        params["clip"] = clip
    antwort = await client.call("Page.captureScreenshot", params)

    kodiert = antwort.get("data")
    if not kodiert:
        return build_result(
            False,
            "leere_antwort",
            data={"detail": "Page.captureScreenshot lieferte kein data-Feld"},
        )

    try:
        rohbytes = base64.b64decode(kodiert)
    except (binascii.Error, ValueError) as fehler:
        return build_result(False, "dekodierung_fehlgeschlagen", data={"detail": str(fehler)})

    if not rohbytes:
        return build_result(
            False,
            "leere_antwort",
            data={"detail": "dekodiertes Bild ist leer"},
        )

    try:
        ziel_pfad.parent.mkdir(parents=True, exist_ok=True)
        with open(ziel_pfad, "wb") as handle:
            handle.write(rohbytes)
    except OSError as fehler:
        return build_result(
            False,
            "schreiben_fehlgeschlagen",
            data={"grund": str(fehler), "ziel": str(ziel_pfad)},
        )

    masse = _png_dimensions(rohbytes)
    breite, hoehe = masse if masse is not None else (None, None)

    return build_result(
        True,
        "ok",
        data={
            "out_file": str(ziel_pfad),
            "width": breite,
            "height": hoehe,
            "byte_size": len(rohbytes),
            "selector": selector,
        },
    )
