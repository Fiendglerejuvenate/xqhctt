# free signals: https://194-242-56-10.sslip.io/m/gh
"""Der sprachfreie Anker der Watchlist-Menueeintraege.

Der fruehere Weg verglich das `aria-label` gegen deutsche
Oberflaechentexte ("Liste löschen") und brach, sobald TradingView auf
Englisch steht. Diese Tests decken ab, was ihn ersetzt: Tastenkuerzel, wo
eines existiert, sonst die Icon-Signatur.
"""

from __future__ import annotations

from tools import menu_icons, watchlist_clear, watchlist_manage, watchlist_read

from watchlist_menu_fixture import (
    DELETE_ICON_PATH,
    LIST_ROW_ICON_PATH,
    NEW_LIST_ICON_PATH,
    OPEN_LISTS_ICON_PATH,
    watchlist_menu_listing,
)

# -- Waechter: Fixture gegen Produktionskonstante ------------------------------


def test_fixture_pfad_ergibt_die_produktionssignatur_loeschen() -> None:
    """Der gemessene Icon-Pfad MUSS die Konstante ergeben, gegen die
    `watchlist_clear` live sucht. Schlaegt das fehl, pruefen alle anderen
    Tests dieser Gruppe an einem Phantom vorbei -- und niemand merkt es."""
    assert menu_icons.icon_signature(DELETE_ICON_PATH) == watchlist_clear.DELETE_LIST_ICON_SIGNATURE


def test_fixture_pfad_ergibt_die_produktionssignatur_neue_liste() -> None:
    assert menu_icons.icon_signature(NEW_LIST_ICON_PATH) == watchlist_manage.NEW_LIST_ICON_SIGNATURE


def test_fixture_traegt_das_gemessene_tastenkuerzel() -> None:
    """Gegenstueck fuer den Eintrag, der ohne Icon-Signatur auskommt."""
    entries = watchlist_menu_listing()["entries"]
    treffer = [e for e in entries if e["key_shortcuts"] == watchlist_read.OPEN_LISTS_SHORTCUT]
    assert len(treffer) == 1
    assert treffer[0]["icon_path"] == OPEN_LISTS_ICON_PATH


# -- Auswahl -------------------------------------------------------------------


def test_auswahl_ueber_das_tastenkuerzel() -> None:
    entries = watchlist_menu_listing()["entries"]
    item, reason = watchlist_read.locate_menu_item(entries, shortcut="Shift+W")
    assert reason == "ok"
    assert item is not None
    assert item["icon_path"] == OPEN_LISTS_ICON_PATH


def test_auswahl_ueber_die_icon_signatur() -> None:
    entries = watchlist_menu_listing()["entries"]
    item, reason = watchlist_read.locate_menu_item(
        entries, icon=watchlist_clear.DELETE_LIST_ICON_SIGNATURE
    )
    assert reason == "ok"
    assert item is not None
    assert item["icon_path"] == DELETE_ICON_PATH


def test_fehlende_signatur_trifft_nicht_den_nachbarn() -> None:
    """TradingView zeichnet das Icon neu -> Fehlschlag ohne Klick. Der
    Nachbar von "Liste löschen" ist "Abschnitt hinzufügen", darunter steht
    "Neue Liste erstellen" -- ein Fehlgriff waere nicht harmlos."""
    entries = watchlist_menu_listing(drop=(DELETE_ICON_PATH,))["entries"]
    item, reason = watchlist_read.locate_menu_item(
        entries, icon=watchlist_clear.DELETE_LIST_ICON_SIGNATURE
    )
    assert item is None
    assert reason == "menu_item_not_found"


def test_ausgegrauter_eintrag_wird_nicht_geklickt() -> None:
    entries = watchlist_menu_listing(delete_disabled=True)["entries"]
    item, reason = watchlist_read.locate_menu_item(
        entries, icon=watchlist_clear.DELETE_LIST_ICON_SIGNATURE
    )
    assert item is None
    assert reason == "menu_item_disabled"


def test_geteilte_signatur_bricht_ab_statt_zu_raten() -> None:
    """Die Listenzeilen im Menue teilen sich einen Icon-Pfad -- jede
    Beobachtungsliste steht als eigene Zeile darin. Waer eine davon je das
    Ziel, muesste die Auswahl abbrechen statt die erste zu nehmen."""
    entries = watchlist_menu_listing()["entries"]
    item, reason = watchlist_read.locate_menu_item(
        entries, icon=menu_icons.icon_signature(LIST_ROW_ICON_PATH)
    )
    assert item is None
    assert reason == "menu_item_ambiguous"


def test_eintrag_ohne_icon_wird_abgewiesen() -> None:
    """"Liste teilen" traegt kein Icon. Sein leerer Pfad ergibt zwar eine
    Signatur (SHA1 des leeren Strings), taugt aber nicht zum Klicken --
    er wuerde auf jeden icon-losen Eintrag zugleich passen."""
    entries = watchlist_menu_listing()["entries"]
    item, reason = watchlist_read.locate_menu_item(entries, icon=menu_icons.icon_signature(""))
    assert item is None
    assert reason == "menu_item_without_icon"


def test_die_drei_ziele_sind_im_gemessenen_menue_eindeutig() -> None:
    """Prueft die Voraussetzung der ganzen Loesung an der vollstaendigen
    gemessenen Menuebelegung, nicht an einer auf Treffer zugeschnittenen
    Auswahl."""
    entries = watchlist_menu_listing()["entries"]
    for kriterium in (
        {"icon": watchlist_clear.DELETE_LIST_ICON_SIGNATURE},
        {"icon": watchlist_manage.NEW_LIST_ICON_SIGNATURE},
        {"shortcut": watchlist_read.OPEN_LISTS_SHORTCUT},
    ):
        item, reason = watchlist_read.locate_menu_item(entries, **kriterium)
        assert reason == "ok", kriterium
        assert item is not None
