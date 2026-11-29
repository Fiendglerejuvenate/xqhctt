# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Gemessene Legenden-Struktur fuer den Anker des Quellcode-Icons.

Die Werte stammen aus einer echten Messung am 22.08.2026 auf dem Testlayout
(vier Legendenzeilen gleichzeitig: eingebautes `Volume`, eigene Test-Strategie,
quelloffenes Fremdskript `Fair Value Gap [LuxAlgo]`,
geschuetztes Fremdskript `Squeeze Momentum Indicator`). Der Vektorpfad ist
der ECHTE, nicht nachgebaut -- seine Kurzsignatur MUSS die Konstante
`pine_legend_anchor.SOURCE_ICON_SIGNATURE` ergeben, gegen die das Werkzeug
live sucht. Ohne diesen Waechter pruefen alle uebrigen Tests an einem
Phantom vorbei, sobald sich die Konstante aendert.

Die Nachbarn der Zeile sind vollstaendig abgebildet, mit ihren gemessenen
Rechtecken -- gerade "Entfernen" 28 px daneben ist der Grund, warum es
diesen Anker gibt. Eine Fixture nur aus Treffern wuerde ihn nie zeigen.
"""

from __future__ import annotations

from typing import Optional

# Der `{}`-Vektorpfad, an allen vier Zeilen identisch gemessen.
SOURCE_ICON_PATH = (
    "M7 14H5.5A1.5 1.5 0 0 1 4 12.5v-1A2.9 2.9 0 0 0 2.66 9l.18-.13A2.9 2.9 0 0 0 4 6.5V5.5C4 4.67 "
    "4.67 4 5.5 4H7V3H5.5A2.5 2.5 0 0 0 3 5.5V6.5a1.9 1.9 0 0 1-.77 1.58c-.42.32-.84.43-.85.44C1.3 "
    "8.54 1 8.65 1 9s.3.46.38.48c0 0 .43.12.85.44.4.3.77.8.77 1.58v1A2.5 2.5 0 0 0 5.5 15H7v-1Zm4-10"
    "h1.5c.83 0 1.5.67 1.5 1.5v1A2.9 2.9 0 0 0 15.34 9l-.18.13A2.9 2.9 0 0 0 14 11.5V12.5c0 .83-.67 "
    "1.5-1.5 1.5H11v1h1.5a2.5 2.5 0 0 0 2.5-2.5V11.5c0-.79.38-1.27.77-1.58.42-.32.84-.43.85-.44.08-."
    "02.38-.13.38-.48s-.3-.46-.38-.48c0 0-.43-.12-.85-.44-.4-.3-.77-.8-.77-1.58v-1A2.5 2.5 0 0 0 12."
    "5 3H11v1Z"
)

# Der Vektorpfad des Papierkorbs ("Entfernen") -- der Nachbar, den ein
# ungenauer Anker treffen wuerde.
DELETE_ICON_PATH = (
    "M7.5 4a.5.5 0 0 0-.5.5V5h4v-.5a.5.5 0 0 0-.5-.5h-3ZM12 5h3v1h-1.05l-.85 7.67A1.5 1.5 0 0 1 11.6 "
    "15H6.4a1.5 1.5 0 0 1-1.5-1.33L4.05 6H3V5h3v-.5C6 3.67 6.67 3 7.5 3h3c.83 0 1.5.67 1.5 1.5V5ZM5.06 "
    "6l.84 7.56a.5.5 0 0 0 .5.44h5.2a.5.5 0 0 0 .5-.44L12.94 6H5.06Z"
)

#: Gemessene Entity-IDs der vier Zeilen, in der Reihenfolge der Legende.
ENTITY_IDS = ["nAALGd", "kBqnrR", "WSag5V", "BPjKKS"]

#: Quelloffenes Fremdskript -- die Zeile, an der das Werkzeug arbeitet.
OPEN_SOURCE_ENTITY_ID = "WSag5V"
OPEN_SOURCE_PINE_ID = "PUB;deadbeefdeadbeefdeadbeefdeadbeef"

#: Geschuetzt veroeffentlichtes Fremdskript: das Icon steht im DOM, misst
#: aber 0x0 (gemessen).
PROTECTED_ENTITY_ID = "BPjKKS"


def legend_probe(
    entity_id: str = OPEN_SOURCE_ENTITY_ID,
    *,
    icon_path: str = SOURCE_ICON_PATH,
    hit_qa_id: str = "legend-pine-action",
    hit_entity_id: Optional[str] = None,
    button_present: bool = True,
    button_rect: Optional[dict] = None,
    pine_id: str = OPEN_SOURCE_PINE_ID,
) -> dict:
    """Antwort von `legend_source_button_probe.js` fuer eine Zeile.

    Vorgabe ist die gemessene Lage der quelloffenen Fremdskript-Zeile bei
    1920 breitem Viewport: Auge 211, Einstellungen 239, `{}` 267,
    Entfernen 295, Mehr 323 -- jeder Knopf 28 px breit.
    """
    rect = button_rect if button_rect is not None else {"x": 267.0, "y": 119.0, "w": 28.0, "h": 22.0}
    treffbar = bool(rect["w"] and rect["h"])
    return {
        "ok": True,
        "found": True,
        "row_count": len(ENTITY_IDS),
        "entity_ids": list(ENTITY_IDS),
        "title_rect": {"x": 62.0, "y": 121.0, "w": 145.0, "h": 20.0},
        "button_present": button_present,
        "icon_path": icon_path,
        "rect": rect,
        "click_x": rect["x"] + rect["w"] / 2,
        "click_y": rect["y"] + rect["h"] / 2,
        "hit_qa_id": hit_qa_id if treffbar else None,
        "hit_entity_id": (hit_entity_id if hit_entity_id is not None else entity_id) if treffbar else None,
        "neighbours": [
            {"qa_id": "legend-show-hide-action", "x": 211.0, "y": 119.0, "w": 28.0, "h": 22.0},
            {"qa_id": "legend-settings-action", "x": 239.0, "y": 119.0, "w": 28.0, "h": 22.0},
            {"qa_id": "legend-delete-action", "x": 295.0, "y": 119.0, "w": 28.0, "h": 22.0},
            {"qa_id": "legend-more-action", "x": 323.0, "y": 119.0, "w": 28.0, "h": 22.0},
        ],
        "pine_id": pine_id,
        "indicator_name": "Fair Value Gap [LuxAlgo]",
    }


def legend_probe_ohne_hover(entity_id: str = OPEN_SOURCE_ENTITY_ID) -> dict:
    """Dieselbe Zeile, aber ohne Maus darueber: die Knoepfe tragen
    `pointer-events: none`, und `elementFromPoint()` liefert die
    darunterliegende Chart-Leinwand (gemessen)."""
    probe = legend_probe(entity_id)
    probe["hit_qa_id"] = "pane-top-canvas"
    probe["hit_entity_id"] = None
    return probe


def legend_probe_geschuetzt() -> dict:
    """Geschuetzt veroeffentlichtes Skript: Icon im DOM, aber ohne Flaeche."""
    return legend_probe(
        PROTECTED_ENTITY_ID,
        button_rect={"x": 0.0, "y": 0.0, "w": 0.0, "h": 0.0},
        pine_id="PUB;AbCdEfGhIjKlMnOpQrStUvWxYz012345",
    )
