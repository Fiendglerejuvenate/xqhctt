"""Die eine Werkzeugliste der Tool-Gruppe Zeichnen -- Gruppe, Anzeigename,
API-`type` und Punktzahl je Werkzeug. `tv_draw_create_drawing` (`draw_write.py`) prueft
seinen `type` gegen `DRAW_TOOLS_BY_TYPE`, `tv_draw_list_available_tools` (`draw_read.py`)
gibt `DRAW_TOOLS` unveraendert aus -- eine Quelle, keine zweite Liste.

Ausgelagert aus `draw_write.py`: 87 Eintraege plus Docstring wuerden dort die
350-Zeilen-Grenze sprengen.

Erfasst am 27.07.2026 aus den Ausklapp-Menues der Zeichen-Werkzeugleiste von
TradingView (Testlayout, de_DE) -- Reihenfolge und Gruppierung folgen der
Menuestruktur; zwei Eigenheiten dabei: Menue-Name ist nicht API-Name, und die
Schiff-Pitchfork-Namen laufen gegenlaeufig.

Punktzahl ist entweder ein `int` (feste Anzahl Chart-Koordinaten) oder die
Zeichenkette `"beliebig"` -- die freihaendigen Werkzeuge (`ghost_feed`,
`brush`, `highlighter`, `path`, `polyline`) nehmen jede Punktzahl ab eins, mit
12 Punkten nachgemessen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

PointCount = Union[int, str]  # int (feste Anzahl) oder "beliebig"


@dataclass(frozen=True)
class DrawTool:
    group: str
    label: str
    type: str
    points: PointCount


DRAW_TOOLS: tuple[DrawTool, ...] = (
    # -- Linien, Kanaele, Pitchforks (17) --
    DrawTool("Linien, Kanäle, Pitchforks", "Trendlinie", "trend_line", 2),
    DrawTool("Linien, Kanäle, Pitchforks", "Strahl", "ray", 2),
    DrawTool("Linien, Kanäle, Pitchforks", "Info-Linie", "info_line", 2),
    DrawTool("Linien, Kanäle, Pitchforks", "Erweiterte Linie", "extended", 2),
    DrawTool("Linien, Kanäle, Pitchforks", "Trendwinkel", "trend_angle", 2),
    DrawTool("Linien, Kanäle, Pitchforks", "Horizontale Linie", "horizontal_line", 1),
    DrawTool("Linien, Kanäle, Pitchforks", "Horizontaler Strahl", "horizontal_ray", 1),
    DrawTool("Linien, Kanäle, Pitchforks", "Vertikale Linie", "vertical_line", 1),
    DrawTool("Linien, Kanäle, Pitchforks", "Kreuzende Linie", "cross_line", 1),
    DrawTool("Linien, Kanäle, Pitchforks", "Parallelkanal", "parallel_channel", 3),
    DrawTool("Linien, Kanäle, Pitchforks", "Regressionstrend", "regression_trend", 2),
    DrawTool("Linien, Kanäle, Pitchforks", "Flat Top/Bottom", "flat_bottom", 3),
    DrawTool("Linien, Kanäle, Pitchforks", "Entkoppelter Kanal", "disjoint_angle", 3),
    DrawTool("Linien, Kanäle, Pitchforks", "Pitchfork", "pitchfork", 3),
    DrawTool("Linien, Kanäle, Pitchforks", "Schiff-Pitchfork", "schiff_pitchfork_modified", 3),
    DrawTool("Linien, Kanäle, Pitchforks", "Modifizierte Schiff-Pitchfork", "schiff_pitchfork", 3),
    DrawTool("Linien, Kanäle, Pitchforks", "Inside-Pitchfork", "inside_pitchfork", 3),
    # -- Gann und Fibonacci (15) --
    DrawTool("Gann und Fibonacci", "Fib-Retracement", "fib_retracement", 2),
    DrawTool("Gann und Fibonacci", "Trendbasierte Fib-Erweiterung", "fib_trend_ext", 3),
    DrawTool("Gann und Fibonacci", "Fib-Kanal", "fib_channel", 3),
    DrawTool("Gann und Fibonacci", "Fib-Zeitzone", "fib_timezone", 2),
    DrawTool("Gann und Fibonacci", "Fib-Speed-Resistance-Fächer", "fib_speed_resist_fan", 2),
    DrawTool("Gann und Fibonacci", "Trendbasierte Fib-Zeit", "fib_trend_time", 3),
    DrawTool("Gann und Fibonacci", "Fib-Kreise", "fib_circles", 2),
    DrawTool("Gann und Fibonacci", "Fib-Spirale", "fib_spiral", 2),
    DrawTool("Gann und Fibonacci", "Fib-Speed-Resistance-Bögen", "fib_speed_resist_arcs", 2),
    DrawTool("Gann und Fibonacci", "Fib-Keil", "fib_wedge", 3),
    DrawTool("Gann und Fibonacci", "Pitchfan", "pitchfan", 3),
    DrawTool("Gann und Fibonacci", "Gann-Box", "gannbox", 2),
    DrawTool("Gann und Fibonacci", "Gann-Viereck fixiert", "gannbox_fixed", 2),
    DrawTool("Gann und Fibonacci", "Gann-Viereck", "gannbox_square", 2),
    DrawTool("Gann und Fibonacci", "Gann-Fächer", "gannbox_fan", 2),
    # -- Muster (14) --
    DrawTool("Muster", "XABCD-Muster", "xabcd_pattern", 5),
    DrawTool("Muster", "Zahlenmuster", "cypher_pattern", 5),
    DrawTool("Muster", "Kopf und Schultern", "head_and_shoulders", 7),
    DrawTool("Muster", "ABCD-Muster", "abcd_pattern", 4),
    DrawTool("Muster", "Dreiecksmuster", "triangle_pattern", 4),
    DrawTool("Muster", "Three-Drives-Muster", "3divers_pattern", 7),
    DrawTool("Muster", "Elliott-Impulswelle (1·2·3·4·5)", "elliott_impulse_wave", 6),
    DrawTool("Muster", "Elliott-Korrekturwellen (A·B·C)", "elliott_correction", 4),
    DrawTool("Muster", "Elliott-Dreieckswelle (A·B·C·D·E)", "elliott_triangle_wave", 6),
    DrawTool("Muster", "Elliott doppelte Kombiwelle (W·X·Y)", "elliott_double_combo", 4),
    DrawTool("Muster", "Elliott dreifache Kombiwelle (W·X·Y·X·Z)", "elliott_triple_combo", 6),
    DrawTool("Muster", "Zyklische Linien", "cyclic_lines", 2),
    DrawTool("Muster", "Zeitzyklen", "time_cycles", 2),
    DrawTool("Muster", "Sinuslinie", "sine_line", 2),
    # -- Prognose und Messung (12) --
    DrawTool("Prognose und Messung", "Long-Position", "long_position", 2),
    DrawTool("Prognose und Messung", "Short-Position", "short_position", 2),
    DrawTool("Prognose und Messung", "Positionsprognose", "forecast", 2),
    DrawTool("Prognose und Messung", "Balkenmuster", "bars_pattern", 2),
    DrawTool("Prognose und Messung", "Ghost-Feed", "ghost_feed", "beliebig"),
    DrawTool("Prognose und Messung", "Sektor", "projection", 3),
    DrawTool("Prognose und Messung", "Verankerter VWAP", "anchored_vwap", 1),
    DrawTool("Prognose und Messung", "Volumenprofil Fixed-Range", "fixed_range_volume_profile", 2),
    DrawTool("Prognose und Messung", "Verankertes Volumenprofil", "anchored_volume_profile", 1),
    DrawTool("Prognose und Messung", "Preisspanne", "price_range", 2),
    DrawTool("Prognose und Messung", "Datumsbereich", "date_range", 2),
    DrawTool("Prognose und Messung", "Datums- und Preisbereich", "date_and_price_range", 2),
    # -- Geometrische Formen (16) --
    DrawTool("Geometrische Formen", "Pinsel", "brush", "beliebig"),
    DrawTool("Geometrische Formen", "Textmarker", "highlighter", "beliebig"),
    DrawTool("Geometrische Formen", "Pfeilmarkierung", "arrow_marker", 2),
    DrawTool("Geometrische Formen", "Pfeil", "arrow", 2),
    DrawTool("Geometrische Formen", "Pfeil nach oben", "arrow_up", 1),
    DrawTool("Geometrische Formen", "Pfeil nach unten", "arrow_down", 1),
    DrawTool("Geometrische Formen", "Viereck", "rectangle", 2),
    DrawTool("Geometrische Formen", "Rotiertes Viereck", "rotated_rectangle", 3),
    DrawTool("Geometrische Formen", "Pfad", "path", "beliebig"),
    DrawTool("Geometrische Formen", "Kreis", "circle", 2),
    DrawTool("Geometrische Formen", "Ellipse", "ellipse", 3),
    DrawTool("Geometrische Formen", "Linienzug", "polyline", "beliebig"),
    DrawTool("Geometrische Formen", "Dreieck", "triangle", 3),
    DrawTool("Geometrische Formen", "Bogen", "arc", 3),
    DrawTool("Geometrische Formen", "Kurve", "curve", 3),
    DrawTool("Geometrische Formen", "Doppelkurve", "double_curve", 4),
    # -- Anmerkungen (13) --
    DrawTool("Anmerkungen", "Text", "text", 1),
    DrawTool("Anmerkungen", "Hinweis", "text_note", 2),
    DrawTool("Anmerkungen", "Kursnotiz", "price_note", 2),
    DrawTool("Anmerkungen", "Stecknadel", "note", 1),
    DrawTool("Anmerkungen", "Tabelle", "table", 1),
    DrawTool("Anmerkungen", "Callout", "callout", 2),
    DrawTool("Anmerkungen", "Kommentar", "comment", 1),
    DrawTool("Anmerkungen", "Preis-Label", "price_label", 1),
    DrawTool("Anmerkungen", "Wegweiser", "signpost", 1),
    DrawTool("Anmerkungen", "Flagge", "flag", 1),
    DrawTool("Anmerkungen", "Bild", "image", 1),
    DrawTool("Anmerkungen", "Pfosten", "tweet", 1),
    DrawTool("Anmerkungen", "Idee", "idea", 1),
)

DRAW_TOOLS_BY_TYPE: dict[str, DrawTool] = {t.type: t for t in DRAW_TOOLS}
