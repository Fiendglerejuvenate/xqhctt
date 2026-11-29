"""`tv_system_get_object_inventory` -- der vollstaendige Kontostand in einem Aufruf.

Vorher kostete die Frage "ist etwas liegengeblieben?" vier Einzelaufrufe
(`pine_list_scripts`, `alert_list_definitions`, `draw_list_drawings`,
`chart_get_state`) plus das Watchlist-Inventar, von Hand zusammengesetzt und
gegen Prosa im Handoff verglichen. Belegt passiert: vier liegengebliebene
`zz_test_`-Skripte machten Pine und Strategy-Tester rot, ohne dass dort eine
Zeile geaendert war -- eine Stunde verloren, weil niemand sagen konnte, WELCHE
Skripte fehlten.

**Drei Dateien, drei Aufgaben** (aufgeteilt am 02.08.2026, die Datei war auf
gut 500 Zeilen gewachsen -- ueber der 350-Zeilen-Grenze). Hier steht das
Werkzeug: Sollwert-Parameter, Ablauf, Ergebnis. Was gelesen wird und warum auf
diesem Weg, steht in `inventory_readers.py`; wie aus Werten und Sollwerten
eine Bewertung wird, in `inventory_checks.py`. Beide tragen die Messungen, die
ihren jeweiligen Weg begruenden -- nachschlagen also dort, nicht hier.

**Sollwerte kommen als Parameter herein, nicht aus einer Datei im
Projektbaum.** Die Suite speichert nichts von sich aus, und ein Tool, das
eine Datei ausserhalb seines eigenen Baums fest verdrahtet, wuerde die
Eigenstaendigkeit der Suite verletzen: ein frischer Checkout ohne einen
lokalen Doku-Ordner muesste dieses eine Tool sonst anders behandeln als
jedes andere. Der Vergleichsstand vom 28.07.2026 (62 Pine-Skripte,
12 Watchlist-Zeilen, 6 Alarme, 0 Zeichnungen, Chart
`BINANCE:BTCUSDT`/`1D`/Typ 9/nur `Volume` sichtbar) steht deshalb nicht hier
im Code -- wer den Vergleich will, reicht ihn als `expected_*`-Parameter
herein (CLI-Flags bzw. MCP-Argumente). Ohne sie liefert das Tool den reinen
Bestand (`data["compared"] = False`).

**Er benennt die Abweichung selbst.** Weicht eine Anzahl vom Sollwert ab,
steht die vollstaendige Namens-/ID-Liste der betroffenen Kategorie direkt
daneben in `data["deviations"]` -- eine Abweichung ist damit aufloesbar
(welches Skript, welcher Alarm), nicht nur als Zahl bemerkbar.

**`clean` ist `None`, wenn nichts verglichen wurde -- nicht `True`.** Live
gesehen: der Aufruf ohne jeden `expected_*`-Parameter kann keine einzige
Kategorie pruefen, `deviations` bleibt dadurch zwangslaeufig leer, und ein
Bool kennt nur zwei Zustaende -- "nicht geprueft" waere entweder als
`False` (faelschlich: Abweichung behauptet, wo keine gemessen wurde) oder als
`True` (faelschlich: Sauberkeit behauptet, wo nichts gemessen wurde) codiert
worden. Beides waere eine falsche Aussage ueber eine Messung, die nicht
stattfand. Die dritte Auspraegung braucht ein drittes Zeichen: `None` heisst
"nicht geprueft", `True`/`False` heissen "geprueft und Ergebnis". `clean`
ist damit nur dann `True` oder `False`, wenn `compared` (weiterhin vorhanden,
zur Rueckwaertskompatibilitaet) `True` ist. Welche Teilpruefungen dabei
tatsaechlich liefen, sagt `data["checked"]` -- s. `inventory_checks.py`.

**Der Bindungszustand wird als ERSTES gelesen, vor den fuenf
Lesevorgaengen** -- live gemessen (02.08.2026): bei geoeffnetem Pine-Editor
meldete das Feld hinterher `editor_closed`, waehrend `tv_ui_open_panel`
unmittelbar zuvor `after_open: true` gemeldet hatte (beide messen ueber
dieselbe Sonde `pine_common.is_editor_open`). Die fuenf Lesewege oeffnen fuer
ihre eigenen Vorbedingungen Panels und verdraengen den Editor dabei. Gemeldet
gehoert der Zustand, den dieser Aufruf VORFINDET -- nicht der, den seine
eigenen Panel-Manoever hinterlassen."""

from __future__ import annotations

import time
from typing import Optional

from config import ConfigError, load_config

from .chart_common import resolve_chart_client
from .contract import build_result
from .field_selection import DIAGNOSTIC, Field, FieldSpec
from .inventory_checks import check_binding, check_chart, check_counts
from .inventory_readers import (
    BESTAND_READERS,
    read_pine_editor_binding,
    read_widgetbar_page,
    restore_widgetbar_page,
)
from .registry import Param, SmokeCall, tool

# Feldauswahl. Die fuenf Bereiche (pine_scripts/watchlist/alerts/drawings/chart)
# bleiben als GANZES im Standard-Set -- eine Aufteilung "nur die Anzahl,
# Namen/IDs auf Anforderung" braeuchte eine zweite Verschachtlungsebene
# (Bereich -> Feld darin), die `field_selection.Field.in_list` nicht traegt
# (der Mechanismus geht genau eine Ebene tief und erwartet dort eine LISTE,
# kein verschachteltes dict). Statt das generisch aufzubohren, bleibt es bei
# dieser groeberen Stufe. `pine_editor_binding` und `duration_seconds`
# beschreiben den Lesevorgang selbst (Bindungszustand der Editor-Session bzw.
# Laufzeit), nicht den Bestand, und sind deshalb Diagnose.
INVENTORY_FIELDS = FieldSpec(
    fields=(
        Field("pine_scripts", standard=True),
        Field("watchlist", standard=True),
        Field("alerts", standard=True),
        Field("drawings", standard=True),
        Field("chart", standard=True),
        Field("pine_editor_binding", kind=DIAGNOSTIC),
        Field("compared", standard=True),
        Field("checked", standard=True),
        Field("deviations", standard=True),
        Field("clean", standard=True),
        Field("duration_seconds", kind=DIAGNOSTIC),
    ),
)

_BROWSER_PARAMS = (
    Param("browser", str, description="Schluessel (chrome/brave/edge/vivaldi) oder .exe-Pfad"),
    Param("profile", str, description="Verzeichnis des Automationsprofils"),
    Param("port", str, description="Debug-Port des Browsers"),
)

_EXPECTED_PARAMS = (
    Param("expected_pine_scripts", int, description="Sollwert: Anzahl gespeicherter Cloud-Pine-Skripte"),
    Param(
        "expected_watchlist_rows",
        int,
        description="Sollwert: Anzahl Beobachtungslisten (Zeilen im 'Watchlisten'-Dialog, inkl. Systemeintrag)",
    ),
    Param("expected_alerts", int, description="Sollwert: Anzahl Alarme"),
    Param("expected_drawings", int, description="Sollwert: Anzahl Zeichnungen"),
    Param("expected_symbol", str, description="Sollwert: Chart-Symbol, z. B. BINANCE:BTCUSDT"),
    Param("expected_resolution", str, description="Sollwert: Timeframe, z. B. 1D"),
    Param("expected_chart_type", int, description="Sollwert: Chart-Typ (Zahl)"),
    Param(
        "expected_visible_indicators",
        list,
        description="Sollwert: Namen der Studies, die (und nur die) sichtbar sein sollen",
    ),
    Param(
        "expected_bound",
        bool,
        description=(
            "Sollwert: ob die Pine-Editor-Session an ein Skript gebunden sein soll "
            "(bei geschlossenem Editor nicht pruefbar -- dann Warnung statt Abweichung)"
        ),
    ),
)


@tool(
    name="tv_system_get_object_inventory",
    description=(
        "Liest den vollständigen Kontostand in EINEM Aufruf: Cloud-"
        "Pine-Skripte, Beobachtungslisten (Zeilen im 'Watchlisten'-Dialog, "
        "nicht die Symbole der aktiven Liste), Alarme, Zeichnungen, "
        "Chart-Zustand (Symbol/Timeframe/Typ/sichtbare "
        "Studies) und den Bindungszustand der Pine-Editor-Session -- jeweils "
        "mit Namen bzw. IDs, nicht nur Anzahlen. Mit "
        "optionalen `expected_*`-Sollwerten benennt es Abweichungen selbst "
        "(data.deviations), statt zwei Listen zum Vergleichen auszugeben. "
        "Ruft für die Bestände ausschließlich bestehende Lese-Tools auf, "
        "kein eigener CDP-Zugriff; läuft dadurch in Sekunden. Der "
        "Bindungszustand kommt aus pine_common (derselbe Baustein, auf dem "
        "tv_pine_get_editor_name aufsetzt) -- OHNE dessen Nebenwirkung, den "
        "Editor bei Bedarf zu öffnen. Ist der Editor zu, steht in "
        "data.pine_editor_binding ein ausdrückliches 'checked: false' mit "
        "Grund, NIE ein geratenes 'bound: false'. Liefert ohne weitere Angabe "
        "die fünf Bereiche (je mit count und Namen/IDs) sowie compared, "
        "checked, deviations, clean; pine_editor_binding und duration_seconds "
        "kommen nur auf Anforderung (fields, z. B. ['+diagnose'] oder "
        "['alles']) -- sie beschreiben den Lesevorgang, nicht den Bestand."
    ),
    side_effects=(
        "ändert keinen Bestand -- liest nur; öffnet über die aufgerufenen "
        "Tools vorübergehend das Watchlist- bzw. Alarm-Panel (bestehende "
        "Vorbedingung dieser Lesewege) und stellt die ursprünglich aktive "
        "Widgetbar-Seite danach wieder her. EIN Nebeneffekt bleibt: ein zuvor "
        "GEOEFFNETER Pine-Editor ist nach dem Aufruf zu (live gemessen "
        "02.08.2026 -- Editor geoeffnet, Kontostand gelesen, Editor zu). "
        "Deshalb wird der Bindungszustand als ERSTES gelesen, vor den fünf "
        "Lesevorgängen; wiederhergestellt wird der Editor nicht"
    ),
    smoke=SmokeCall(params={}),
    returns=(
        "Kontrakt-Ergebnis; data trägt pine_scripts/watchlist/alerts/"
        "drawings/chart (je mit count und Namen/IDs), pine_editor_binding "
        "(checked; bei checked:true zusätzlich bound, script_id, "
        "script_name, script_title und unbound_placeholder -- bei "
        "ungebundener Session stehen die Namen auf null und der lokalisierte "
        "Anzeigetext in unbound_placeholder, und script_title bleibt nach "
        "einem Kopiervorgang leer; zum Identifizieren script_id/script_name "
        "nehmen), compared, checked "
        "(Namen der tatsächlich durchgeführten Teilprüfungen), "
        "deviations, clean (null, wenn nichts verglichen wurde), "
        "duration_seconds. Standard-Set: die fünf Bereiche als Ganzes, "
        "compared, checked, deviations, clean. Diagnose: pine_editor_binding, "
        "duration_seconds"
    ),
    params=(*_BROWSER_PARAMS, *_EXPECTED_PARAMS),
    fields=INVENTORY_FIELDS,
)
async def system_get_object_inventory(overrides: Optional[dict] = None, *, config=None) -> dict:
    overrides = overrides or {}
    start = time.monotonic()

    if config is None:
        try:
            config = load_config(overrides)
        except ConfigError as exc:
            return build_result(False, "config_error", data={"detail": str(exc)})

    client, _config, client_failure = await resolve_chart_client(overrides, config=config)
    if client_failure is not None:
        return client_failure
    widgetbar_before = await read_widgetbar_page(client)

    data: dict = {}
    failed: list[str] = []

    # Zuerst die Bindung -- die fuenf Lesevorgaenge unten verdraengen einen
    # offenen Pine-Editor (s. Modulkopf).
    binding_section, binding_ok = await read_pine_editor_binding(client)
    data["pine_editor_binding"] = binding_section
    if not binding_ok:
        failed.append("pine_editor_binding")

    for section, reader in BESTAND_READERS:
        section_data, ok = await reader(overrides, config)
        data[section] = section_data
        if not ok:
            failed.append(section)

    panel_warning = await restore_widgetbar_page(client, widgetbar_before)

    deviations: dict = {}
    checked: list[str] = []
    check_counts(data, overrides, deviations, checked)
    check_chart(data, overrides, deviations, checked)
    binding_warning = check_binding(data, overrides, deviations, checked)

    data["compared"] = bool(checked)
    data["checked"] = checked
    data["deviations"] = deviations
    data["clean"] = (not deviations) if checked else None
    data["duration_seconds"] = round(time.monotonic() - start, 3)

    warnings = [w for w in (panel_warning, binding_warning) if w]

    if failed:
        return build_result(
            False,
            "inventory_incomplete",
            data=data,
            warnings=[f"Lesefehler in: {', '.join(failed)}", *warnings],
        )
    return build_result(True, "ok", data=data, warnings=warnings)
