# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Gemessene Antwort des Sammlers `watchlist_menu_items` -- geteilt von
allen Tests, die durch `_click_menu_item()` laufen.

Die Icon-Pfade sind die ECHTEN, am 31.07.2026 aus dem laufenden
Kopfzeilen-Menue der Beobachtungsliste ausgelesenen Vektorpfade. Nicht
nachgebaut: ihre SHA1-Kurzsignaturen MUESSEN die Produktionskonstanten
ergeben, gegen die die Werkzeuge live suchen -- `test_watchlist_menu_anchor`
prueft genau das. Ohne diesen Waechter pruefen alle uebrigen Tests der
Gruppe an einem Phantom vorbei, sobald sich eine Konstante aendert.

Die Nachbareintraege sind bewusst mit abgebildet, und zwar vollstaendig:
die beiden Listenzeilen am Ende teilen sich einen Icon-Pfad (jede
Beobachtungsliste steht als eigene Zeile im Menue), und "Liste teilen"
traegt gar kein Icon. Beides sind die Faelle, an denen eine Auswahl ueber
die Signatur scheitern koennte -- eine Fixture nur aus Treffern wuerde sie
nie zeigen.
"""

# "Liste löschen"
DELETE_ICON_PATH = (
    "M5.5 16.5c1 3 7 7 11 7 2-4 2-8.5 2-8.5s-1-3.5-2-4-4.5.5-4.5.5-3 3.5-6.5 5z|"
    "M15.5 11l3-6s.5-1 1.5-.5.5 1.5.5 1.5l-3 6M12 11.5l6.5 3.5M7.5 19c2-.5 4-2.5 "
    "4-2.5m0 5.5c2-1 3-3.5 3-3.5"
)

# "Neue Liste erstellen…"
NEW_LIST_ICON_PATH = (
    "M23 13h-1V4H6v19.476L14 20l3.008 1.307-.42.907L14 21.09 5 25V3h18zm0 6h4v1h-4v4h-1v-4h-4v-1h4v-4h1zm-6-3H9v-1h8zm2-4H9v-1h10zm0-4.005H9v-1h10z"
)

# "Liste öffnen…" -- ueber sein Tastenkuerzel angesteuert, nicht ueber das
# Icon; der Pfad steht hier trotzdem, weil der Klick ihn braucht.
OPEN_LISTS_ICON_PATH = (
    "M5.5 11.5v8a1 1 0 0 0 1 1h15a1 1 0 0 0 1-1v-8m-17 0v-4a1 1 0 0 1 1-1h4l2 2h9a1 1 0 0 1 1 1v2m-17 0h17"
)

# Icon-Pfad der Listenzeilen -- zwei Eintraege teilen ihn sich.
LIST_ROW_ICON_PATH = "M9 2.13l1.903 3.855.116.236.26.038 4.255.618-3.079 3.001-.188.184.044.259.727 4.237z"


def watchlist_menu_listing(*, delete_disabled: bool = False, drop: tuple = ()) -> dict:
    """Antwort von `watchlist_menu_items` -- die elf Eintraege des Menues in
    gemessener Reihenfolge.

    `drop` nimmt Icon-Pfade heraus (TradingView zeichnet ein Icon neu),
    `delete_disabled` graut "Liste löschen" aus."""
    entries = [
        {"icon_path": "", "key_shortcuts": None, "data_value": "share-switcher", "disabled": False},
        {"icon_path": "M0 0h1", "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": "M0 0h2", "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": "M0 0h3", "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": "M0 0h4", "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": DELETE_ICON_PATH, "key_shortcuts": None, "data_value": None, "disabled": delete_disabled},
        {"icon_path": NEW_LIST_ICON_PATH, "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": "M0 0h5", "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": LIST_ROW_ICON_PATH, "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": LIST_ROW_ICON_PATH, "key_shortcuts": None, "data_value": None, "disabled": False},
        {"icon_path": OPEN_LISTS_ICON_PATH, "key_shortcuts": "Shift+W", "data_value": None, "disabled": False},
    ]
    entries = [e for e in entries if e["icon_path"] not in drop]
    for index, entry in enumerate(entries):
        entry["index"] = index
    return {"ok": True, "entries": entries}
