# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Gezielter Live-Nachweis für `tv_layout_save` — das einzige Tool, dessen
Wirkung nie gegen die echte Oberfläche belegt war.

**Warum eigene Datei statt Anbau an `test_layout_live_smoke.py`**: dieselbe
Begründung wie bei `tools/layout_save.py` — der Anbau hätte die
350-Zeilen-Grenze gerissen. Der Aufbau hier ist teurer als
bei den übrigen Layout-Tools, weil er den Nachweis dreimal über einen echten
Tab-Neuaufbau führen muss.

**Warum ein einziger Test statt mehrerer:** die Schritte hängen voneinander ab.
Der Nachweis, dass die Verweigerung nichts geschrieben hat, muss gefahren
werden, WÄHREND eine ungespeicherte Änderung im Chart steht — also zwingend
vor dem erfolgreichen Speichern. Zwei getrennte Tests müssten sich den Aufbau
teilen und wären in ihrer Reihenfolge stillschweigend voneinander abhängig.

**Warum der Umweg über einen frischen Tab:** `layout_list` taugt hier
nachweislich nicht (gemessen: `symbol`/`modified` bleiben nach
einem stillen Save unverändert, obwohl der Inhalt persistiert ist). Und die
Rückmeldung des Tools selbst zu prüfen hieße, den Prüfling nach seinem eigenen
Ergebnis zu fragen. Belastbar ist nur, was ein frisch vom Server geladener Tab
zeigt.

**Cloud-Schutz.** Dieser Test SCHREIBT in die TradingView-Cloud. Er läuft
deshalb ausschließlich gegen das Testlayout aus `TV_DEV_CHART_URL`.
Bevor er irgendetwas ändert, stellt er über den Verweigerungszweig fest, an
welches Layout der Chart gebunden ist; passt das nicht zur konfigurierten
`chart_url`, bricht er ab, ohne geschrieben zu haben. Am Ende stellt er den
Sollzustand nicht nur lokal wieder her, sondern SPEICHERT ihn auch wieder —
sonst hinterließe ausgerechnet der Speichern-Test einen abweichenden
gespeicherten Zustand.

Verstellt wird nur die Auflösung. Symbol, Chart-Typ und Studies bleiben
unberührt: die Auflösung ist die kleinste Größe, die nach einem Tab-Neuaufbau
eindeutig ablesbar ist, und ihr Rückweg ist gemessen verlustfrei.
"""

from __future__ import annotations

import asyncio
import re
from typing import Optional

import pytest

from cdp import connection
from config import load_config
from tools import chart_control, chart_state, layout_save, tab_manage

pytestmark = pytest.mark.live

_SLUG_RE = re.compile(r"/chart/([^/]+)")

# Bezeichner, der garantiert an kein Layout gebunden ist -- löst den
# Verweigerungszweig aus, ohne von einem zweiten Testlayout abzuhängen.
_NICHT_EXISTENTES_ZIEL = "zz_kein_layout_dieses_namens_043"


def _slug_aus_url(url: str) -> Optional[str]:
    treffer = _SLUG_RE.search(url or "")
    return treffer.group(1) if treffer else None


async def _zustand_ueber_frischen_tab(config, original_target_id: str) -> dict:
    """Legt einen frischen Tab auf die konfigurierte `chart_url` an, liest dort
    den Chart-Zustand und räumt den Tab wieder ab.

    Der Tab wird ausdrücklich mit `config.chart_url` angelegt, nie über
    `tab_open_new_and_activate({})` ohne `url` — das klont sonst den gerade AKTIVEN Tab, und der
    kann ein Fremdtab auf einem produktiven Nutzerlayout sein. Die tatsächlich
    gelandete URL wird gegengeprüft.

    Reihenfolge beim Aufräumen: erst den eigenen Tab schließen, dann zurück auf
    den ursprünglichen wechseln — es darf nie null Chart-Tabs geben, deshalb
    wird der neue vor dem alten angelegt und nicht umgekehrt.
    """
    neuer_tab = await tab_manage.tab_open_new_and_activate({"url": config.chart_url})
    assert neuer_tab.get("ok"), neuer_tab
    neues_ziel = neuer_tab["data"]["target_id"]

    try:
        gelandet = (neuer_tab["data"].get("url") or "").rstrip("/")
        erwartet = config.chart_url.rstrip("/")
        if gelandet != erwartet:
            pytest.fail(
                f"Frischer Tab landete nicht auf der konfigurierten chart_url ({erwartet!r}) "
                f"— gemessen: {gelandet!r}. Es wird nichts gelesen und nichts geschrieben."
            )
        zustand = await chart_state.chart_get_state({})
        assert zustand.get("ok"), zustand
        return zustand["data"]
    finally:
        tabs = await tab_manage.tab_list({})
        if tabs.get("ok"):
            index = next((t["tab_index"] for t in tabs["data"]["tabs"] if t["id"] == neues_ziel), None)
            if index is not None:
                await tab_manage.tab_close({"tab_index": index})
        tabs_danach = await tab_manage.tab_list({})
        if tabs_danach.get("ok"):
            index = next(
                (t["tab_index"] for t in tabs_danach["data"]["tabs"] if t["id"] == original_target_id), None
            )
            if index is not None:
                await tab_manage.tab_set_active_for_tools({"tab_index": index})


def test_live_layout_save_schreibt_in_die_cloud_und_verweigert_bei_fremdem_ziel(
    protected_chart_state,
) -> None:
    """Belegt in einem Durchgang beide Zweige von `tv_layout_save`:

    1. **Bindungs-Gate und Verweigerung ohne Schreibzugriff** — ein Aufruf mit
       einem nicht existierenden Ziel meldet `bound_to_different_layout` und
       verrät dabei, an welches Layout der Chart tatsächlich hängt. Passt das
       nicht zur konfigurierten `chart_url`, endet der Test hier, bevor er
       etwas verändert hat.
    2. **Die Verweigerung schreibt nachweislich nichts** — sie wird ein zweites
       Mal ausgelöst, während eine ungespeicherte Auflösungsänderung im Chart
       steht. Ein frischer Tab zeigt danach weiterhin den alten Stand.
    3. **Wirkungsnachweis** — nach dem erfolgreichen Speichern zeigt ein
       frischer Tab die neue Auflösung. Das ist der Beweis über die Wirkung,
       nicht über die Rückmeldung des Prüflings.
    4. **Sollzustand wiederhergestellt UND gespeichert** — zurückgestellt,
       erneut gespeichert, und ein dritter frischer Tab belegt es.
    """
    config = load_config()
    erwarteter_slug = _slug_aus_url(config.chart_url)
    assert erwarteter_slug, f"Aus TV_DEV_CHART_URL liess sich kein Slug lesen: {config.chart_url!r}"

    baseline_resolution = protected_chart_state["resolution"]
    assert baseline_resolution, "Baseline ohne Auflösung — Voraussetzung für diesen Nachweis"

    async def scenario() -> dict:
        protokoll: dict = {}
        tabs = await tab_manage.tab_list({})
        assert tabs.get("ok"), tabs
        original_target_id = next(t["id"] for t in tabs["data"]["tabs"] if t["active"])

        # -- 1. Bindungs-Gate über den Verweigerungszweig ----------------------
        verweigert = await layout_save.layout_save({"identifier": _NICHT_EXISTENTES_ZIEL})
        assert verweigert["ok"] is False, verweigert
        assert verweigert["status"] == "bound_to_different_layout", verweigert
        gebundener_slug = verweigert["data"]["bound_slug"]
        if gebundener_slug != erwarteter_slug:
            pytest.fail(
                f"Der Chart ist an das Layout {gebundener_slug!r} gebunden, nicht an das "
                f"Testlayout {erwarteter_slug!r} aus TV_DEV_CHART_URL. Dieser Test SCHREIBT in "
                "die Cloud und läuft ausschließlich gegen das Testlayout — es wurde nichts "
                "geändert und nichts gespeichert."
            )
        protokoll["verweigert_vor_aenderung"] = verweigert["status"]

        probe_timeframe = "240" if baseline_resolution != "240" else "60"

        try:
            # -- 2. Ändern, Verweigerung erneut auslösen, Wirkungslosigkeit belegen
            gesetzt = await chart_control.chart_set_timeframe({"timeframe": probe_timeframe})
            assert gesetzt["ok"] is True, gesetzt
            probe_resolution = gesetzt["data"]["resolution"]
            assert probe_resolution != baseline_resolution, (gesetzt, baseline_resolution)
            protokoll["probe_resolution"] = probe_resolution

            nochmal_verweigert = await layout_save.layout_save(
                {"identifier": _NICHT_EXISTENTES_ZIEL}
            )
            assert nochmal_verweigert["ok"] is False, nochmal_verweigert
            assert nochmal_verweigert["status"] == "bound_to_different_layout", nochmal_verweigert

            nach_verweigerung = await _zustand_ueber_frischen_tab(config, original_target_id)
            assert nach_verweigerung["resolution"] == baseline_resolution, (
                "Die Verweigerung hat trotzdem geschrieben",
                nach_verweigerung,
                baseline_resolution,
            )
            protokoll["cloud_nach_verweigerung"] = nach_verweigerung["resolution"]

            # -- 3. Erfolgreich speichern, Wirkung über frischen Tab belegen ----
            gespeichert = await layout_save.layout_save({"identifier": erwarteter_slug})
            assert gespeichert["ok"] is True, gespeichert
            assert gespeichert["data"]["verified"] is True, gespeichert
            assert gespeichert["data"]["layout"]["slug"] == erwarteter_slug, gespeichert
            assert "layout_in_cloud_gespeichert" in gespeichert["side_effects"], gespeichert

            nach_speichern = await _zustand_ueber_frischen_tab(config, original_target_id)
            assert nach_speichern["resolution"] == probe_resolution, (
                "Der gespeicherte Zustand kam nach einem Tab-Neuaufbau nicht zurück",
                nach_speichern,
                probe_resolution,
            )
            protokoll["cloud_nach_speichern"] = nach_speichern["resolution"]
        finally:
            # Sollzustand wiederherstellen UND speichern -- auch wenn oben etwas
            # scheiterte, darf das Testlayout nicht auf dem Probewert stehen
            # bleiben. Fehler hier werden nicht verschluckt: sie tauchen im
            # Protokoll auf und die abschliessende Gegenprobe fällt darüber.
            zurueck = await chart_control.chart_set_timeframe({"timeframe": baseline_resolution})
            protokoll["zurueckgestellt"] = zurueck.get("data", {}).get("resolution")
            zurueck_gespeichert = await layout_save.layout_save({"identifier": erwarteter_slug})
            protokoll["sollzustand_gespeichert"] = zurueck_gespeichert.get("ok")

        # -- 4. Gegenprobe: der Sollzustand steht wieder in der Cloud ----------
        protokoll["cloud_am_ende"] = (
            await _zustand_ueber_frischen_tab(config, original_target_id)
        )["resolution"]
        return protokoll

    try:
        protokoll = asyncio.run(scenario())
    finally:
        asyncio.run(connection.close_all())

    assert protokoll["zurueckgestellt"] == baseline_resolution, protokoll
    assert protokoll["sollzustand_gespeichert"] is True, protokoll
    assert protokoll["cloud_am_ende"] == baseline_resolution, (
        "Der Test hat einen abweichenden Zustand im Testlayout hinterlassen",
        protokoll,
    )
