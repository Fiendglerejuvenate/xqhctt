"""`tv_pine_open_chart_indicator_source` ohne echten Browser.

Geprueft wird die Python-Entscheidungslogik am Anker: welche gemessene
Legenden-Struktur zum Klick fuehrt, welche zur ABSAGE -- und dass eine
Absage nachweislich KEINEN Mausklick absetzt. Der Nachweis laeuft ueber
`LegendClient.calls`: dort landen die `Input.dispatchMouseEvent`-Aufrufe von
`cdp.keyboard`. Eine Liste ohne `mousePressed` ist damit ein gemessener
Beleg, keine Behauptung.

Ob die JS-Sonde am echten TradingView dieselben Werte liefert, beweist kein
Unit-Test -- dafuer gibt es den Live-Nachweis ueber die CLI.
"""

from __future__ import annotations

import asyncio
from typing import Optional

import pytest

from tools import menu_icons, pine_chart_source, pine_legend_anchor

from legend_source_button_fixture import (
    DELETE_ICON_PATH,
    OPEN_SOURCE_ENTITY_ID,
    OPEN_SOURCE_PINE_ID,
    PROTECTED_ENTITY_ID,
    SOURCE_ICON_PATH,
    legend_probe,
    legend_probe_geschuetzt,
    legend_probe_ohne_hover,
)

QUELLTEXT = "//@version=5\nindicator('Fair Value Gap [LuxAlgo]')\nplot(close)\n"


class LegendClient:
    """Client-Attrappe, die ihre Antwort am INHALT des JS-Bausteins waehlt.

    Reihenfolgebasiert (`ScriptedClient`) taugt hier nicht: das Werkzeug
    pollt an drei Stellen, die Zahl der Lesungen steht also nicht fest. Die
    Legenden-Messungen kommen dagegen als Liste -- eine je Anfahrt, die
    letzte gilt weiter.
    """

    def __init__(
        self,
        probes: list,
        *,
        bound: bool = False,
        unsaved: bool = False,
        bound_script_id: Optional[str] = None,
        binding_nach_klick: Optional[str] = OPEN_SOURCE_PINE_ID,
        dialog_offen: bool = False,
    ) -> None:
        self._probes = list(probes)
        self._bound = bound
        self._unsaved = unsaved
        self._bound_script_id = bound_script_id
        self._binding_nach_klick = binding_nach_klick
        self._dialog_offen = dialog_offen
        self.geklickt = False
        self.expressions: list[str] = []
        self.calls: list[tuple[str, Optional[dict]]] = []

    async def evaluate(self, expression: str, **_kwargs):
        self.expressions.append(expression)
        if "legend-pine-action" in expression:
            probe = self._probes[0]
            if len(self._probes) > 1:
                self._probes.pop(0)
            return probe
        if "open: m !== null" in expression:
            return {"ok": True, "open": True}
        if "getRawOptions" in expression:
            return {"ok": True, "read_only": True}
        if "m.editor.getValue()" in expression:
            return {
                "ok": True,
                "source": QUELLTEXT,
                "length": len(QUELLTEXT),
                "line_count": QUELLTEXT.count("\n") + 1,
            }
        if "scriptIdPart" in expression:
            if self.geklickt and self._binding_nach_klick is not None:
                return {
                    "ok": True,
                    "bound": True,
                    "script_id": self._binding_nach_klick,
                    "script_name": "Fair Value Gap [LuxAlgo] von LuxAlgo",
                    "script_title": None,
                }
            return {
                "ok": True,
                "bound": self._bound,
                "script_id": self._bound_script_id,
                "script_name": "Test-Strategie" if self._bound else "Unbenanntes Skript",
                "script_title": "Test-Strategie" if self._bound else None,
            }
        if "pine-script-save-button" in expression:
            return {"ok": True, "title": "Test-Strategie", "unsaved": self._unsaved, "dialog_open": False}
        if "warning-dialog" in expression:
            return {
                "ok": True,
                "present": self._dialog_offen,
                "dialog_type": "warning-dialog" if self._dialog_offen else None,
            }
        raise AssertionError(f"LegendClient: kein Zweig fuer {expression[:80]!r}")

    async def call(self, method: str, params: Optional[dict] = None, **_kwargs) -> dict:
        self.calls.append((method, params))
        if params and params.get("type") == "mousePressed":
            self.geklickt = True
        return {}


async def _kein_schlaf(_seconds: float) -> None:
    """Poll-Schleifen ohne Wartezeit -- die Tests messen Entscheidungen,
    keine Zeitfenster."""
    return None


def _lauf(client, monkeypatch, indicator_id: str = OPEN_SOURCE_ENTITY_ID) -> dict:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_chart_source, "resolve_chart_client", fake_resolver)
    return asyncio.run(
        pine_chart_source.pine_open_chart_indicator_source({"indicator_id": indicator_id}, sleep=_kein_schlaf)
    )


def _mousedown_zahl(client) -> int:
    return len([p for _m, p in client.calls if p and p.get("type") == "mousePressed"])


# -- Waechter: Fixture gegen Produktionskonstante ------------------------------


def test_fixture_pfad_ergibt_die_produktionssignatur() -> None:
    """Der gemessene Icon-Pfad MUSS die Konstante ergeben, gegen die das
    Werkzeug live sucht. Schlaegt das fehl, pruefen alle anderen Tests
    dieser Datei an einem Phantom vorbei -- und niemand merkt es."""
    assert menu_icons.icon_signature(SOURCE_ICON_PATH) == pine_legend_anchor.SOURCE_ICON_SIGNATURE


def test_papierkorb_pfad_ergibt_eine_ANDERE_signatur() -> None:
    """Gegenprobe: waeren beide Signaturen gleich, koennte kein Test der
    Datei den Fehlgriff auf den Nachbarn ueberhaupt zeigen."""
    assert menu_icons.icon_signature(DELETE_ICON_PATH) != pine_legend_anchor.SOURCE_ICON_SIGNATURE


# -- Der Anker, reine Bewertung ------------------------------------------------


def test_anker_trifft_das_quellcode_icon() -> None:
    status, detail = pine_legend_anchor.evaluate_probe(legend_probe(), OPEN_SOURCE_ENTITY_ID)
    assert status == "ok"
    assert detail["click_x"] == 281.0
    assert detail["pine_id"] == OPEN_SOURCE_PINE_ID


def test_klickpunkt_liegt_in_keinem_nachbarrechteck() -> None:
    """Die gemessene Lage selbst: 281 liegt zwischen Einstellungen (239-267)
    und Entfernen (295-323)."""
    probe = legend_probe()
    for nachbar in probe["neighbours"]:
        assert not pine_legend_anchor._point_in_rect(probe["click_x"], probe["click_y"], nachbar)


def test_veraenderte_signatur_sagt_ab_statt_den_nachbarn_zu_treffen() -> None:
    """TradingView zeichnet das Icon neu ODER `data-qa-id` bezeichnet etwas
    anderes: an derselben Stelle liegt jetzt der Papierkorb. Absage."""
    probe = legend_probe(icon_path=DELETE_ICON_PATH)
    status, detail = pine_legend_anchor.evaluate_probe(probe, OPEN_SOURCE_ENTITY_ID)
    assert status == "source_icon_signature_mismatch"
    assert detail["expected_signature"] == pine_legend_anchor.SOURCE_ICON_SIGNATURE
    assert detail["measured_signature"] == menu_icons.icon_signature(DELETE_ICON_PATH)


def test_treffer_in_einer_anderen_zeile_sagt_ab() -> None:
    probe = legend_probe(hit_entity_id="kBqnrR")
    status, _detail = pine_legend_anchor.evaluate_probe(probe, OPEN_SOURCE_ENTITY_ID)
    assert status == "click_target_mismatch"


def test_treffer_auf_dem_papierkorb_sagt_ab() -> None:
    probe = legend_probe(hit_qa_id="legend-delete-action")
    status, _detail = pine_legend_anchor.evaluate_probe(probe, OPEN_SOURCE_ENTITY_ID)
    assert status == "click_target_mismatch"


def test_klickpunkt_im_nachbarrechteck_sagt_ab() -> None:
    """Rueckt TradingView die Knoepfe zusammen, ueberlappen die Rechtecke --
    dann wird nicht geklickt, auch wenn die Trefferprobe stimmt."""
    probe = legend_probe(button_rect={"x": 290.0, "y": 119.0, "w": 28.0, "h": 22.0})
    status, detail = pine_legend_anchor.evaluate_probe(probe, OPEN_SOURCE_ENTITY_ID)
    assert status == "click_target_overlaps_neighbour"
    assert detail["neighbour_qa_id"] == "legend-delete-action"


def test_geschuetztes_skript_hat_kein_quellcode_icon() -> None:
    status, detail = pine_legend_anchor.evaluate_probe(legend_probe_geschuetzt(), PROTECTED_ENTITY_ID)
    assert status == "source_button_not_available"
    assert detail["measured_rect"]["w"] == 0.0


def test_unbekannte_indicator_id_meldet_die_gefundenen_zeilen() -> None:
    probe = {"ok": True, "found": False, "row_count": 4, "entity_ids": ["nAALGd", "kBqnrR"]}
    status, detail = pine_legend_anchor.evaluate_probe(probe, "XXXXXX")
    assert status == "indicator_not_in_legend"
    assert detail["legend_entity_ids"] == ["nAALGd", "kBqnrR"]


def test_ohne_hover_ist_der_treffer_die_chart_leinwand() -> None:
    """Der Zustand, den der Hover aufloest -- und der einzige, bei dem das
    Werkzeug einen zweiten Versuch unternimmt."""
    status, _detail = pine_legend_anchor.evaluate_probe(legend_probe_ohne_hover(), OPEN_SOURCE_ENTITY_ID)
    assert status == "click_target_mismatch"


# -- Das Werkzeug: klickt es, und wann klickt es NICHT? ------------------------


def test_erfolgsfall_klickt_genau_einmal_und_liefert_den_quelltext(monkeypatch) -> None:
    client = LegendClient([legend_probe_ohne_hover(), legend_probe()])
    result = _lauf(client, monkeypatch)

    assert result["ok"] is True
    assert result["data"]["source"] == QUELLTEXT
    assert result["data"]["length"] == len(QUELLTEXT)
    assert result["data"]["pine_id"] == OPEN_SOURCE_PINE_ID
    assert result["data"]["read_only"] is True
    assert _mousedown_zahl(client) == 1
    # Der Klick landet auf der gemessenen Mitte des Quellcode-Icons.
    gedrueckt = [p for _m, p in client.calls if p and p.get("type") == "mousePressed"][0]
    assert (gedrueckt["x"], gedrueckt["y"]) == (281.0, 130.0)


def test_veraenderte_signatur_setzt_KEINEN_klick_ab(monkeypatch) -> None:
    """Das Kernversprechen dieses Werkzeugs: lieber gar nichts als der Nachbar."""
    client = LegendClient([legend_probe(icon_path=DELETE_ICON_PATH)])
    result = _lauf(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "source_icon_signature_mismatch"
    assert _mousedown_zahl(client) == 0


def test_geschuetztes_skript_setzt_KEINEN_klick_ab(monkeypatch) -> None:
    client = LegendClient([legend_probe_geschuetzt()])
    result = _lauf(client, monkeypatch, indicator_id=PROTECTED_ENTITY_ID)

    assert result["ok"] is False
    assert result["status"] == "source_button_not_available"
    assert _mousedown_zahl(client) == 0


def test_hover_hilft_nicht_dann_absage_ohne_klick(monkeypatch) -> None:
    """Der Hover laeuft ins Leere (Editor verdeckt die Zeile o. ae.): nach
    dem Poll-Fenster wird abgesagt, nicht blind geklickt."""
    client = LegendClient([legend_probe_ohne_hover()])
    result = _lauf(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "click_target_mismatch"
    assert _mousedown_zahl(client) == 0
    # Die Maus wurde bewegt (Hover-Versuch), aber nie gedrueckt.
    assert any(p and p.get("type") == "mouseMoved" for _m, p in client.calls)


def test_gebundene_session_mit_entwurf_bricht_ohne_klick_ab(monkeypatch) -> None:
    client = LegendClient(
        [legend_probe()],
        bound=True,
        unsaved=True,
        bound_script_id="USER;aaaaaaaabbbbbbbbccccccccdddddddd",
    )
    result = _lauf(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_in_editor"
    assert result["data"]["bound_script_name"] == "Test-Strategie"
    assert _mousedown_zahl(client) == 0
    # Die Legende wurde gar nicht erst gemessen -- der Schutz greift davor.
    assert not any("legend-pine-action" in e for e in client.expressions)


def test_ungebundener_entwurf_wird_gemeldet_statt_still_verworfen(monkeypatch) -> None:
    client = LegendClient([legend_probe_ohne_hover(), legend_probe()], bound=False, unsaved=True)
    result = _lauf(client, monkeypatch)

    assert result["ok"] is True
    assert result["data"]["discarded_draft"] == QUELLTEXT
    assert result["warnings"]


def test_offener_speichern_dialog_bricht_ohne_klick_ab(monkeypatch) -> None:
    client = LegendClient([legend_probe()], dialog_offen=True)
    result = _lauf(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_dialog_already_open"
    assert _mousedown_zahl(client) == 0


def test_bindung_wechselt_nicht_ist_fehlschlag_statt_fremdem_quelltext(monkeypatch) -> None:
    """Nach dem Klick zeigt der Editor ein anderes Skript: kein ok:true mit
    einem Quelltext, der zu etwas anderem gehoert."""
    client = LegendClient([legend_probe_ohne_hover(), legend_probe()], binding_nach_klick="USER;irgendwas")
    result = _lauf(client, monkeypatch)

    assert result["ok"] is False
    assert result["status"] == "editor_not_bound_to_indicator"
    assert result["data"]["bound_script_id"] == "USER;irgendwas"


@pytest.mark.parametrize("indicator_id", [None, "", "   "])
def test_fehlende_indicator_id_ist_invalid_parameter(indicator_id) -> None:
    overrides = {} if indicator_id is None else {"indicator_id": indicator_id}
    result = asyncio.run(pine_chart_source.pine_open_chart_indicator_source(overrides))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"
