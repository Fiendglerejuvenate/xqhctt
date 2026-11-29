# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Zustandsschutz-Baustein fuer Zeichnungen -- ergaenzt `chart_state_guard.py`,
ausgelagert wegen der 350-Zeilen-Regel des Projekts (Vorbild `dialog_guard.py`,
das aus demselben Grund neben `chart_state_guard.py` steht statt darin).

Eine Zeichnung, die ein Live-Test per `tv_draw_create_drawing` anlegt (oder per direkter
JS-Injektion), ueberlebt einen Testabbruch sonst unveraendert auf dem Testlayout
-- dieselbe Begruendung wie bei Tab-/Pane-/Pine-Editor-/Panel-Zustand in
`chart_state_guard.py`s Moduldocstring: ohne Erweiterung waere eine liegen
gebliebene Zeichnung die Regel, nicht die Ausnahme.

Liest und entfernt ueber dieselben produktiven Bausteine aus `cdp/js/`, die
auch `tools/draw_read.py`/`tools/draw_write.py` selbst benutzen
(`chart_draw_list.js`, `chart_draw_remove_one.js`) -- kein test-eigener
Nachbau einer Zeichnungs-Leseroutine (Vorbild `pane_count_probe.js`, s.
`chart_state_guard.py`-Moduldocstring).

**Nur entfernen, nie anlegen:** eine Zeichnung, die der Test selbst geloescht
hat, kann dieser Waechter nicht zurueckholen -- es gibt kein Papierkorb-
Aequivalent (gemessen 26.07.2026, s. `tools/draw_write.py`-Moduldocstring:
`removeEntity()`/`removeAllShapes()` sind stille No-ops, eine Undo-Faehigkeit
existiert auf der Plattform ueberhaupt nicht). Restaurierbar ist deshalb nur
die MENGE der vorher vorhandenen Zeichnungs-IDs, nicht ihr Inhalt -- dieselbe
Ehrlichkeit wie beim Pane-Raster, das laut `chart_state_guard.py` nur aus
einer 1-Pane-Baseline exakt restaurierbar ist.

**Waechter, nicht Anklaeger:** eine waehrend des Tests neu entstandene
Zeichnung wird entfernt und im Ergebnis benannt, loest aber keine Ausnahme
aus -- dieselbe Entscheidung wie beim generischen Dialog-Waechter
(`dialog_guard.py`). Begruendung hier eigenstaendig: anders als TradingViews
"Ungespeicherte Aenderungen"-Dialog (der ein gebundenes Cloud-Skript
ueberschreiben KANN und die Oberflaeche blockiert) gefaehrdet eine liegen
gebliebene Zeichnung nichts und blockiert nichts -- reiner Aufraeumbedarf. Ein
Teardown-Fehlschlag bei jedem Test, der irgendeine Zeichnung hinterlaesst,
wuerde die Live-Suite dauerhaft rot halten (verletzt "Live-Tests gruen").
Der Beleg, dass das Entfernen selbst funktioniert, ist ein dedizierter
Rot-Nachweis-Test in `test_chart_state_guard_live.py`, kein Teardown-Assert.
"""

from __future__ import annotations

from typing import Optional

from cdp.js_loader import load_js, render_js
from cdp.sanitize import safe_string

CHART_DRAW_LIST_EXPRESSION = load_js("chart_draw_list")  # Bestandsbaustein aus cdp/js/, s. tools/draw_read.py


async def snapshot_shape_ids(client) -> Optional[set]:
    """Liest die Menge der aktuell vorhandenen Zeichnungs-IDs. `None` bei
    einem JS-Fehlschlag (z. B. API noch nicht bereit) -- vom Aufrufer wie
    die uebrigen Snapshot-Felder zu behandeln: kein lesbarer Ausgangszustand
    heisst kein Zeichnungsschutz fuer diesen Testlauf, nicht ein Absturz."""
    result = await client.evaluate(CHART_DRAW_LIST_EXPRESSION)
    if not result.get("ok"):
        return None
    return {shape["id"] for shape in result.get("shapes", [])}


async def remove_new_shapes(client, ids_before: Optional[set]) -> dict:
    """Entfernt Zeichnungen, die seit `ids_before` neu hinzugekommen sind --
    genau die, nicht mehr (s. Moduldocstring: kein Anlegen, keine
    Wiederherstellung geloeschter Zeichnungen). `ids_before is None` bedeutet:
    der Ausgangszustand war beim Schnappschuss nicht lesbar -- dann wird
    nichts entfernt, aus derselben Zurueckhaltung wie ein fehlgeschlagener
    Pane-Probe in `chart_state_guard.py`.

    Liefert `{"removed": [...], "left_over": [...] | None, "skipped": bool}`.
    `left_over` sind neue IDs, die trotz Entfernversuch noch da sind (z. B.
    weil die Zeichnungsliste selbst gerade nicht lesbar war)."""
    if ids_before is None:
        return {"removed": [], "left_over": None, "skipped": True}

    current = await client.evaluate(CHART_DRAW_LIST_EXPRESSION)
    if not current.get("ok"):
        return {"removed": [], "left_over": None, "skipped": True}

    current_ids = {shape["id"] for shape in current.get("shapes", [])}
    new_ids = current_ids - ids_before

    removed: list = []
    for shape_id in new_ids:
        expression = render_js("chart_draw_remove_one", SHAPE_ID=safe_string(shape_id))
        remove_result = await client.evaluate(expression)
        if remove_result.get("ok"):
            removed.append(shape_id)

    after = await client.evaluate(CHART_DRAW_LIST_EXPRESSION)
    after_ids = {shape["id"] for shape in after.get("shapes", [])} if after.get("ok") else current_ids
    left_over = sorted(after_ids - ids_before)
    return {"removed": sorted(removed), "left_over": left_over, "skipped": False}
