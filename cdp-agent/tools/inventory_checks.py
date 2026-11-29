# free signals: https://194-242-56-10.sslip.io/m/gh
"""Die Sollwert-Vergleiche des Kontostands -- alles, was aus gelesenen Werten
und `expected_*`-Parametern eine Bewertung macht. Das Lesen liegt in
`inventory_readers.py`, die Tool-Definition in `inventory.py`.

Reine Funktionen ueber bereits gelesene Werte: kein Browser, kein `await`,
gegen gespeicherte Antworten pruefbar.

**Eine nicht durchgefuehrte Pruefung wird weder als Abweichung noch als
Sauberkeit verbucht.** Das ist die durchgaengige Regel dieses Moduls, und sie
hat zwei Auspraegungen:

- `data["checked"]` traegt die Namen genau der Teilpruefungen, die
  tatsaechlich liefen. Ohne das ist `compared` nur ein Gesamt-Flag ueber alle
  `expected_*`-Parameter -- wer nur `expected_symbol` uebergibt, bekaeme
  `compared: true` und, bei passendem Symbol, `clean: true`, was sich als "das
  gesamte Konto ist sauber" lesen laesst, obwohl Pine-Skripte, Watchlist,
  Alarme, Zeichnungen, Timeframe, Chart-Typ und sichtbare Studies nie
  angefasst wurden. Mit `checked` kann ein Aufrufer `clean` nur noch fuer das
  lesen, was dort auch aufgefuehrt ist.
- Wo ein Sollwert uebergeben wurde, der Zustand aber gar nicht messbar war
  (Bindung bei geschlossenem Editor), gibt es eine Warnung statt einer
  Abweichung -- s. `check_binding()`.
"""

from __future__ import annotations

from typing import Optional

# (Sektion in `data`, Sollwert-Parametername) -- die vier reinen Anzahl-Sollwerte,
# ein Eintrag je Kategorie. Chart-Felder haben ein eigenes Muster (s. unten),
# weil sie keine Anzahl, sondern einzelne Werte vergleichen.
_COUNT_CHECKS = (
    ("pine_scripts", "expected_pine_scripts"),
    ("watchlist", "expected_watchlist_rows"),
    ("alerts", "expected_alerts"),
    ("drawings", "expected_drawings"),
)


def check_counts(data: dict, overrides: dict, deviations: dict, checked: list[str]) -> None:
    """Vergleicht die vier Anzahl-Sollwerte gegen den gelesenen Bestand.
    Traegt jede tatsaechlich durchgefuehrte Teilpruefung namentlich in
    `checked` ein (s. Modulkopf)."""
    for section, expected_key in _COUNT_CHECKS:
        expected = overrides.get(expected_key)
        if expected is None:
            continue
        checked.append(section)
        section_data = data.get(section, {})
        actual = section_data.get("count")
        if actual != expected:
            deviations[section] = {
                "expected_count": expected,
                "actual_count": actual,
                "names": section_data.get("names") or section_data.get("shapes"),
            }


def check_chart(data: dict, overrides: dict, deviations: dict, checked: list[str]) -> None:
    """Vergleicht die Chart-Sollwerte (Symbol/Timeframe/Typ/sichtbare Studies)
    -- ein eigenes Muster, weil hier einzelne Werte statt Anzahlen verglichen
    werden. Traegt jedes tatsaechlich gepruefte Feld namentlich in `checked`
    ein (s. Modulkopf)."""
    chart_data = data.get("chart", {})
    mismatch: dict = {}

    for field, expected_key in (
        ("symbol", "expected_symbol"),
        ("resolution", "expected_resolution"),
        ("chart_type", "expected_chart_type"),
    ):
        expected = overrides.get(expected_key)
        if expected is None:
            continue
        checked.append(f"chart.{field}")
        actual = chart_data.get(field)
        if actual != expected:
            mismatch[field] = {"expected": expected, "actual": actual}

    expected_visible = overrides.get("expected_visible_indicators")
    if expected_visible is not None:
        checked.append("chart.visible_indicators")
        actual_visible = chart_data.get("visible_indicators", [])
        if sorted(expected_visible) != actual_visible:
            mismatch["visible_indicators"] = {"expected": sorted(expected_visible), "actual": actual_visible}

    if mismatch:
        deviations["chart"] = mismatch


def check_binding(data: dict, overrides: dict, deviations: dict, checked: list[str]) -> Optional[str]:
    """Vergleicht den Bindungs-Sollwert. Liefert eine Warnmeldung, wenn ein
    Sollwert uebergeben wurde, der Zustand aber nicht gemessen werden konnte
    (Editor zu oder nicht lesbar) -- sonst `None`.

    Eine nicht durchgefuehrte Pruefung wird WEDER als Abweichung noch als
    Sauberkeit verbucht: `pine_editor_binding` landet dann nicht in `checked`,
    und `clean` bleibt von ihr unberuehrt (s. Modulkopf)."""
    expected = overrides.get("expected_bound")
    if expected is None:
        return None

    section = data.get("pine_editor_binding", {})
    if not section.get("checked"):
        return (
            f"Sollwert expected_bound={expected} konnte nicht geprueft werden "
            f"({section.get('reason', 'unbekannt')}) -- der Bindungszustand ist nur bei "
            "geoeffnetem Pine-Editor lesbar, und der Kontostand oeffnet ihn nicht von sich aus."
        )

    checked.append("pine_editor_binding")
    actual = section.get("bound")
    if actual != expected:
        deviations["pine_editor_binding"] = {
            "expected_bound": expected,
            "actual_bound": actual,
            "script_id": section.get("script_id"),
            "script_name": section.get("script_name"),
        }
    return None
