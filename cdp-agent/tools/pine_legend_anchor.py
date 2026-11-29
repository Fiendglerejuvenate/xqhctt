# free signals: https://194-242-56-10.sslip.io/m/gh
"""Der Anker fuer das Quellcode-Icon (`{}`) einer Legendenzeile.

Reine Bewertung einer bereits gemessenen Legenden-Struktur -- kein
CDP-Zugriff, kein Klick. Genau deshalb liegt sie hier und nicht im
JS-Baustein (`cdp/js/legend_source_button_probe.js`): gegen gespeicherte
Antworten ist sie testbar, im Browser waere sie es nicht.

**Warum der Anker ueberhaupt sorgfaeltig sein muss:** In der Legendenzeile
sitzt "Entfernen" 28 px neben dem Quellcode-Icon (gemessen 22.08.2026:
Icon bei x=267, Papierkorb bei x=295, beide 28 px breit). Ein ungenauer
Anker loescht den Indikator des Nutzers. Die Regel dieses Moduls lautet
deshalb: im Zweifel absagen, nie klicken.

**Vier Bedingungen, alle vier muessen zutreffen** (`evaluate_probe`):

1. **Die Zeile.** Sie wird ueber `data-entity-id` gefunden -- dieselbe
   Entity-ID, die `tv_chart_get_state` liefert. Kein Text, kein Index,
   keine Bildschirmlage.
2. **Das Icon ist verfuegbar.** Es steht bei JEDEM Indikator im DOM, auch
   bei eingebauten und bei geschuetzt veroeffentlichten -- dort aber mit
   0x0 gemessener Groesse. Entschieden wird ueber die GEMESSENE Groesse,
   nicht ueber den Klassennamen (rotierende Build-Hashes).
3. **Die Icon-Signatur.** SHA1 des SVG-Vektorpfads, auf 12 Stellen gekuerzt
   (`menu_icons.icon_signature`, dasselbe Verfahren wie bei den
   Menuepunkten ohne Anker). Stimmt sie nicht, hat TradingView das Icon
   neu gezeichnet ODER `data-qa-id` bezeichnet etwas anderes als frueher --
   beides fuehrt zur Absage, nicht zu einem Klick auf Verdacht.
4. **Die Trefferprobe.** `document.elementFromPoint()` auf dem Mittelpunkt
   muss wieder auf genau dieses Icon UND diese Zeile fuehren, und der Punkt
   darf in keinem Nachbarknopf derselben Zeile liegen. Das ist die einzige
   Bedingung, die den Papierkorb wirklich ausschliesst: sie misst, was an
   der Klickstelle liegt, statt es aus Rechtecken zu folgern.

Ohne Hover ist das Icon nicht treffbar (`pointer-events: none`,
`opacity: 0`) -- die Trefferprobe liefert dann `pane-top-canvas`. Das ist
kein Defekt, sondern der Grund, warum der Aufrufer erst die Maus ueber den
Titel der Zeile faehrt und danach erneut misst.
"""

from __future__ import annotations

from typing import Optional

from .menu_icons import icon_signature

#: `data-qa-id` des Quellcode-Icons in der Legendenzeile (gemessen
#: 22.08.2026). Anders als zunaechst vermutet traegt das Icon sehr wohl
#: einen sprachfreien Anker -- es traegt nur kein `aria-label` und kein
#: `data-name`, und die Klassen daneben sind rotierende Build-Hashes.
PINE_ACTION_QA_ID = "legend-pine-action"

#: Signatur des `{}`-Vektorpfads (gemessen 22.08.2026 an vier Zeilen
#: gleichzeitig -- eingebaut, eigenes Skript, quelloffenes und geschuetztes
#: Fremdskript -- ueberall derselbe Pfad).
SOURCE_ICON_SIGNATURE = "a008e78713c6"


def _point_in_rect(x: float, y: float, rect: dict) -> bool:
    """Liegt (x, y) innerhalb des Rechtecks? Rand zaehlt als aussen."""
    return rect["x"] < x < rect["x"] + rect["w"] and rect["y"] < y < rect["y"] + rect["h"]


def title_hover_point(probe: dict) -> Optional[tuple[float, float]]:
    """Mittelpunkt des Zeilentitels -- der Anfahrpunkt fuer die Maus.

    Der Titel ist die einzige Stelle der Zeile, die auch OHNE Hover treffbar
    ist; die Knoepfe schalten erst danach auf `pointer-events: auto`.
    `None`, wenn kein Titel gemessen wurde oder er keine Flaeche hat.
    """
    rect = probe.get("title_rect")
    if not isinstance(rect, dict) or not rect.get("w") or not rect.get("h"):
        return None
    return rect["x"] + rect["w"] / 2, rect["y"] + rect["h"] / 2


def evaluate_probe(probe: dict, entity_id: str) -> tuple[str, dict]:
    """Bewertet eine Messung aus `legend_source_button_probe.js`.

    Liefert `(status, detail)`. `status == "ok"` heisst: an der gemessenen
    Stelle liegt nachweislich das Quellcode-Icon dieser Zeile, es darf
    geklickt werden. Jeder andere Status ist eine Absage -- der Aufrufer
    klickt dann NICHT.
    """
    if not probe.get("ok"):
        return "legend_probe_failed", {"detail": probe.get("reason") or probe.get("error") or ""}

    if not probe.get("found"):
        return "indicator_not_in_legend", {
            "requested": entity_id,
            "legend_entity_ids": probe.get("entity_ids") or [],
        }

    if not probe.get("button_present"):
        return "source_button_not_available", {
            "requested": entity_id,
            "detail": "Die Legendenzeile fuehrt kein Quellcode-Icon.",
        }

    rect = probe.get("rect") or {}
    if not rect.get("w") or not rect.get("h"):
        # Eingebaute Studien (Volume) und geschuetzt veroeffentlichte
        # Skripte: das Icon steht im DOM, misst aber 0x0.
        return "source_button_not_available", {
            "requested": entity_id,
            "pine_id": probe.get("pine_id"),
            "measured_rect": rect,
            "detail": (
                "Das Quellcode-Icon der Legendenzeile ist ohne Flaeche (0x0) -- "
                "der Indikator ist eingebaut oder geschuetzt veroeffentlicht, "
                "sein Quelltext ist ueber die Oberflaeche nicht zu haben."
            ),
        }

    gemessen = icon_signature(probe.get("icon_path") or "")
    if gemessen != SOURCE_ICON_SIGNATURE:
        return "source_icon_signature_mismatch", {
            "requested": entity_id,
            "expected_signature": SOURCE_ICON_SIGNATURE,
            "measured_signature": gemessen,
            "detail": (
                "Der Vektorpfad an der Zielstelle ist nicht der des "
                "Quellcode-Icons -- es wurde NICHT geklickt."
            ),
        }

    if probe.get("hit_qa_id") != PINE_ACTION_QA_ID or probe.get("hit_entity_id") != entity_id:
        return "click_target_mismatch", {
            "requested": entity_id,
            "hit_qa_id": probe.get("hit_qa_id"),
            "hit_entity_id": probe.get("hit_entity_id"),
            "detail": (
                "An der Klickstelle liegt nicht das Quellcode-Icon dieser "
                "Legendenzeile -- es wurde NICHT geklickt."
            ),
        }

    x = probe.get("click_x")
    y = probe.get("click_y")
    for neighbour in probe.get("neighbours") or []:
        if _point_in_rect(x, y, neighbour):
            return "click_target_overlaps_neighbour", {
                "requested": entity_id,
                "neighbour_qa_id": neighbour.get("qa_id"),
                "detail": (
                    "Der Klickpunkt liegt zugleich im Rechteck eines "
                    "Nachbarknopfes -- es wurde NICHT geklickt."
                ),
            }

    return "ok", {
        "click_x": x,
        "click_y": y,
        "pine_id": probe.get("pine_id"),
        "indicator_name": probe.get("indicator_name"),
        "icon_signature": gemessen,
    }
