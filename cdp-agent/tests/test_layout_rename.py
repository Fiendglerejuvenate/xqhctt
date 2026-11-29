# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""`layout_rename` -- Kontraktform, Verweigerungslogik und Aufraeumen ohne
echten Browser. Ob der Menuepunkt in der laufenden Seite wirklich klickt und
TradingView den Namen uebernimmt, beweist erst der Live-Nachweis.

Reihenfolge der `evaluate()`-Aufrufe im Erfolgsfall, die `ScriptedClient`
hier nachbildet: (1) Bindungszustand, (2) Menuepruefung VOR dem Klick,
(3) Menue oeffnen, (4) Menueeintraege lesen, (5) Eintrag ueber Icon-Pfad
klicken, (6) Dialogzustand, (7) Namen tippen, (8) Dialogzustand erneut
(Feldwert bestaetigen), (9) Dialog bestaetigen, (10) Bindungszustand erneut
(Wirkungsnachweis), (11) `layout_list` als Zweitbeleg.

Ein frueher Abbruch darf nichts davon danach mehr aufrufen -- genau das
pruefen die `client.expressions`-Laengen."""

from __future__ import annotations

import asyncio
import hashlib

import pytest
from conftest import ScriptedClient

from tools import layout_rename

# Der ECHTE Icon-Vektorpfad des "Umbenennen..."-Eintrags, am 18.08.2026 aus
# dem laufenden Layout-Menue ausgelesen -- bitgleich mit dem Pine-Titelmenue
# (31.07.2026). Nicht nachgebaut: seine SHA1-Kurzsignatur MUSS
# `RENAME_ICON_SIGNATURE` ergeben, sonst prueft dieser Test an der
# Produktionskonstante vorbei.
RENAME_ICON_PATH = (
    "M16.73 6.56a2.5 2.5 0 0 1 3.54 0l1.17 1.17a2.5 2.5 0 0 1 0 3.54l-.59.58-9 9-1 1-.14.15H6v-4.7l.15-.15 1-1 9-9 "
    ".58-.59Zm2.83.7a1.5 1.5 0 0 0-2.12 0l-.23.24 3.29 3.3.23-.24a1.5 1.5 0 0 0 0-2.12l-1.17-1.17Zm.23 4.24L16.5 "
    "8.2l-8.3 8.3 3.3 3.3 8.3-8.3Zm-9 9L7.5 17.2l-.5.5V21h3.3l.5-.5Z"
)

BINDING = {"ok": True, "layout_id": 123456789, "slug": "qRsTuVwX", "name": "zweites Testlayout", "has_changes": False}
BINDING_RENAMED = {**BINDING, "name": "umbenanntes Testlayout"}
MENU_ZU = {"ok": True, "container_count": 0, "entries": []}
MENU_OFFEN_FREMD = {"ok": True, "container_count": 2, "entries": []}
OK = {"ok": True}
DIALOG_OFFEN = {"ok": True, "present": True, "save_disabled": True, "input_value": "zweites Testlayout"}
DIALOG_GEFUELLT = {"ok": True, "present": True, "save_disabled": False, "input_value": "umbenanntes Testlayout"}
LISTE_NEU = {"ok": True, "layouts": [{"id": 123456789, "name": "umbenanntes Testlayout", "url": "qRsTuVwX"}]}
LISTE_ALT = {"ok": True, "layouts": [{"id": 123456789, "name": "zweites Testlayout", "url": "qRsTuVwX"}]}


def _menu(rename_count: int = 1, disabled: bool = False) -> dict:
    """Antwort von `layout_menu_items` -- die Nachbareintraege tragen bewusst
    andere Icon-Pfade, damit ein Treffer etwas bedeutet. Die letzten beiden
    bilden die 'Kuerzlich verwendet'-Zeilen nach, die sich untereinander EINE
    Signatur teilen (gemessen)."""
    entries = [
        {"index": 0, "icon_path": "", "key_shortcuts": "Ctrl+S", "disabled": True},
        {"index": 1, "icon_path": "M0 0h2", "key_shortcuts": None, "disabled": False},
    ]
    for i in range(rename_count):
        entries.append(
            {"index": 2 + i, "icon_path": RENAME_ICON_PATH, "key_shortcuts": None, "disabled": disabled}
        )
    entries.append({"index": 90, "icon_path": "M0 0h9", "key_shortcuts": None, "disabled": False})
    entries.append({"index": 91, "icon_path": "M0 0h9", "key_shortcuts": None, "disabled": False})
    return {"ok": True, "container_count": 1, "entries": entries}


ERFOLGSSKRIPT = [
    BINDING,
    MENU_ZU,
    OK,
    _menu(),
    OK,
    DIALOG_OFFEN,
    OK,
    DIALOG_GEFUELLT,
    OK,
    BINDING_RENAMED,
    LISTE_NEU,
]


async def _kein_schlaf(_seconds: float) -> None:
    return None


@pytest.fixture(autouse=True)
def _ein_versuch_je_poll(monkeypatch) -> None:
    """Ein Blick statt zwoelf: die Tests messen die Logik, nicht die Geduld."""
    monkeypatch.setattr(layout_rename, "POLL_ATTEMPTS", 1)
    monkeypatch.setattr(layout_rename, "LIST_POLL_ATTEMPTS", 1)


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(layout_rename, "resolve_chart_client", fake_resolver)


def _fail_if_called(monkeypatch) -> None:
    async def fail(*_args, **_kwargs):
        raise AssertionError("resolve_chart_client haette hier nicht aufgerufen werden duerfen")

    monkeypatch.setattr(layout_rename, "resolve_chart_client", fail)


def _lauf(client, overrides: dict) -> dict:
    return asyncio.run(layout_rename.layout_rename(overrides, sleep=_kein_schlaf))


# -- Waechter: Fixture gegen Produktionskonstante -----------------------------


def test_der_gemessene_icon_pfad_ergibt_die_produktionssignatur() -> None:
    """Ohne diesen Waechter koennte die Fixture beliebig sein und alle
    Menue-Tests wuerden an der echten Konstante vorbeipruefen."""
    assert hashlib.sha1(RENAME_ICON_PATH.encode("utf-8")).hexdigest()[:12] == layout_rename.RENAME_ICON_SIGNATURE


# -- Grundvalidierung ---------------------------------------------------------


def test_leerer_name_wird_ohne_browserzugriff_abgelehnt(monkeypatch) -> None:
    _fail_if_called(monkeypatch)

    result = asyncio.run(layout_rename.layout_rename({"new_name": "   "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


def test_leerer_identifier_wird_ohne_browserzugriff_abgelehnt(monkeypatch) -> None:
    _fail_if_called(monkeypatch)

    result = asyncio.run(layout_rename.layout_rename({"new_name": "neu", "identifier": " "}))

    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Bindung: erst wissen, worauf man zielt -----------------------------------


def test_bricht_ab_wenn_bindungszustand_nicht_lesbar(monkeypatch) -> None:
    client = ScriptedClient([{"ok": False, "reason": "save_chart_service_meta_not_found"}])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "binding_state_check_failed"
    assert len(client.expressions) == 1


def test_bricht_ab_wenn_chart_an_kein_layout_gebunden_ist(monkeypatch) -> None:
    client = ScriptedClient([{"ok": True, "layout_id": None, "slug": None, "name": None}])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "chart_not_bound_to_layout"
    assert len(client.expressions) == 1


def test_bricht_ab_wenn_identifier_nicht_zur_bindung_passt(monkeypatch) -> None:
    """Kein Menue geht auf, wenn der Chart an einem anderen Layout haengt."""
    client = ScriptedClient([BINDING])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu", "identifier": "aBcDeFgH"})

    assert result["ok"] is False
    assert result["status"] == "bound_to_different_layout"
    assert result["data"]["bound_slug"] == "qRsTuVwX"
    assert len(client.expressions) == 1


def test_identifier_ueber_namen_case_insensitiv_passt(monkeypatch) -> None:
    client = ScriptedClient(list(ERFOLGSSKRIPT))
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "umbenanntes Testlayout", "identifier": "ZWEITES TESTLAYOUT"})

    assert result["ok"] is True, result


# -- Zielzustand schon erreicht ----------------------------------------------


def test_gleicher_name_aendert_nichts_und_meldet_das(monkeypatch) -> None:
    client = ScriptedClient([BINDING])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "zweites Testlayout"})

    assert result["ok"] is True
    assert result["status"] == "name_unchanged"
    assert result["side_effects"] == []
    assert len(client.expressions) == 1


# -- Fremdes Menue: nicht hineinklicken --------------------------------------


def test_bricht_ab_wenn_bereits_ein_menue_offen_steht(monkeypatch) -> None:
    """Der Menueknopf schaltet um -- ein Klick auf ein offenes Popup wuerde es
    schliessen, und es koennte das Menue des Nutzers sein."""
    client = ScriptedClient([BINDING, MENU_OFFEN_FREMD])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "menu_already_open"
    assert len(client.expressions) == 2


def test_bricht_ab_wenn_das_menue_nach_dem_klick_nicht_erscheint(monkeypatch) -> None:
    client = ScriptedClient([BINDING, MENU_ZU, OK, MENU_ZU, OK])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "menu_not_open"


# -- Der Eintrag selbst -------------------------------------------------------


def test_bricht_ab_wenn_die_icon_signatur_fehlt(monkeypatch) -> None:
    """Ein neu gezeichnetes Icon fuehrt zu 'nicht gefunden', nicht zu einem
    Fehlgriff auf die Nachbarzeile."""
    ohne = {"ok": True, "container_count": 1, "entries": [{"index": 0, "icon_path": "M0 0h1", "disabled": False}]}
    client = ScriptedClient([BINDING, MENU_ZU, OK, ohne, OK])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "rename_item_not_found"
    assert result["data"]["expected_icon_signature"] == layout_rename.RENAME_ICON_SIGNATURE


def test_bricht_ab_wenn_die_signatur_mehrfach_vorkommt(monkeypatch) -> None:
    client = ScriptedClient([BINDING, MENU_ZU, OK, _menu(rename_count=2), OK])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "rename_item_ambiguous"


def test_bricht_ab_wenn_der_eintrag_ausgegraut_ist(monkeypatch) -> None:
    client = ScriptedClient([BINDING, MENU_ZU, OK, _menu(disabled=True), OK])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "rename_item_disabled"


def test_raeumt_nach_einem_fehlschlag_auf(monkeypatch) -> None:
    """Nach dem Abbruch wird der Dialog abgebrochen UND Escape gedrueckt --
    sonst bleibt das Menue des Nutzers offen stehen."""
    client = ScriptedClient([BINDING, MENU_ZU, OK, _menu(rename_count=0), OK])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert any(method == "Input.dispatchKeyEvent" for method, _ in client.calls)


# -- Dialog -------------------------------------------------------------------


def test_bricht_ab_wenn_der_dialog_nicht_aufgeht(monkeypatch) -> None:
    zu = {"ok": True, "present": False}
    client = ScriptedClient([BINDING, MENU_ZU, OK, _menu(), OK, zu, OK])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "neu"})

    assert result["ok"] is False
    assert result["status"] == "rename_dialog_not_open"


def test_bestaetigt_nicht_wenn_das_feld_den_namen_nicht_traegt(monkeypatch) -> None:
    """Sonst wuerde der alte Name bestaetigt -- ein stiller Fehlgriff."""
    falsch = {"ok": True, "present": True, "save_disabled": False, "input_value": "etwas_anderes"}
    client = ScriptedClient([BINDING, MENU_ZU, OK, _menu(), OK, DIALOG_OFFEN, OK, falsch, OK])
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "umbenanntes Testlayout"})

    assert result["ok"] is False
    assert result["status"] == "dialog_value_not_confirmed"
    assert result["data"]["measured"] == "etwas_anderes"


# -- Wirkungsnachweis ---------------------------------------------------------


def test_meldet_keinen_erfolg_wenn_die_bindung_den_alten_namen_behaelt(monkeypatch) -> None:
    client = ScriptedClient(
        [BINDING, MENU_ZU, OK, _menu(), OK, DIALOG_OFFEN, OK, DIALOG_GEFUELLT, OK, BINDING, OK]
    )
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "umbenanntes Testlayout"})

    assert result["ok"] is False
    assert result["status"] == "rename_not_verified"
    assert result["data"]["measured_name"] == "zweites Testlayout"


def test_erfolgsfall_meldet_nebenwirkung_und_beide_namen(monkeypatch) -> None:
    client = ScriptedClient(list(ERFOLGSSKRIPT))
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "umbenanntes Testlayout"})

    assert result["ok"] is True, result
    assert result["status"] == "ok"
    assert result["data"]["previous_name"] == "zweites Testlayout"
    assert result["data"]["new_name"] == "umbenanntes Testlayout"
    assert result["data"]["layout"]["slug"] == "qRsTuVwX"
    assert result["data"]["list_confirmed"] is True
    assert "layout_in_cloud_umbenannt" in result["side_effects"]


def test_nachhinkende_liste_ist_kein_fehlschlag_sondern_eine_warnung(monkeypatch) -> None:
    """Gemessen fuer `layout_save`: getSavedCharts() zeigt einen frischen
    Schreibvorgang nicht immer sofort. Der Erfolg haengt am Bindungszustand."""
    skript = list(ERFOLGSSKRIPT[:-1]) + [LISTE_ALT]
    client = ScriptedClient(skript)
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "umbenanntes Testlayout"})

    assert result["ok"] is True, result
    assert result["data"]["list_confirmed"] is False
    assert result["warnings"]


def test_unlesbare_liste_laesst_den_beleg_offen_statt_ihn_zu_erfinden(monkeypatch) -> None:
    skript = list(ERFOLGSSKRIPT[:-1]) + [{"ok": False, "error": "getSavedCharts nicht verfuegbar"}]
    client = ScriptedClient(skript)
    _patch_resolver(monkeypatch, client)

    result = _lauf(client, {"new_name": "umbenanntes Testlayout"})

    assert result["ok"] is True, result
    assert result["data"]["list_confirmed"] is None
