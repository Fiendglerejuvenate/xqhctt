# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Geteiltes Erkennungsmerkmal für Menüeinträge ohne eigenen Anker.

Trägt ein Menüpunkt weder `data-name` noch `data-qa-id` noch ein
Tastenkürzel, bleibt als sprachfreies Merkmal nur sein Icon. Der
SVG-Vektorpfad ist in de_DE und en identisch -- am 31.07.2026 durch
Sprachumstellung an derselben Oberfläche gegengemessen.

Hier liegt nur die Kurzschreibweise dieses Pfads. Die Auswahl selbst bleibt
beim jeweiligen Werkzeug: welcher Eintrag gemeint ist und was ein
mehrdeutiger Treffer bedeutet, entscheidet die Tool-Gruppe, nicht dieser
Baustein.

**Signaturen sind nicht menü-global eindeutig.** Dasselbe Icon kommt an
mehreren Stellen der Oberfläche vor -- der Stift von "Umbenennen" trägt im
Pine-Titelmenü und im Watchlist-Kopfzeilenmenü dieselbe Signatur
(`dbad49e3a0be`, am 31.07.2026 in beiden Menüs gemessen). Eine Konstante
gehört deshalb in ihr Tool-Modul und nicht in eine geteilte Tabelle, und
jede Suche läuft gegen den Container ihres Menüs statt gegen das ganze
Dokument.
"""

from __future__ import annotations

import hashlib
from typing import Optional


def icon_signature(icon_path: str) -> str:
    """Kurzsignatur eines Icon-Vektorpfads -- SHA1, auf 12 Stellen gekuerzt.
    Vergleichbar in Log und Konstante, ohne einen 281 Zeichen langen
    Pfad-String durch den Code zu schleifen."""
    return hashlib.sha1(icon_path.encode("utf-8")).hexdigest()[:12]


def locate_single_by_signature(entries: list[dict], signature: str) -> tuple[Optional[dict], str]:
    """Sucht in `entries` den EINEN Menüeintrag mit dieser Icon-Signatur.
    Liefert `(eintrag, grund)` -- `eintrag` ist `None`, wenn nicht genau ein
    klickbarer Treffer feststeht.

    Der Grund ist bewusst **generisch** (`not_found`, `ambiguous`,
    `disabled`, bei Erfolg `ok`): welcher Menüpunkt gemeint war und wie sein
    Fehlschlag im Ergebnis heißt, weiß nur das aufrufende Werkzeug. Es setzt
    sein eigenes Präfix davor (`rename_item_not_found`,
    `copy_item_not_found`) -- ein Aufrufer bekommt damit weiterhin eine
    Fehlermeldung, die den gesuchten Eintrag benennt, statt eines nackten
    "not_found".

    **Bei mehr als einem Treffer wird abgebrochen, nicht der erste
    genommen.** Im Pine-Titelmenü stehen "Kopie erstellen..." und
    "Umbenennen..." direkt nebeneinander: der Fehlgriff benennt entweder das
    Original um oder legt ein zusätzliches Cloud-Skript an. Im Zweifel
    scheitern statt raten.

    **Was hier bewusst NICHT geprüft wird:** ob der rohe Icon-Pfad des
    Treffers im Menü mehrfach vorkommt. Diese Prüfung braucht nur, wer
    anschließend ÜBER den Icon-Pfad klickt (`watchlist_read._click_menu_item`)
    -- sie gehört deshalb dorthin, nicht hierher. Wer über die gemessene
    Bildschirmlage klickt, hat sie bereits: die Signatur IST der Hash des
    Pfads, eine eindeutige Signatur bedeutet einen eindeutigen Pfad."""
    treffer = [e for e in entries if icon_signature(e.get("icon_path") or "") == signature]
    if not treffer:
        return None, "not_found"
    if len(treffer) > 1:
        return None, "ambiguous"
    if treffer[0].get("disabled"):
        return None, "disabled"
    return treffer[0], "ok"
