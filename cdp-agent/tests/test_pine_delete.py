# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`pine_delete_script` ohne echten Browser -- die Gitter vor dem endgueltigen Klick.

Kernmine: Loeschen ist unumkehrbar, TradingView haelt keinen Papierkorb vor.
Drei Stellen muessen abbrechen, OHNE dass irgendetwas geklickt wird: fehlende
Bestaetigung, mehrdeutiger Name, und eine Rueckfrage, die ein ANDERES Skript
nennt (dann wird ausdruecklich `no-btn` geklickt, nicht `yes-btn`).
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_delete

TARGET_ID = "USER;aaa111"


def _scripts(*namen: str) -> list[dict]:
    # Feldnamen der Liste sind `editor_name`/`code_name` (vorher
    # `name`/`title`) -- s. cdp/js/pine_scripts_list.js.
    return [
        {"id": f"USER;{n}", "editor_name": n, "code_name": n, "version": "1.0", "modified": 1} for n in namen
    ]


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_delete, "resolve_chart_client", fake_resolver)

    async def fake_ensure_editor_open(_client, *, sleep=None):
        return True

    monkeypatch.setattr(pine_delete.pine_common, "ensure_editor_open", fake_ensure_editor_open)


async def _no_sleep(_seconds: float) -> None:
    return None


def test_ohne_confirm_wird_nichts_geklickt(monkeypatch) -> None:
    client = ScriptedClient([])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "confirmation_required"
    assert client.expressions == [], "ohne Bestaetigung darf nicht einmal gelesen werden"


def test_unbekanntes_skript_bricht_ab(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "scripts": _scripts("ein_anderes")}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "script_not_found"


def test_loeschen_adressiert_den_editor_namen_nicht_den_code_namen(monkeypatch) -> None:
    """Regression: `tv_pine_delete_script` loescht ueber den EDITOR-Namen (den
    Bibliothekseintrag). Ein Skript, dessen CODE-Name zufaellig passt, ist
    NICHT gemeint -- sonst loescht ein Aufruf das falsche Skript.

    Der Test wacht ueber die Umbenennung der Listenfelder auf
    `editor_name`/`code_name`: liest `pine_delete` versehentlich wieder das
    Code-Namen-Feld (oder ein nicht mehr existierendes `name`), faellt er hier
    auf. Beim Umbau war genau das der stille Bruch -- die alten Fixtures
    lieferten noch `name` und hielten den Fehlgriff gruen."""
    scripts = [
        {"id": "USER;falsch", "editor_name": "ganz_anders", "code_name": "zz_test_ziel", "version": "1.0", "modified": 1},
    ]
    client = ScriptedClient([{"ok": True, "scripts": scripts}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_ziel", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "script_not_found"
    assert client.calls == []  # kein Klick -- nichts geloescht


def test_zwei_gleichnamige_skripte_brechen_ab_statt_zu_raten(monkeypatch) -> None:
    """Im Bestand des Nutzers gibt es solche Paare -- welches gemeint
    ist, entscheidet dieses Tool nicht."""
    scripts = _scripts("ein_anderes")
    scripts.append(
        {"id": "USER;doppelt_1", "editor_name": "zz_test_weg", "code_name": "a", "version": "1.0", "modified": 1}
    )
    scripts.append(
        {"id": "USER;doppelt_2", "editor_name": "zz_test_weg", "code_name": "b", "version": "1.0", "modified": 1}
    )
    client = ScriptedClient([{"ok": True, "scripts": scripts}])
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "ambiguous_script"
    assert len(result["data"]["matches"]) == 2
    assert client.calls == []


def test_rueckfrage_mit_fremdem_namen_klickt_no_btn(monkeypatch) -> None:
    """Kernmine: nennt TradingViews Rueckfrage ein anderes Skript, wird
    abgebrochen -- und zwar aktiv ueber `no-btn`, nicht durch Wegsehen."""
    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_weg", "ein_anderes")},  # Vorab-Listing
            {"ok": True, "present": True},  # Oeffnen-Dialog steht schon
            {"ok": True, "typed": True},  # Suche
            {"ok": True, "clicked": True, "name": "zz_test_weg"},  # Entfernen geklickt
            {"ok": True, "present": True, "text": 'Dies wird Ihr Script "ein_ganz_anderes" permanent loeschen'},
            {"ok": True, "clicked": "no-btn"},  # Abbruch
            {"ok": True, "closed": "clicked"},  # Dialog zu
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "confirm_dialog_names_other_script"
    assert "no-btn" in str(client.expressions[-2]), "es muss aktiv abgebrochen werden"


def test_erfolg_verlangt_verschwundene_id_und_bestand_minus_eins(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_weg", "ein_anderes")},
            {"ok": True, "present": True},
            {"ok": True, "typed": True},
            {"ok": True, "clicked": True, "name": "zz_test_weg"},
            {"ok": True, "present": True, "text": 'Dies wird Ihr Script "zz_test_weg" permanent loeschen'},
            {"ok": True, "clicked": "yes-btn"},
            {"ok": True, "scripts": _scripts("ein_anderes")},  # Verifikation
            {"ok": True, "closed": "clicked"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "deleted"
    assert result["data"]["before_count"] == 2
    assert result["data"]["after_count"] == 1
    assert "pine_skript_geloescht" in result["side_effects"]


def test_bestand_passt_nicht_gilt_nicht_als_sauberer_erfolg(monkeypatch) -> None:
    """Die Ziel-ID ist weg, aber es fehlen ZWEI Eintraege -- das meldet das
    Tool, statt einen glatten Erfolg zu behaupten."""
    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_weg", "ein_anderes", "und_noch_eins")},
            {"ok": True, "present": True},
            {"ok": True, "typed": True},
            {"ok": True, "clicked": True, "name": "zz_test_weg"},
            {"ok": True, "present": True, "text": 'Script "zz_test_weg" permanent loeschen'},
            {"ok": True, "clicked": "yes-btn"},
            {"ok": True, "scripts": _scripts("ein_anderes")},
            {"ok": True, "closed": "clicked"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unexpected_script_count"


# --- Die gefilterte Trefferliste kommt verzoegert --------------------------
#
# Der Oeffnen-Dialog ist virtualisiert und baut nach dem Tippen in die Suche
# neu auf. Wer zu frueh liest, sieht eine Zeile OHNE `title` und haelt das
# Skript fuer abwesend. Live gemessen: `script_not_visible` mit
# `visible_names: [""]` fuer ein Skript, das nachweislich in der Bibliothek
# stand. Frueher entschied hier EIN Blick nach fester Frist.


def test_delete_findet_das_skript_auch_wenn_die_trefferliste_verzoegert_kommt(monkeypatch) -> None:
    """DER Fix: die ersten Leseversuche sehen die noch leere Zeile, erst der
    vierte trifft. Das ist ein Erfolg, kein `script_not_visible`."""
    noch_leer = {"ok": False, "reason": "script_not_visible", "matches": 0, "visible_names": [""]}
    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_weg", "ein_anderes")},
            {"ok": True, "present": True},
            {"ok": True, "typed": True},
            noch_leer,
            noch_leer,
            noch_leer,
            {"ok": True, "clicked": True, "name": "zz_test_weg"},  # jetzt ist die Zeile da
            {"ok": True, "present": True, "text": 'Dies wird Ihr Script "zz_test_weg" permanent loeschen'},
            {"ok": True, "clicked": "yes-btn"},
            {"ok": True, "scripts": _scripts("ein_anderes")},
            {"ok": True, "closed": "clicked"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "deleted"


def test_delete_gibt_nach_dem_vollen_fenster_ehrlich_auf_und_klickt_nicht(monkeypatch) -> None:
    """Gegenprobe: bleibt die Zeile ueber das GANZE Fenster leer, ist das
    Ergebnis unveraendert `script_not_visible` -- das Warten beschoenigt
    nichts, und geklickt wurde nie."""
    noch_leer = {"ok": False, "reason": "script_not_visible", "matches": 0, "visible_names": [""]}
    client = ScriptedClient(
        [
            {"ok": True, "scripts": _scripts("zz_test_weg", "ein_anderes")},
            {"ok": True, "present": True},
            {"ok": True, "typed": True},
        ]
        + [noch_leer] * pine_delete.SEARCH_POLL_ATTEMPTS
        + [{"ok": True, "closed": "clicked"}]  # Dialog wird im finally geschlossen
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_delete.pine_delete_script({"name": "zz_test_weg", "confirm": True}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "script_not_visible"
    assert result["data"]["search_poll_attempts"] == pine_delete.SEARCH_POLL_ATTEMPTS
    # Kein Bestaetigungs-Klick, kein yes-btn -- der gefaehrliche Teil wurde
    # nie erreicht.
    assert "pine_skript_geloescht" not in result["side_effects"]
