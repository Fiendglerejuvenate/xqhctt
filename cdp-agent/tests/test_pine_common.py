"""`tools/pine_common.py` -- gemeinsame Editor-Mechanik, ohne echten Browser."""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_common


async def _no_sleep(_seconds: float) -> None:
    return None


def test_is_editor_open_true() -> None:
    client = ScriptedClient([{"ok": True, "open": True}])
    result = asyncio.run(pine_common.is_editor_open(client))
    assert result is True


def test_is_editor_open_false_bei_nicht_ok() -> None:
    client = ScriptedClient([{"ok": False, "reason": "exception"}])
    result = asyncio.run(pine_common.is_editor_open(client))
    assert result is False


def test_ensure_editor_open_klickt_nicht_wenn_schon_offen() -> None:
    """Kein zweiter Klick bei bereits offenem Editor (gemessen: der Button
    toggelt nicht) -- nur EIN evaluate()-Aufruf (is_editor_open)."""
    client = ScriptedClient([{"ok": True, "open": True}])

    result = asyncio.run(pine_common.ensure_editor_open(client, sleep=_no_sleep))

    assert result is True
    assert len(client.expressions) == 1


def test_ensure_editor_open_klickt_und_pollt_bis_offen() -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": False},  # Start: zu
            {"ok": True},  # Klick
            {"ok": True, "open": False},  # Poll 1: noch zu
            {"ok": True, "open": True},  # Poll 2: jetzt offen
        ]
    )

    result = asyncio.run(pine_common.ensure_editor_open(client, sleep=_no_sleep))

    assert result is True
    assert len(client.expressions) == 4


def test_ensure_editor_open_gibt_false_zurueck_nach_erschoepften_versuchen(monkeypatch) -> None:
    monkeypatch.setattr(pine_common, "OPEN_POLL_ATTEMPTS", 2)
    client = ScriptedClient(
        [
            {"ok": True, "open": False},
            {"ok": True},
            {"ok": True, "open": False},
            {"ok": True, "open": False},
        ]
    )

    result = asyncio.run(pine_common.ensure_editor_open(client, sleep=_no_sleep))

    assert result is False


def test_close_editor_ist_best_effort_bei_ausnahme() -> None:
    class RaisingClient:
        async def evaluate(self, *_args, **_kwargs):
            raise RuntimeError("Verbindung weg")

    result = asyncio.run(pine_common.close_editor(RaisingClient()))

    assert result["ok"] is False
    assert result["reason"] == "exception"


def test_close_editor_gibt_ergebnis_durch() -> None:
    client = ScriptedClient([{"ok": True, "closed": "clicked"}])
    result = asyncio.run(pine_common.close_editor(client))
    assert result == {"ok": True, "closed": "clicked"}


def test_get_binding_state_reicht_ergebnis_unveraendert_durch() -> None:
    """`get_binding_state` ist ein reiner Lesezugriff -- keine
    eigene Logik, nur `evaluate()` durchreichen."""
    client = ScriptedClient(
        [{"ok": True, "bound": True, "script_name": "zz_test", "script_title": "zz_test"}]
    )
    result = asyncio.run(pine_common.get_binding_state(client))
    assert result == {"ok": True, "bound": True, "script_name": "zz_test", "script_title": "zz_test"}
    assert len(client.expressions) == 1


# -- get_binding_state_stable (gemessener Hydration-Race) --------------------
#
# ASYMMETRISCH (Kontrollrunde 1, s. Docstring von `get_binding_state_stable`):
# `bound:true` ist selbstbelegend und wird SOFORT zurueckgegeben -- ein reiner
# Wertvergleich ("zwei gleiche Lesungen = stabil") waere fuer `bound:false`
# KEIN Beweis abgeschlossener Hydration, deshalb wird `false` erst nach dem
# VOLLEN Poll-Fenster akzeptiert.


def test_get_binding_state_stable_bound_true_sofort_ohne_bestaetigung() -> None:
    """`bound:true` ist selbstbelegend -- EIN Lesezugriff genuegt, keine
    zweite Bestaetigung noetig (anders als bei `bound:false`)."""
    reading = {"ok": True, "bound": True, "script_name": "zz_test", "script_title": "zz_test"}
    client = ScriptedClient([dict(reading)])

    result = asyncio.run(pine_common.get_binding_state_stable(client, sleep=_no_sleep))

    assert result == reading
    assert len(client.expressions) == 1


def test_get_binding_state_stable_bound_false_bleibt_unsicher_bis_true_erscheint() -> None:
    """Kernregression dieser Kontrollrunde: ZWEI FRUEHE UEBEREINSTIMMENDE
    `bound:false`-Lesungen duerfen NICHT als 'stabil' durchgehen -- ein reiner
    Wertvergleich haette hier faelschlich `false` zurueckgegeben, obwohl die
    Session tatsaechlich gebunden ist. Die Funktion pollt weiter, bis
    `bound:true` erscheint oder das Fenster ausgeschoepft ist."""
    client = ScriptedClient(
        [
            {"ok": True, "bound": False, "script_name": None, "script_title": None},  # 1. Lesung
            {"ok": True, "bound": False, "script_name": None, "script_title": None},  # 2. -- STIMMT mit 1. ueberein
            {"ok": True, "bound": False, "script_name": None, "script_title": None},  # 3. -- immer noch false
            {"ok": True, "bound": True, "script_name": "zz_test", "script_title": "zz_test"},  # 4. -- jetzt true
        ]
    )

    result = asyncio.run(pine_common.get_binding_state_stable(client, sleep=_no_sleep))

    assert result == {"ok": True, "bound": True, "script_name": "zz_test", "script_title": "zz_test"}
    assert len(client.expressions) == 4


def test_get_binding_state_stable_bound_false_ueber_volles_fenster_bleibt_false(monkeypatch) -> None:
    """Kippt der Zustand innerhalb des GESAMTEN Poll-Fensters nie auf `true`,
    liefert die Funktion `bound:false` (best effort, kein Fehler) -- genau
    dann ist die Session live tatsaechlich ungebunden, `pine_save.py` nimmt
    danach korrekt den Namensdialog-Zweig."""
    monkeypatch.setattr(pine_common, "BINDING_STATE_STABLE_POLL_ATTEMPTS", 3)
    reading = {"ok": True, "bound": False, "script_name": None, "script_title": None}
    client = ScriptedClient([dict(reading) for _ in range(4)])  # 1 Erstlesung + 3 Poll-Versuche

    result = asyncio.run(pine_common.get_binding_state_stable(client, sleep=_no_sleep))

    assert result == reading
    assert len(client.expressions) == 4


def test_get_binding_state_stable_reicht_nicht_ok_bei_erster_lesung_sofort_durch() -> None:
    """Ein Lesefehler (z. B. `facade_not_found`) bei der ERSTEN Lesung ist
    kein Timing-Race -- sofort durchreichen, nicht pollen. Gemessen (10
    frische Tab-Aufbauten, 30 Lesungen nach `ensure_editor_open()`): `ok:false`
    trat nach erfolgreichem Editor-Oeffnen kein einziges Mal auf -- `pine_
    save.py` behandelt es ohnehin als eigenen, tastendruckfreien
    Abbruchgrund (`binding_state_check_failed`)."""
    client = ScriptedClient([{"ok": False, "reason": "facade_not_found"}])

    result = asyncio.run(pine_common.get_binding_state_stable(client, sleep=_no_sleep))

    assert result == {"ok": False, "reason": "facade_not_found"}
    assert len(client.expressions) == 1


def test_get_binding_state_stable_reicht_nicht_ok_mitten_im_poll_sofort_durch() -> None:
    """`ok:false` MITTEN im Poll-Fenster (nach zunaechst `bound:false`) wird
    ebenfalls sofort durchgereicht, statt das Fenster weiter auszuschoepfen --
    `ok:false` fuehrt in `pine_save.py` bereits zu keinem Tastendruck, ein
    weiteres Warten haette keinen Sicherheitsgewinn, nur unnoetige Latenz."""
    client = ScriptedClient(
        [
            {"ok": True, "bound": False, "script_name": None, "script_title": None},
            {"ok": True, "bound": False, "script_name": None, "script_title": None},
            {"ok": False, "reason": "exception", "error": "boom"},
        ]
    )

    result = asyncio.run(pine_common.get_binding_state_stable(client, sleep=_no_sleep))

    assert result == {"ok": False, "reason": "exception", "error": "boom"}
    assert len(client.expressions) == 3


# -- click_compile_stable: wartender Klick -----------------------------------


def test_click_compile_stable_klickt_sofort_wenn_der_knopf_da_ist() -> None:
    """Kein Warten im Regelfall -- genau ein Versuch."""
    client = ScriptedClient([{"ok": True, "clicked": True}])

    result = asyncio.run(pine_common.click_compile_stable(client, sleep=_no_sleep))

    assert result == {"ok": True, "clicked": True}
    assert len(client.expressions) == 1


def test_click_compile_stable_wartet_den_voruebergehend_fehlenden_knopf_ab() -> None:
    """Der gemessene Fall: nach einem vorangegangenen Compile ist
    `[data-qa-id="add-script-to-chart"]` 1.63-2.27 s gar nicht im DOM. Vorher
    gab `pine_compile_and_add_to_chart` hier sofort auf; jetzt wird derselbe Baustein erneut
    gefragt, bis er klickt."""
    client = ScriptedClient(
        [
            {"ok": True, "clicked": False, "reason": "button_not_found"},
            {"ok": True, "clicked": False, "reason": "button_not_found"},
            {"ok": True, "clicked": False, "reason": "button_disabled"},
            {"ok": True, "clicked": True},
        ]
    )

    result = asyncio.run(pine_common.click_compile_stable(client, sleep=_no_sleep))

    assert result["clicked"] is True
    assert len(client.expressions) == 4
    assert set(client.expressions) == {pine_common.CLICK_COMPILE_EXPRESSION}


def test_click_compile_stable_gibt_nach_dem_vollen_fenster_ehrlich_auf() -> None:
    """Ein dauerhaft nicht klickbarer Knopf kostet das volle Fenster und
    meldet danach unveraendert `clicked:false` samt `reason` -- das Warten
    beschoenigt nichts."""
    attempts = 1 + pine_common.COMPILE_BUTTON_POLL_ATTEMPTS
    client = ScriptedClient([{"ok": True, "clicked": False, "reason": "button_disabled"}] * attempts)

    result = asyncio.run(pine_common.click_compile_stable(client, sleep=_no_sleep))

    assert result["clicked"] is False
    assert result["reason"] == "button_disabled"
    assert len(client.expressions) == attempts


def test_click_compile_stable_bricht_bei_ausnahme_sofort_ab_und_klickt_nicht_erneut() -> None:
    """`ok:false` ist eine andere Fehlerklasse: `attempted` kann bereits einen
    ausgeloesten Klick bedeuten -- ein zweiter Versuch wuerde doppelt
    kompilieren. Deshalb genau ein Aufruf."""
    client = ScriptedClient([{"ok": False, "reason": "exception", "error": "boom", "attempted": True}])

    result = asyncio.run(pine_common.click_compile_stable(client, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["attempted"] is True
    assert len(client.expressions) == 1


# `classify_binding_target()` -- trennt die Bindung an ein GESPEICHERTES
# Skript von der Bindung an einen nie gespeicherten Entwurf. Die drei
# Ausgaenge sind Schutzgitter-relevant: nur "draft" erlaubt den Aufrufern,
# einen Abbruch zu ueberspringen, "unknown" darf das NIE.


class _RaisingClient:
    """Laesst `evaluate()` werfen -- fuer den Fall 'Skriptliste nicht
    lesbar'. Der ScriptedClient wirft zwar auch, aber mit AssertionError bei
    leerem Skript; hier soll die Ausnahme der Messweg selbst sein."""

    def __init__(self) -> None:
        self.expressions: list[str] = []

    async def evaluate(self, expression: str, **_kwargs):
        self.expressions.append(expression)
        raise RuntimeError("Skriptliste nicht lesbar")


def _listing(*ids: str) -> dict:
    return {"ok": True, "scripts": [{"id": i, "code_name": f"code_{i}"} for i in ids]}


def test_classify_binding_target_findet_gespeichertes_skript() -> None:
    client = ScriptedClient([_listing("USER;aaa", "USER;bbb")])
    assert asyncio.run(pine_common.classify_binding_target(client, "USER;bbb")) == "saved"


def test_classify_binding_target_erkennt_entwurf_wenn_id_fehlt() -> None:
    """Die Liste fuehrt nur GESPEICHERTE Skripte -- fehlt die gebundene ID
    darin, kann es in der Cloud nichts geben, das ein Schreibvorgang
    beschaedigt."""
    client = ScriptedClient([_listing("USER;aaa", "USER;bbb")])
    assert asyncio.run(pine_common.classify_binding_target(client, "USER;entwurf")) == "draft"


def test_classify_binding_target_meldet_unknown_wenn_die_liste_nicht_ok_ist() -> None:
    """Kein Messwert ist NICHT "Entwurf" -- sonst wuerde ein
    fehlgeschlagener Lesezugriff ein Schutzgitter oeffnen."""
    client = ScriptedClient([{"ok": False, "error": "facade_not_found"}])
    assert asyncio.run(pine_common.classify_binding_target(client, "USER;egal")) == "unknown"


def test_classify_binding_target_meldet_unknown_wenn_der_lesezugriff_wirft() -> None:
    client = _RaisingClient()
    assert asyncio.run(pine_common.classify_binding_target(client, "USER;egal")) == "unknown"
    assert len(client.expressions) == 1


def test_classify_binding_target_meldet_unknown_ohne_script_id_und_liest_gar_nicht() -> None:
    """Ohne ID gibt es nichts nachzuschlagen -- und kein Roundtrip wird
    verschwendet."""
    client = ScriptedClient([])
    assert asyncio.run(pine_common.classify_binding_target(client, None)) == "unknown"
    assert client.expressions == []
