# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Pine Script gegen einen echten Windows-Browser.

Hier -- und nur hier -- wird bewiesen, was ein Mock nicht beweisen kann: dass
Monaco ueber React-Fiber wirklich gefunden wird, dass die Kompilier-Marker in
der echten Seite `severity`-Werte tragen, die unser Filter korrekt trennt
(seit 04.08.2026 nur noch fuer die Fehler-Richtung, severity>=8 -- die
Warn-Richtung ist live nicht mehr provozierbar, s. Notiz bei
`test_live_compile_v5_skript_meldet_has_errors_false`),
dass die Pine-Graphics-Objektpfade tatsaechlich nicht-leere
Extraktionen liefern, und dass Ctrl+S echte Browser-Events braucht.

`protected_chart_state` (um den Pine-Editor-Zustand erweitert) sichert
Symbol/Timeframe/Chart-Typ/Studies/Editor-Zustand vor
jedem Test und stellt sie danach wieder her -- auch bei einem Fehlschlag
mittendrin.

**Korrigiert (23.07.2026, Nacharbeit):** Ein Loeschweg EXISTIERT und wird
genutzt -- `_delete_test_script_by_exact_name()` in `pine_scripts_state_guard.py`
(dort auch der neuere, kontostandsgetriebene Wächter, s. dessen Moduldocstring).
`test_live_pine_save_*` legen ein Testskript an UND raeumen es im `finally` wieder ab, ueber
EXAKTEN Namensabgleich (nie ueber ein Praefix-Muster, das ein Nutzerskript
treffen koennte). Gefunden ueber TradingViews "Skript oeffnen"-Dialog
(Ctrl+O): jede Zeile traegt `[data-name="remove-button"]`
(`aria-label="Entfernen"`) -- klick zeigt einen Bestaetigungsdialog
(`[data-name="confirm-dialog"]`, "Dieses Script loeschen?"), dessen
`data-qa-id="yes-btn"` in DIESEM Kontext "Loeschen" bedeutet (derselbe
`data-qa-id`-Wert bedeutet im "Ungespeicherte Aenderungen"-Dialog dagegen
"Speichern" -- s. `pine_compile.py` -- deshalb bestaetigt der Loesch-Code NUR,
nachdem der Dialogtext selbst den exakten Zielnamen woertlich enthaelt, sonst
bricht er ab und klickt nichts). Vor dieser Nacharbeit legten zwei Live-Tests
pro Lauf JE EINEN Zufallsnamen an, unbegrenzt wachsend -- bestaetigter
Zuwachs im echten Konto des Nutzers (23.07.2026, vor der Nacharbeit
gemessen): 11 liegengebliebene Skripte eines frueheren Testlaufs. Diese
werden NICHT eigenmaechtig geloescht (Nutzerdatenbestand) -- das entscheidet
der Nutzer; hier wird nur weiteres Wachstum verhindert.

**Gemessener Befund (23.07.2026), der `pine_save`s Sicherheitsentwurf
rechtfertigt:** `editor.setValue()` (also `pine_create_editor_template`/`pine_set_editor_source`)
aendert nur den SICHTBAREN Text -- die Editor-Session bleibt an das zuletzt
GESPEICHERTE Skript "gebunden". Ctrl+S speichert deshalb, sobald die Session
bereits an ein benanntes Skript gebunden ist, OHNE Namensdialog DIREKT in
dieses gebundene Skript -- exakt der Fall, den `pine_save`s Entwurf abfaengt
(`saved_without_naming_dialog`, kein Bestaetigen). Live reproduziert: JEDER
Testlauf nach dem ersten in derselben warmen Browser-Sitzung trifft
zuverlaessig genau diesen Sicherheitspfad -- das ist DESHALB der Haupt-
Live-Nachweis der Kernmine unten, nicht ein Testartefakt.

Fuer den Erfolgspfad (Dialog erscheint, wird bestaetigt) gibt es KEINEN
gemessenen Weg, die Editor-Session INNERHALB DESSELBEN Tabs zuverlaessig zu
"entbinden": weder TradingViews "Neu erstellen"-Menue noch `Page.reload`
(letzteres haengt den CDP-Client dieses Projekts zuverlaessig auf --
vermutlich ein `Runtime.evaluate` an einem durch die Navigation zerstoerten
Execution-Context) veraendern Titel oder Inhalt der Session nachweislich.
TradingViews "Kopie erstellen" oeffnet zwar denselben `[data-name="rename-
dialog"]` wie Ctrl+S, ist dabei aber selbst zu instabil fuer einen
deterministischen Testaufbau (mehrfach gemessen 23.07.2026: mal aktiviert,
mal `aria-disabled="true"`, abhaengig von Zustaenden, die vorherige Tests in
derselben Sitzung hinterlassen -- ein eigens dafuer gebauter, separater
Live-Test wurde deshalb wieder verworfen). Der
Erfolgspfad bleibt trotzdem live bewiesen: `test_live_pine_save_gegen_eigens_angelegtes_testskript`
ist robust gegenueber beiden Ausgangslagen und durchlaeuft den Erfolgszweig
(inkl. `pine_save.complete_naming_dialog()`) immer dann, wenn die Session
gerade unbenutzt ist -- ergaenzt durch die vollstaendige Mock-Abdeckung von
`complete_naming_dialog()` in `tests/test_pine_save.py`.

**`_bind_via_rename_menu()` wirkt NUR bei ungebundener Session (Nachtrag
01.08.2026):** die Sicherheitspruefung am Kopf des Helfers liest den
Bindungszustand vorher und bricht bei bereits gebundener Session bewusst hart
ab (`refuses_to_rename_bound_session`), statt ein fremdes, bereits
gespeichertes Skript umzubenennen -- dieser Schutz ist gewollt und bleibt
unangetastet (s. Funktionsdocstring). Zwei Live-Tests riefen den Helfer
frueher gerade fuer die Bindungsherstellung auf, ohne diese Voraussetzung
selbst sicherzustellen -- im Vollauf ist die Session dort regelmaessig
bereits gebunden, der Aufbau brach folgerichtig ab
(`test_live_pine_save_saved_updated_erfolgspfad_ueber_selbst_hergestellte_
bindung` unten und, in `test_pine_bind_live_smoke.py`,
`test_live_pine_bind_bindet_bestehendes_skript_und_pine_save_aktualisiert_es`).
Beide nutzen jetzt stattdessen `_create_cloud_script_via_new_and_save()`
(unten, legt UNABHAENGIG vom Ausgangszustand ein eigenes Cloud-Skript an,
weil `pine_create_editor_template` vorher zuverlaessig entbindet) gefolgt vom regulaeren
Produktweg `tools.pine_bind.pine_bind()`, der den Bindungszeiger auch dann
umstellt, wenn die Session bereits an ein ANDERES Skript gebunden ist.

`_bind_via_rename_menu()` selbst bleibt trotzdem bestehen -- gebraucht wird er
weiterhin von `test_pine_binding_live_smoke.py` (drei Aufrufstellen,
Ausgangsbindung fuer die dortigen Phantom-Bindungs-/Hydration-Race-Tests), von
`test_pine_dialogs_live_smoke.py` (eine Aufrufstelle, Ausgangsbindung fuer den
Dialogfokus-Test) und weiterhin von
`test_live_pine_bind_bricht_bei_ungespeicherten_aenderungen_ab` in
`test_pine_bind_live_smoke.py`. Diese Aufrufer stellen die Ausgangslage vor
dem Helfer-Aufruf ueberwiegend ueber einen vorangegangenen `pine_create_editor_template()` her,
dessen Rueckgabewert dort nicht geprueft wird -- schlaegt `pine_create_editor_template()` dort
unbemerkt fehl, kollidiert derselbe Aufbau mit derselben Sperre. Das ist
NICHT Teil dieser Aenderung und wird hier nur vermerkt, nicht behoben.

**Nachtrag zum zuletzt noch fehlenden Erfolgspfad-Nachweis (25.07.2026) -- zwei
Messungen, die die urspruengliche Annahme oben praezisieren:**

1. Die Bindung ist NICHT auf den einzelnen Tab beschraenkt, sondern
   ueberlebt einen frischen, per `tab_open_new_and_activate` geoeffneten Tab (dieselbe
   Testlayout-URL): unmittelbar nach dem Oeffnen meldet er kurzzeitig
   `bound:false`, springt aber innerhalb von ~0.5s von selbst auf denselben
   Bindungszustand wie der Haupt-Tab (`bound:true`,
   `script_title:"TV_MCP_LIVE_TEST_DIALOGCHECK_28c05e37"`) -- ein reiner
   Hydrations-Race, kein isolierter Zustand. Ein neuer Tab loest das
   Entbinden-Problem also NICHT.
2. Gefunden wurde stattdessen ein Weg, der das Problem GAR NICHT braucht:
   TradingViews eigener Menuepunkt "Umbenennen..." am Skript-Titel-Button
   (NICHT Ctrl+S) oeffnet denselben `[data-name="rename-dialog"]` wie der
   ungebundene Ctrl+S-Zweig -- UNABHAENGIG vom aktuellen Bindungszustand,
   weil er `pine_save.py`s eigene Sicherheitspruefung (die nur den
   Ctrl+S-Tastendruck bewacht) gar nicht durchlaeuft. Live bestaetigt
   (25.07.2026): bei bestehender Fremdbindung (`TV_MCP_LIVE_TEST_DIALOGCHECK_
   28c05e37`, ein Phantom -- existiert nachweislich in KEINER der 66
   Cloud-Skripte, vermutlich ein Rest eines fruaeheren Anlegen-und-Loeschen-
   Zyklus: Loeschen entfernt das Cloud-Skript, aendert aber nachweislich NICHT
   den Redux-Bindungszeiger) legte "Umbenennen" -> Namen tippen -> "Speichern"
   ein neues Cloud-Skript unter dem gewaehlten `zz_test_`-Namen an
   (Skriptzahl 66->67, Ziel in der Liste, Phantom weiterhin abwesend) und
   band die Session daran (`bound:true`, `script_name`/`script_title` ==
   gewaehlter Name). Dieser Weg (`_bind_via_rename_menu()`) wirkt aber NUR
   bei ungebundener Session (er prueft das vorher und bricht sonst ab, s.
   dortiger Docstring): eine bereits bestehende Fremdbindung auf ein ECHTES
   Cloud-Skript wuerde "Umbenennen..." sonst umbenennen statt ein neues Ziel
   anzulegen. Fuer genau diese Ausgangslage (Session bereits an ein ANDERES
   Skript gebunden, der Regelfall im Vollauf) nutzt
   `test_live_pine_save_saved_updated_erfolgspfad_ueber_selbst_hergestellte_
   bindung` unten deshalb inzwischen einen anderen, ebenfalls gemessenen
   Mechanismus, s. Nachtrag 01.08.2026 oben.

**Korrigierter Befund zu `pine_compile_and_add_to_chart` (23.07.2026, Nacharbeit):** die
fruehere Vermutung "serverseitige Drosselung" fuer einen wirkungslosen
Klick auf "Dem Chart hinzufuegen" (`clicked:true`, aber keine neue/
aktualisierte Studie) war FALSCH und ist zurueckgezogen. Tatsaechliche
Ursache, gemessen per Screenshot des Nutzers entdeckt und hier
reproduziert: TradingViews eigener "Ungespeicherte Aenderungen"-Dialog
(`[data-name="confirm-dialog"]`) blockiert das Hinzufuegen, wenn die Editor-
Session an ein bereits gespeichertes Cloud-Skript gebunden ist UND der
Inhalt seither geaendert wurde -- sein hervorgehobener Vorgabe-Knopf ist
"Speichern" und wuerde das gebundene Skript ueberschreiben. `pine_compile_and_add_to_chart`
erkennt diesen Dialog jetzt (s. `pine_compile.py`) und beantwortet ihn
AUSSCHLIESSLICH mit "Abbrechen"; `test_live_compile_ungespeicherte_aenderungen_blockiert_hinzufuegen`
weist das live nach.

**Umgestellt auf ein selbst kompiliertes Skript (Nachtrag
24.07.2026):** `test_live_pine_graphics_nicht_leere_extraktion` hing bis
dahin an der bereits vorhandenen Study `yZaBcD` auf dem PRODUKTIVEN
Nutzer-Layout `iJkLmNoP` -- nach der Einfuehrung des eigens dafuer
angelegten Testlayouts (Grundsatz "Auf dem Testlayout
arbeiten, nie auf einem Layout des Nutzers") ist das nicht mehr nur
umgebungsabhaengig, sondern unzulaessig: kein Test darf sich an eine Study
eines fremden Layouts haengen. Die fruehere Begruendung dafuer ("`pine_
compile`s Klick legt in dieser Sitzung zuverlaessig keine neue Studie mehr
an") ist zudem WIDERLEGT -- live wurde `chart_effect:
study_added` mit frischer Entity-ID belegt (`frXQbD`, 24.07.2026,
unabhaengig nachgemessen). Der Test kompiliert jetzt wie sein Nachbar
`test_live_pine_compile_tabellen_nicht_leere_extraktion` selbst
`PRIMITIVES_SCRIPT` (zeichnet Linie, Box UND Label in einem Durchlauf) und
entfernt die dabei angelegte Studie im `finally` wieder ueber
`indicator_chart_remove_by_id`.

**Tabellen-Extraktion, ergaenzt (23.07.2026, 3. Nacharbeitsrunde):**
`test_live_pine_compile_tabellen_nicht_leere_extraktion` kompiliert dafuer
selbst eine tabellenzeichnende Study (`PRIMITIVES_SCRIPT`) und prueft
`data_get_pine_tables` gegen die neu angelegte Studie -- automatisiert, aber
nur im ungebundenen Zweig wirksam (derselbe Bindungs-Befund wie oben: nach
dem ersten Testlauf einer warmen Sitzung blockiert der "Ungespeicherte
Aenderungen"-Dialog das Anlegen, der Test prueft dann nur diesen Blockade-
Zweig, ohne zu erzwingen). Zusaetzlich EINMALIG manuell mit einem echten,
nicht-synthetischen Klick nachgewiesen (Bindung + Bestaetigen des Dialogs
mit "Speichern"): `data_get_pine_tables` lieferte `{"rows": ["A | B", "C | D"]}`
fuer die selbst gesetzten Werte A/B/C/D, Entity-ID `fh1CuM` -- der erste
belegte non-empty Live-Treffer fuer Tabellen ueberhaupt (s. Testdocstring fuer
Details). Mock-Tests (`tests/test_data_pine_graphics.py::test_tables_summary_*`)
decken die reine Parsing-Logik weiterhin ab. Derselbe Bindungs-Befund gilt
jetzt auch fuer `test_live_pine_graphics_nicht_leere_extraktion` -- beide
Tests laufen im selben, VOR dem ersten `pine_save`-Aufruf dieser Datei
liegenden, ungebundenen Fenster der Sitzung (s. Testreihenfolge unten).

Ein normaler Testlauf ueberspringt diese Datei. Manuell anstossen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_pine_live_smoke.py
"""

from __future__ import annotations

import asyncio
import re
import secrets

import pytest

from cdp import connection
from tools import (
    chart_manage_indicator,
    chart_state,
    data_pine_graphics,
    pine_analyze,
    pine_bind,
    pine_common,
    pine_compile,
    pine_runtime_errors,
    pine_save,
    pine_scripts,
    pine_source,
)
from tools.chart_common import resolve_chart_client

from pine_scripts_state_guard import (
    OPEN_TITLE_MENU_EXPRESSION as _OPEN_TITLE_MENU_EXPRESSION,
    cleanup_new_test_scripts_now,
    snapshot_ids_now,
)

pytestmark = pytest.mark.live

_MENU_ITEM_COUNT_EXPRESSION = (
    '(function(){return {ok:true, count:document.querySelectorAll(\'[role="menuitem"]\').length};})();'
)

_CLICK_RENAME_MENU_ITEM_EXPRESSION = """
(function () {
  var items = document.querySelectorAll('[role="menuitem"]');
  for (var i = 0; i < items.length; i++) {
    if ((items[i].textContent || "").indexOf("Umbenennen") !== -1) {
      if (items[i].getAttribute("aria-disabled") === "true") {
        return { ok: false, reason: "rename_item_disabled" };
      }
      items[i].click();
      return { ok: true };
    }
  }
  return { ok: false, reason: "rename_item_not_found" };
})();
"""


async def _bind_via_rename_menu(client, name: str, *, sleep=None) -> dict:
    """Legt -- NUR bei ungebundener Session -- ueber TradingViews Menuepunkt
    "Umbenennen..." am Skript-Titel-Button ein neues Cloud-Skript unter `name`
    an und bindet die Session daran.

    Der Menuepunkt wirkt auf die AKTUELLE Bindung, nicht auf einen neutralen
    Ausgangszustand: bei ungebundener Session legt er ein neues Skript an
    (Skriptzahl +1); ist die Session bereits an ein bestehendes Cloud-Skript
    gebunden, BENENNT er dieses bestehende Skript um (gleiche ID, gleiche
    Skriptzahl) -- er speichert nicht unter dem neu eingegebenen Namen in ein
    zweites, neues Objekt. Deshalb liest dieser Helfer den Bindungszustand
    VOR jedem Klick und bricht bei einer bereits gebundenen Session hart ab,
    ohne den Titel-Knopf ueberhaupt anzufassen -- ein Aufrufer, der annimmt,
    die Session sei gerade unbenutzt, koennte sonst ein fremdes, bereits
    gespeichertes Skript treffen.

    Nutzt fuer das Tippen/Bestaetigen des Namensdialogs dieselbe bereits
    produktiv genutzte Dialog-Logik wie `pine_save.complete_naming_dialog()`
    (identischer Dialog, kein Nachbau). Der Titel-Button-Menue TOGGELT bei
    wiederholtem Klick (anders als der Editor-Oeffnen-Button, s.
    `pine_common.py`) -- deshalb wird der aktuelle Zustand zuerst geprueft,
    statt blind zu klicken.

    Wer die Ausgangsbindung eines Tests herstellen will, OHNE sich auf eine
    zufaellig ungebundene Session zu verlassen, nutzt stattdessen
    `_create_cloud_script_via_new_and_save()` (unten) gefolgt vom regulaeren
    `tools.pine_bind.pine_bind()` -- vollstaendige Begruendung und die
    Liste der weiterhin verbleibenden Aufrufer dieses Helfers stehen im
    Modulkopf-Docstring."""
    binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not binding.get("ok"):
        return {"ok": False, "reason": "binding_state_check_failed", "detail": binding}
    if binding.get("bound"):
        return {
            "ok": False,
            "reason": "refuses_to_rename_bound_session",
            "bound_script_id": binding.get("script_id"),
            "bound_script_name": binding.get("script_name"),
            "bound_script_title": binding.get("script_title"),
        }

    menu_state = await client.evaluate(_MENU_ITEM_COUNT_EXPRESSION)
    if not menu_state.get("ok"):
        return {"ok": False, "reason": "menu_state_check_failed", "detail": menu_state}

    sleeper = sleep or asyncio.sleep
    if menu_state.get("count", 0) == 0:
        opened = await client.evaluate(_OPEN_TITLE_MENU_EXPRESSION)
        if not opened.get("ok"):
            return opened
        await sleeper(0.6)

    clicked = await client.evaluate(_CLICK_RENAME_MENU_ITEM_EXPRESSION)
    if not clicked.get("ok"):
        return clicked

    dialog_state = {"ok": True, "present": False}
    for _attempt in range(pine_save.POST_CTRL_S_POLL_ATTEMPTS):
        await sleeper(pine_save.POST_CTRL_S_POLL_INTERVAL)
        dialog_state = await client.evaluate(pine_save.DIALOG_STATE_EXPRESSION)
        if not dialog_state.get("ok"):
            return {"ok": False, "reason": "rename_dialog_state_check_failed", "detail": dialog_state}
        if dialog_state.get("present"):
            break
    if not dialog_state.get("present"):
        return {"ok": False, "reason": "rename_dialog_did_not_open", "detail": dialog_state}

    return await pine_save.complete_naming_dialog(client, name, sleep=sleep, status="saved_new")


async def _create_cloud_script_via_new_and_save(name: str, source: str) -> tuple[dict, dict, dict]:
    """Legt ueber den regulaeren Produktweg (`pine_create_editor_template` -> `pine_set_editor_source`
    -> `pine_save`) ein eigenes Cloud-Skript unter `name` an und bindet die
    Session daran -- UNABHAENGIG vom Bindungszustand zu Beginn, weil
    `pine_create_editor_template` die Session vor jeder Neuanlage stets zuerst entbindet (misst
    seinen eigenen Erfolg am Bindungszustand, nicht am Editortext, und
    bricht selbst ab, falls das Entbinden nicht gelingt). Anders als
    `_bind_via_rename_menu()` verlangt dieser Weg deshalb keine bereits
    ungebundene Ausgangslage vom Aufrufer -- er stellt sie selbst her.

    Gibt alle drei Teilergebnisse zurueck, statt einen Fehlschlag mittendrin
    zu verschlucken: ein Aufrufer, der nur das letzte Ergebnis prueft, wuerde
    sonst einen fehlgeschlagenen `pine_create_editor_template()`-Schritt uebersehen und mit
    einer Ausgangslage weiterarbeiten, die er faelschlich fuer hergestellt
    haelt -- exakt die Fehlerklasse, die diesen Testaufbau ausloeste."""
    new_result = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
    if not new_result.get("ok"):
        skipped = {"ok": False, "reason": "skipped_after_pine_new_failure"}
        return new_result, skipped, skipped
    set_result = await pine_source.pine_set_editor_source({"source": source})
    if not set_result.get("ok"):
        return new_result, set_result, {"ok": False, "reason": "skipped_after_set_source_failure"}
    save_result = await pine_save.pine_save({"name": name})
    return new_result, set_result, save_result


PRIMITIVES_SCRIPT = (
    '//@version=6\n'
    'indicator("TV_MCP_LIVE_TEST_PRIMITIVES -- Prüfung äöü", overlay=true)\n'
    "if barstate.islast\n"
    "    line.new(bar_index[10], close, bar_index, close, extend=extend.none)\n"
    "    box.new(bar_index[10], high, bar_index, low, bgcolor=color.new(color.blue, 80))\n"
    '    label.new(bar_index, high, "TESTLABEL")\n'
    "    var t = table.new(position.top_right, 2, 2)\n"
    '    table.cell(t, 0, 0, "A")\n'
    '    table.cell(t, 1, 0, "B")\n'
    '    table.cell(t, 0, 1, "C")\n'
    '    table.cell(t, 1, 1, "D")\n'
)

BROKEN_SCRIPT = '//@version=6\nindicator("TV_MCP_LIVE_TEST_BROKEN")\nplot(closeXYZ_UNDEFINED_VAR)\n'

# Woertlicher Kernmine-Fall: ein fehlerfreies Pine-v5-Skript.
# Reiner v5-Rumpf, garantiert ohne jeden Marker (Positivkontrolle fuer
# has_errors:false).
VALID_V5_SCRIPT = '//@version=5\nindicator("TV_MCP_LIVE_TEST_V5", overlay=true)\nplot(close)\n'

# Garantierter LAUFZEITfehler bei sauberem Compile
# -- array.get() ausserhalb der Grenzen ist erst zur Laufzeit ein Fehler,
# Monaco-Marker bleiben leer.
RUNTIME_ERROR_SCRIPT = (
    '//@version=5\n'
    'indicator("TV_MCP_LIVE_TEST_RUNTIME_ERROR")\n'
    "arr = array.new_float(0)\n"
    "v = array.get(arr, 5)\n"
    "plot(v)\n"
)

UMLAUT_SOURCE = (
    "// Testkommentar mit Umlauten und Sonderzeichen: äöüÄÖÜß §%&/()=?€\n"
    '//@version=6\n'
    'indicator("TV_MCP_LIVE_TEST_ROUNDTRIP")\n'
    'plot(close, title="Ünïcödé-Plot")\n'
)

# Bogus-Selektor fuer den Rot-Nachweis "kein Fallback-Klick" -- eine ECHTE
# DOM-Abfrage gegen die laufende Seite, nur mit absichtlich falschem
# data-qa-id, damit garantiert nichts existiert und geklickt wird.
BOGUS_COMPILE_EXPRESSION = """
(function () {
  try {
    var btn = document.querySelector('[data-qa-id="tv-mcp-test-button-does-not-exist"]');
    if (!btn) {
      return { ok: true, clicked: false, reason: "button_not_found" };
    }
    btn.click();
    return { ok: true, clicked: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
"""


async def _fresh_state() -> dict:
    """Unabhaengiger Schnappschuss ueber das eigentliche Tool -- nicht ueber
    die Fixture (Memory-Notiz "Nachweis misst, was der Nutzer sieht")."""
    result = await chart_state.chart_get_state({})
    assert result["ok"] is True, result
    return result["data"]


# -- pine_set_editor_source / pine_get_editor_source: zeichengleiche Rueecklesung ----------


def test_live_source_roundtrip_mit_umlauten_und_sonderzeichen(protected_chart_state) -> None:
    """Gemessen (23.07.2026, nur nach einem sehr langen Testlauf mit vielen
    Dutzend Oeffnen/Schliessen-Zyklen in derselben Sitzung, selten
    reproduzierbar): `pine_get_editor_source` kann in SELTENEN Faellen kurzzeitig
    eine veraltete Monaco-Instanz treffen (Falle 2, `pine_find_monaco.js`)
    -- ein zweiter, unabhaengiger `pine_get_editor_source`-Aufruf nach kurzer
    Pause liest danach nachweislich korrekt. Der Retry deckt genau diese
    gemessene, seltene Racebedingung ab, nicht einen unbekannten Fehler."""

    async def scenario() -> tuple[dict, dict]:
        try:
            set_result = await pine_source.pine_set_editor_source({"source": UMLAUT_SOURCE})
            # Kurze Pause vor dem Rueecklesen (s. Docstring): laesst eine
            # etwaige TradingView-eigene Draft-Wiederherstellung, die kurz
            # nach `setValue()` einsetzen kann, sich zuerst legen.
            await asyncio.sleep(1.0)
            get_result = await pine_source.pine_get_editor_source({})
            for _attempt in range(3):
                if get_result.get("data", {}).get("source") == UMLAUT_SOURCE:
                    break
                await asyncio.sleep(1.5)
                set_result = await pine_source.pine_set_editor_source({"source": UMLAUT_SOURCE})
                await asyncio.sleep(1.0)
                get_result = await pine_source.pine_get_editor_source({})
            return set_result, get_result
        finally:
            await connection.close_all()

    set_result, get_result = asyncio.run(scenario())

    assert set_result["ok"] is True, set_result
    assert set_result["data"]["source"] == UMLAUT_SOURCE
    assert get_result["ok"] is True, get_result
    assert get_result["data"]["source"] == UMLAUT_SOURCE  # zeichengleich, inkl. Umlaute/Sonderzeichen


# -- pine_create_editor_template: nur Editor-Inhalt, kein Cloud-Skript ---------------------------


def test_live_pine_new_legt_kein_cloud_skript_an(protected_chart_state) -> None:
    """Der Editor-Inhalt nach `pine_create_editor_template` wird NICHT gegen lokalisierten
    Anzeigetext geprueft (`indicator("Mein Script")` ist nur die deutsche
    Oberflaeche, auf Englisch steht dort etwas anderes) -- verankert wird
    sprachfrei an TradingViews eigenem Lizenzkopf (MPL-2.0-URL) und der
    Autorenzeile, beides erzeugt nur das ECHTE Template, nie ein selbst
    geschriebenes Minimal-Snippet. Zusaetzlicher Beleg: die Editor-Session
    ist danach ungebunden (`pine_common.get_binding_state()`: `script_title`
    ist `None`) -- ein nachfolgender `pine_save` legt deshalb zuverlaessig
    ein NEUES Cloud-Skript an, unabhaengig vom vorher gebundenen Skript."""

    async def scenario() -> tuple[dict, dict, dict, dict]:
        try:
            client, _config, failure = await resolve_chart_client({})
            assert failure is None, failure
            before = await pine_scripts.pine_list_scripts({})
            new_result = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
            binding_after = await pine_common.get_binding_state(client)
            after = await pine_scripts.pine_list_scripts({})
            return before, new_result, binding_after, after
        finally:
            await connection.close_all()

    before, new_result, binding_after, after = asyncio.run(scenario())

    assert new_result["ok"] is True, new_result
    assert new_result["data"]["cloud_script_created"] is False
    source = new_result["data"]["source"]
    assert "mozilla.org/MPL/2.0/" in source, source
    assert re.search(r"^//\s*(\(c\)|©)\s+\S+", source, re.MULTILINE), source

    assert binding_after.get("ok") is True, binding_after
    assert binding_after.get("script_title") is None, binding_after  # ungebunden

    assert before["ok"] is True and after["ok"] is True
    assert before["data"]["count"] == after["data"]["count"]  # kein neues Cloud-Skript


def test_live_pine_new_kette_zweimal_hintereinander_beide_skripte_erreichbar(
    protected_chart_state,
) -> None:
    """Kernstueck dieser Testgruppe: der Ablauf `pine_create_editor_template -> pine_set_editor_source
    -> pine_save` funktioniert ZWEIMAL hintereinander in derselben Sitzung,
    nicht nur einmal. Ausgangssymptom war: nach dem ersten Durchgang blieb
    die Session am gerade gespeicherten Skript gebunden, ein zweiter
    Durchgang scheiterte mit `bound_to_different_script`. `pine_create_editor_template`
    garantiert laut eigenem Vertrag nach jedem Aufruf eine ungebundene
    Session (bricht selbst mit `session_still_bound_after_new` ab, wenn
    nicht) -- der Ablauf muss deshalb ZWEIMAL hintereinander mit `saved_new`
    durchlaufen, nicht nur beim ersten Mal."""
    suffix = secrets.token_hex(4)
    name_a = f"zz_test_pine_new_kette_a_{suffix}"
    name_b = f"zz_test_pine_new_kette_b_{suffix}"
    source_a = f'//@version=6\nindicator("{name_a}")\nplot(close)\n'
    source_b = f'//@version=6\nindicator("{name_b}")\nplot(close)\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        # Sicher an dieser Stelle (und nur hier): der Testkoerper hat noch
        # nichts angelegt, ein Skip verwirft also keinen echten Fehlschlag.
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:

        async def scenario() -> tuple[dict, dict, dict, dict, dict, dict, dict]:
            try:
                new_a = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                set_a = await pine_source.pine_set_editor_source({"source": source_a})
                save_a = await pine_save.pine_save({"name": name_a})

                new_b = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                set_b = await pine_source.pine_set_editor_source({"source": source_b})
                save_b = await pine_save.pine_save({"name": name_b})

                list_result = await pine_scripts.pine_list_scripts({})
                return new_a, set_a, save_a, new_b, set_b, save_b, list_result
            finally:
                await connection.close_all()

        new_a, set_a, save_a, new_b, set_b, save_b, list_result = asyncio.run(scenario())

        assert new_a["ok"] is True, new_a
        assert set_a["ok"] is True, set_a
        assert save_a["ok"] is True, save_a
        assert save_a["status"] == "saved_new", save_a

        # Kernmine: der zweite Durchgang darf nicht an der Bindung des ersten
        # scheitern -- `pine_create_editor_template` muss auch hier wieder entbunden haben.
        assert new_b["ok"] is True, new_b
        assert set_b["ok"] is True, set_b
        assert save_b["ok"] is True, save_b
        assert save_b["status"] == "saved_new", save_b

        assert list_result["ok"] is True, list_result
        names = {s["editor_name"] for s in list_result["data"]["scripts"]}
        assert name_a in names, (name_a, names)
        assert name_b in names, (name_b, names)
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


# -- pine_create_editor_template: Rueckfrage bei ungespeicherten Aenderungen, beide Richtungen --


def test_live_pine_new_verweigert_bei_gebundener_session_mit_unsaved_changes(
    protected_chart_state,
) -> None:
    """Erste von zwei Ausgangslagen bei ungespeicherten Aenderungen: traegt
    eine GEBUNDENE Session (an ein bereits gespeichertes eigenes
    Testskript) ungespeicherte Aenderungen, beantwortet `pine_create_editor_template`
    TradingViews Rueckfrage NIE mit 'Speichern' -- der Aufruf bricht mit
    `ok:false` ab (`unsaved_changes_in_editor`), bevor irgendetwas geklickt
    wird. Beleg: die Bindung und der ungespeicherte Text stehen danach
    unveraendert."""
    suffix = secrets.token_hex(4)
    test_name = f"zz_test_pine_new_unsaved_bound_{suffix}"
    source_initial = f'//@version=6\nindicator("{test_name}")\nplot(close)\n'
    marker_unsaved = f"MARKER_UNSAVED_{suffix}"
    source_unsaved = f"{source_initial}// {marker_unsaved}\n"

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:

        async def scenario() -> tuple[dict, dict, dict, dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                await pine_source.pine_set_editor_source({"source": source_initial})
                bind_result = await _bind_via_rename_menu(client, test_name)
                set_unsaved = await pine_source.pine_set_editor_source({"source": source_unsaved})
                binding_before_new = await pine_common.get_binding_state(client)

                new_result = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})

                binding_after_new = await pine_common.get_binding_state(client)
                source_after = await pine_common.get_source(client)
                return bind_result, set_unsaved, binding_before_new, new_result, binding_after_new, source_after
            finally:
                await connection.close_all()

        (
            bind_result,
            set_unsaved,
            binding_before_new,
            new_result,
            binding_after_new,
            source_after,
        ) = asyncio.run(scenario())

        assert bind_result["ok"] is True, bind_result
        assert bind_result["status"] == "saved_new", bind_result
        assert set_unsaved["ok"] is True, set_unsaved
        assert binding_before_new.get("ok") is True and binding_before_new.get("bound") is True, binding_before_new

        assert new_result["ok"] is False, new_result
        assert new_result["status"] == "unsaved_changes_in_editor", new_result

        # Kernbeleg: nach dem Abbruch ist die Session weiterhin an dasselbe
        # Skript gebunden, der ungespeicherte Text steht unveraendert im
        # Editor -- nichts wurde geklickt, nichts weggeschrieben.
        assert binding_after_new.get("ok") is True and binding_after_new.get("bound") is True, binding_after_new
        assert (binding_after_new.get("script_title") or "").strip().lower() == test_name.lower(), binding_after_new
        assert source_after.get("ok") is True and source_after.get("source") == source_unsaved, source_after
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_pine_new_verwirft_entwurf_bei_ungebundener_session(protected_chart_state) -> None:
    """Gegenrichtung zum vorigen Test: traegt eine UNGEBUNDENE Session einen
    lokal ungespeicherten Entwurf (kein Cloud-Skript kann dabei
    ueberschrieben werden), beantwortet `pine_create_editor_template` TradingViews Rueckfrage
    MIT 'Nicht speichern' -- der Entwurf wird verworfen, kommt aber
    zeichengleich in `data.discarded_draft` zurueck, das neue Template steht
    danach, die Session bleibt ungebunden. Legt kein Cloud-Skript an, braucht
    deshalb keinen Kontostands-Wächter."""
    marker = f"MARKER_DISCARD_{secrets.token_hex(4)}"
    draft_source = f'//@version=6\nindicator("zz_test_pine_new_discard_draft")\nplot(close)\n// {marker}\n'

    async def scenario() -> tuple[dict, dict, dict, dict, dict]:
        try:
            client, _config, failure = await resolve_chart_client({})
            assert failure is None, failure
            # Ausgangslage sicher UNGEBUNDEN herstellen -- eigener pine_create_editor_template-Aufruf.
            baseline = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
            binding_baseline = await pine_common.get_binding_state(client)
            set_result = await pine_source.pine_set_editor_source({"source": draft_source})

            new_result = await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
            binding_after = await pine_common.get_binding_state(client)
            return baseline, binding_baseline, set_result, new_result, binding_after
        finally:
            await connection.close_all()

    baseline, binding_baseline, set_result, new_result, binding_after = asyncio.run(scenario())

    assert baseline["ok"] is True, baseline
    assert binding_baseline.get("ok") is True and binding_baseline.get("bound") is False, binding_baseline
    assert set_result["ok"] is True, set_result

    assert new_result["ok"] is True, new_result
    assert new_result["data"]["discarded_draft"] == draft_source, new_result
    assert "mozilla.org/MPL/2.0/" in new_result["data"]["source"], new_result  # neues Template steht

    assert binding_after.get("ok") is True and binding_after.get("bound") is False, binding_after


# -- pine_compile_and_add_to_chart: valides Skript ist fehlerfrei ------------------------------


def test_live_compile_valides_skript_hat_keine_fehler(protected_chart_state) -> None:
    """Robust gegenueber dem Bindungszustand der Session (Nacharbeit
    23.07.2026, 3. Runde -- s. Moduldocstring): `compile_result` meldet nur
    im ungebundenen Erfolgszweig `clicked`/`has_errors`, weil TradingViews
    eigener 'Ungespeicherte Aenderungen'-Dialog das Hinzufuegen sonst
    blockiert. Der Marker-Lint selbst laeuft davon unabhaengig (gemessen),
    deshalb bleibt `errors_result` in JEDEM Zweig die tragende
    Kernmine-Aussage (has_errors:false fuer ein valides Skript)."""
    async def scenario() -> tuple[dict, dict, dict]:
        try:
            set_result = await pine_source.pine_set_editor_source({"source": PRIMITIVES_SCRIPT})
            compile_result = await pine_compile.pine_compile_and_add_to_chart({})
            errors_result = await pine_compile.pine_get_compile_errors({})
            return set_result, compile_result, errors_result
        finally:
            await connection.close_all()

    set_result, compile_result, errors_result = asyncio.run(scenario())

    assert set_result["ok"] is True, set_result
    assert errors_result["ok"] is True, errors_result
    # Kernmine: ein valides Skript meldet has_errors:false -- unabhaengig
    # vom Bindungszustand der Session (s. Testdocstring).
    assert errors_result["data"]["has_errors"] is False, errors_result

    if compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart":
        assert compile_result["data"]["dialog_cancelled"] is True, compile_result
    else:
        assert compile_result["ok"] is True, compile_result
        assert compile_result["data"]["clicked"] is True, compile_result
        assert compile_result["data"]["has_errors"] is False, compile_result


# --: nicht-leere Extraktion gegen eine wirklich zeichnende Study --


def test_live_pine_graphics_nicht_leere_extraktion(protected_chart_state) -> None:
    """Kompiliert selbst eine graphics-zeichnende Study auf dem Testlayout
    (`PRIMITIVES_SCRIPT`, zeichnet Linie/Box/Label in einem Durchlauf) statt
    sich an eine bereits vorhandene Study eines fremden Layouts zu haengen
    (Nachtrag 24.07.2026 -- s. Moduldocstring fuer die
    Begruendung: der bisherige Weg ueber `yZaBcD`/`iJkLmNoP` haengte an einem
    PRODUKTIVEN Nutzer-Layout, und die Annahme, `pine_compile_and_add_to_chart` koenne keine
    neue Studie mehr anlegen, ist inzwischen widerlegt). Die
    Objekt-API-Pfade selbst sind in bereits belegt; dieser Test
    bestaetigt sie erneut ueber eine selbst angelegte Studie und raeumt sie
    im `finally` wieder ab -- wie sein Nachbar
    `test_live_pine_compile_tabellen_nicht_leere_extraktion`, mit dem er sich
    denselben Bindungs-Zustandsvorbehalt teilt (s. Moduldocstring): gelingt
    das Hinzufuegen wegen einer gebundenen, geaenderten Editor-Session nicht
    (`unsaved_changes_block_add_to_chart`), bricht der Test explizit ab
    (`pytest.fail`) statt eine leere Extraktion stillschweigend als Erfolg zu
    werten -- ein Pruefgegenstand, der sich nicht herstellen liess, ist
    ehrlich benannt, kein uebersehener Erfolg."""
    added_indicator_id: str | None = None
    try:
        async def compile_scenario() -> tuple[dict, dict]:
            try:
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                set_result = await pine_source.pine_set_editor_source({"source": PRIMITIVES_SCRIPT})
                compile_result = await pine_compile.pine_compile_and_add_to_chart({})
                return set_result, compile_result
            finally:
                await connection.close_all()

        set_result, compile_result = asyncio.run(compile_scenario())
        assert set_result["ok"] is True, set_result

        if compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart":
            pytest.fail(
                "Pine-Editor-Session war beim Testlauf bereits an ein gespeichertes "
                "Skript gebunden und geaendert -- TradingViews eigener 'Ungespeicherte "
                "Aenderungen'-Dialog hat 'Dem Chart hinzufuegen' deshalb blockiert "
                f"({compile_result}). Kein Codefehler dieses Projekts, aber der "
                "Pruefgegenstand (Linien/Boxen/Labels einer selbst kompilierten Study) "
                "liess sich so nicht herstellen -- ehrlich als Fehlschlag gemeldet statt "
                "stillschweigend uebersprungen."
            )

        assert compile_result["ok"] is True, compile_result
        assert compile_result["data"].get("chart_effect") == "study_added", compile_result
        added_ids = compile_result["data"].get("added_indicator_ids") or []
        assert len(added_ids) == 1, compile_result
        added_indicator_id = added_ids[0]

        async def graphics_scenario() -> tuple[dict, dict, dict]:
            try:
                await asyncio.sleep(2.5)  # gemessen: Primitiven brauchen einen Moment zum Zeichnen
                lines = await data_pine_graphics.data_get_pine_lines({"indicator_id": added_indicator_id})
                boxes = await data_pine_graphics.data_get_pine_boxes({"indicator_id": added_indicator_id})
                labels = await data_pine_graphics.data_get_pine_labels({"indicator_id": added_indicator_id})
                return lines, boxes, labels
            finally:
                await connection.close_all()

        lines, boxes, labels = asyncio.run(graphics_scenario())

        assert lines["ok"] is True, lines
        assert lines["data"]["count"] == 1, lines
        assert lines["data"]["indicators"][0]["total_lines"] > 0, lines

        assert boxes["ok"] is True, boxes
        assert boxes["data"]["indicators"][0]["total_boxes"] > 0, boxes
        zone = boxes["data"]["indicators"][0]["zones"][0]
        assert zone["high"] > zone["low"]
        assert isinstance(zone["high"], float)  # echte Zahl, locale-frei

        assert labels["ok"] is True, labels
        assert labels["data"]["indicators"][0]["total_labels"] > 0, labels
        assert isinstance(labels["data"]["indicators"][0]["labels"][0]["price"], float)
    finally:
        if added_indicator_id is not None:
            async def cleanup_scenario() -> dict:
                try:
                    return await chart_manage_indicator.indicator_chart_remove_by_id(
                        {"indicator_id": added_indicator_id}
                    )
                finally:
                    await connection.close_all()

            cleanup_result = asyncio.run(cleanup_scenario())
            assert cleanup_result.get("ok") is True, cleanup_result


def test_live_pine_compile_tabellen_nicht_leere_extraktion(protected_chart_state) -> None:
    """Part B (3. Nacharbeitsrunde, 23.07.2026): weist `data_get_pine_tables`
    erstmals gegen eine SELBST kompilierte, tabellenzeichnende Studie nach --
    zuvor nur durch eine einmalige manuelle Messung belegt, nie durch einen
    automatisierten Testlauf (s. Moduldocstring). Ablauf wie vorgegeben:
    `pine_create_editor_template` -> `pine_set_editor_source(PRIMITIVES_SCRIPT)` (zeichnet u. a. eine
    2x2-Tabelle mit den Werten A/B/C/D) -> `pine_compile_and_add_to_chart` -> `chart_effect`
    prueft, ob wirklich eine neue Studie entstand.

    Robust gegenueber beiden Ausgangslagen wie die Nachbartests
    (`test_live_compile_ungespeicherte_aenderungen_blockiert_hinzufuegen`,
    `test_live_pine_save_gegen_eigens_angelegtes_testskript`): ist die
    Session bereits an ein Skript gebunden UND geaendert, blockiert
    TradingViews eigener 'Ungespeicherte Aenderungen'-Dialog das Hinzufuegen
    -- dieselbe Kernmine, hier greift KEIN Speichern-Klick, dieser Zweig
    liefert bewusst keine Tabellen-Extraktion (es entsteht keine neue
    Studie). Nur im Erfolgszweig (`chart_effect == 'study_added'`) wird
    `data_get_pine_tables` gegen die neue Studie aufgerufen und auf
    non-empty + inhaltlich korrekte Werte (A/B/C/D) geprueft. Die angelegte
    Studie wird im `finally` ueber das Bestandswerkzeug
    `indicator_chart_remove_by_id` wieder entfernt.

    Einmalig zusaetzlich manuell nachgewiesen (23.07.2026, Runde 3): ueber
    einen echten (nicht-synthetischen) CDP-Mausklick im 'Skript oeffnen'-
    Dialog liess sich die Session an ein eigenes Testskript binden, und
    durch Bestaetigen des 'Ungespeicherte Aenderungen'-Dialogs (dort
    bedeutet `yes-btn` 'Speichern') eine tabellenzeichnende Studie anlegen --
    `data_get_pine_tables` lieferte dabei non-empty und inhaltlich korrekt:
    `{"rows": ["A | B", "C | D"]}`, Entity-ID `fh1CuM`. Dieser manuelle Weg
    fliesst ABSICHTLICH NICHT in Produkt- oder Testcode ein (kein Tool und
    kein Test darf 'Speichern' klicken, s. `pine_compile.py`-Kernmine) --
    er ist hier nur als zusaetzlich bereits erbrachter Beleg dokumentiert.
    Der automatisierte Testfall unten bleibt ausschliesslich auf dem
    sicheren, ungebundenen Pfad und faehrt im Blockade-Zweig KEINE
    Zwangsmassnahme."""
    added_indicator_id: str | None = None

    try:
        async def scenario() -> tuple[dict, dict]:
            try:
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                set_result = await pine_source.pine_set_editor_source({"source": PRIMITIVES_SCRIPT})
                compile_result = await pine_compile.pine_compile_and_add_to_chart({})
                return set_result, compile_result
            finally:
                await connection.close_all()

        set_result, compile_result = asyncio.run(scenario())
        assert set_result["ok"] is True, set_result

        if compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart":
            assert compile_result["data"]["dialog_cancelled"] is True, compile_result
            return  # Blockade-Zweig: keine neue Studie, nichts zu extrahieren/aufzuraeumen.

        assert compile_result["ok"] is True, compile_result
        assert compile_result["data"].get("chart_effect") == "study_added", compile_result
        added_ids = compile_result["data"].get("added_indicator_ids") or []
        assert len(added_ids) == 1, compile_result
        added_indicator_id = added_ids[0]

        async def tables_scenario() -> dict:
            try:
                await asyncio.sleep(1.5)  # gemessen: Primitiven brauchen einen Moment zum Zeichnen
                return await data_pine_graphics.data_get_pine_tables({"indicator_id": added_indicator_id})
            finally:
                await connection.close_all()

        tables_result = asyncio.run(tables_scenario())
        assert tables_result["ok"] is True, tables_result
        assert tables_result["data"]["indicators"], tables_result
        tables = tables_result["data"]["indicators"][0]["tables"]
        assert tables, tables_result
        assert tables[0]["rows"] == ["A | B", "C | D"], tables_result
    finally:
        if added_indicator_id is not None:
            async def cleanup_scenario() -> dict:
                try:
                    return await chart_manage_indicator.indicator_chart_remove_by_id(
                        {"indicator_id": added_indicator_id}
                    )
                finally:
                    await connection.close_all()

            cleanup_result = asyncio.run(cleanup_scenario())
            assert cleanup_result.get("ok") is True, cleanup_result


# -- Woertliche Kernmine: fehlerfreies Pine-v5-Skript meldet has_errors:false --


def test_live_compile_v5_skript_meldet_has_errors_false(protected_chart_state) -> None:
    """Positivkontrolle: ein voellig sauberes v5-Skript liefert
    has_errors:false (ohne Anspruch auf einen Marker -- den Gegenfall MIT
    echter Warnung gibt es live nicht mehr, s. Notiz unterhalb dieses Tests).

    Robust gegenueber dem Bindungszustand der Session (Nacharbeit
    23.07.2026, 3. Runde -- s. Moduldocstring): `compile_result["data"]`
    traegt `clicked` in jedem Zweig, weil `pine_compile_and_add_to_chart` das Feld in allen
    Rueckgabepfaden setzt -- Zusage des Codes und der Registry-`returns`,
    nicht eine Messung an einzelnen Zweigen (zuvor fehlte das
    Feld in vier Pfaden, was diesen Test sporadisch mit `KeyError: 'clicked'`
    scheitern liess; Mock-Nachweis in `test_pine_compile.py`). `has_errors`
    aus `compile_result` selbst gibt es nur im ungebundenen Erfolgszweig --
    `errors_result` ueber `pine_get_compile_errors` bleibt deshalb in JEDEM Zweig
    die tragende Aussage, weil der Marker-Lint unabhaengig vom Blockieren
    des Hinzufuegens laeuft (gemessen)."""

    async def scenario() -> tuple[dict, dict, dict]:
        try:
            set_result = await pine_source.pine_set_editor_source({"source": VALID_V5_SCRIPT})
            compile_result = await pine_compile.pine_compile_and_add_to_chart({})
            errors_result = await pine_compile.pine_get_compile_errors({})
            return set_result, compile_result, errors_result
        finally:
            await connection.close_all()

    set_result, compile_result, errors_result = asyncio.run(scenario())

    assert set_result["ok"] is True, set_result
    assert compile_result["data"]["clicked"] is True, compile_result
    assert errors_result["ok"] is True, errors_result
    assert errors_result["data"]["has_errors"] is False, errors_result

    if not (compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart"):
        assert compile_result["ok"] is True, compile_result
        assert compile_result["data"]["has_errors"] is False, compile_result


# ENTFERNT (04.08.2026): `test_live_pine_get_errors_zeigt_echten_severity_4_marker_ohne_fehler`
# -- der Live-Nachweis einer echten Warnung (severity<8) haengt daran, dass
# TradingView fuer `//@version=5` + `transp=50` ueberhaupt Warn-Marker
# ausgibt. Im Lauf vom 04.08.2026 kamen null Warnungen zurueck (has_errors
# korrekt false). Welche Deprecation-Warnungen TradingView zeigt, aendert
# sich mit jeder ihrer Versions-Iterationen; ein Test, der alle paar Wochen
# ein neues Warn-Skript braucht, misst deren Release-Politik, nicht unseren
# Leseweg. Der severity-Filter selbst (4 = Warnung, 8 = Fehler) bleibt ueber
# `tests/test_pine_compile.py` bewacht, die Fehler-Richtung live ueber
# `test_live_compile_fehlerhaftes_skript_meldet_has_errors_true` unten.
# Bewusst nicht mehr live belegt: dass eine echte severity<8-Meldung als
# `warnings` und nicht als `errors` ankommt.


# -- pine_compile_and_add_to_chart: fehlerhaftes Skript zeigt severity-8-Fehler --------------


def test_live_compile_fehlerhaftes_skript_meldet_has_errors_true(protected_chart_state) -> None:
    """Robust gegenueber dem Bindungszustand der Session (Nacharbeit
    23.07.2026, 3. Runde -- s. Moduldocstring): `compile_result["data"]`
    traegt `has_errors`/`error_count`/`errors` aus dem Kompilier-Klick nur im
    ungebundenen Erfolgszweig; `errors_result` ueber `pine_get_compile_errors` bleibt
    in JEDEM Zweig die tragende Aussage (Marker-Lint unabhaengig vom
    Blockieren des Hinzufuegens, gemessen)."""

    async def scenario() -> tuple[dict, dict]:
        try:
            await pine_source.pine_set_editor_source({"source": BROKEN_SCRIPT})
            compile_result = await pine_compile.pine_compile_and_add_to_chart({})
            errors_result = await pine_compile.pine_get_compile_errors({})
            return compile_result, errors_result
        finally:
            await connection.close_all()

    compile_result, errors_result = asyncio.run(scenario())

    assert errors_result["ok"] is True, errors_result
    assert errors_result["data"]["has_errors"] is True, errors_result
    assert errors_result["data"]["error_count"] >= 1, errors_result
    assert any(e["severity"] >= 8 for e in errors_result["data"]["errors"]), errors_result

    if not (compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart"):
        assert compile_result["ok"] is True, compile_result  # Tool-Aufruf gelingt, das SKRIPT hat Fehler
        assert compile_result["data"]["has_errors"] is True, compile_result
        assert compile_result["data"]["error_count"] >= 1
        assert any(e["severity"] >= 8 for e in compile_result["data"]["errors"])


# -- Laufzeitfehler ueber status(), Marker sehen ihn nicht --


def test_live_pine_get_runtime_errors_erkennt_garantierten_laufzeitfehler(
    protected_chart_state,
) -> None:
    """Woertlicher Kernmine-Nachweis: `array.get()` ausserhalb
    der Grenzen kompiliert sauber (KEIN Compile-Marker) und scheitert erst
    beim Rechnen -- sichtbar wird das ausschliesslich ueber den
    eigenstaendigen Leseweg: `pine_get_runtime_errors` liefert Code,
    aufgeloeste Meldung (kein '{...}' mehr) und Zeilennummer aus dem
    Objekt-API-Weg `dataSources()[i].status()`. `pine_compile_and_add_to_chart`
    aeussert sich dazu bewusst NICHT (s. dortiger Moduldocstring). Legt eine
    eigene Teststudie an und entfernt sie im `finally` -- unabhaengig vom
    Testausgang."""
    added_indicator_id: str | None = None
    try:
        async def scenario() -> tuple[dict, dict]:
            try:
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                set_result = await pine_source.pine_set_editor_source({"source": RUNTIME_ERROR_SCRIPT})
                compile_result = await pine_compile.pine_compile_and_add_to_chart({})
                return set_result, compile_result
            finally:
                await connection.close_all()

        set_result, compile_result = asyncio.run(scenario())
        assert set_result["ok"] is True, set_result

        if compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart":
            assert compile_result["data"]["dialog_cancelled"] is True, compile_result
            return  # Blockade-Zweig (Session bereits an ein Skript gebunden): keine neue Studie, nichts zu pruefen/aufzuraeumen.

        assert compile_result["ok"] is True, compile_result
        assert compile_result["data"].get("chart_effect") == "study_added", compile_result
        added_ids = compile_result["data"].get("added_indicator_ids") or []
        assert len(added_ids) == 1, compile_result
        added_indicator_id = added_ids[0]

        # Kernmine Teil 1: die Compile-Marker sehen den Laufzeitfehler NICHT --
        # das Skript kompiliert sauber.
        assert compile_result["data"]["has_errors"] is False, compile_result
        # Kernmine Teil 2: pine_compile_and_add_to_chart aeussert sich zum
        # Laufzeit-Zustand GAR NICHT (Festlegung vom 02.08.2026, s.
        # Moduldocstring tools/pine_compile.py) -- der Laufzeitfehler wird
        # ausschliesslich ueber den eigenstaendigen Leseweg unten sichtbar.
        assert compile_result["warnings"] == [], compile_result

        async def runtime_errors_scenario() -> dict:
            try:
                return await pine_runtime_errors.pine_get_runtime_errors({"indicator_id": added_indicator_id})
            finally:
                await connection.close_all()

        errors_result = asyncio.run(runtime_errors_scenario())
        assert errors_result["ok"] is True, errors_result
        assert errors_result["side_effects"] == []  # reiner Lesezugriff
        study = errors_result["data"]["indicators"][0]
        assert study["has_runtime_error"] is True, study
        assert study["code"] == "RE10045", study
        assert "{" not in study["message"] and "}" not in study["message"], study  # Platzhalter aufgeloest
        assert study["line"] is not None, study
        assert study["raw"]["type"] == 3, study  # Rohfelder unveraendert daneben
    finally:
        if added_indicator_id is not None:
            async def cleanup_scenario() -> dict:
                try:
                    return await chart_manage_indicator.indicator_chart_remove_by_id(
                        {"indicator_id": added_indicator_id}
                    )
                finally:
                    await connection.close_all()

            cleanup_result = asyncio.run(cleanup_scenario())
            assert cleanup_result.get("ok") is True, cleanup_result


# -- Kernmine "kein Tool darf versehentlich speichern": Button nicht gefunden --


def test_live_compile_button_nicht_gefunden_klickt_nichts_anderes(
    protected_chart_state, monkeypatch
) -> None:
    """Echte DOM-Abfrage gegen die laufende Seite mit absichtlich falschem
    data-qa-id (kein solcher Button existiert) -- beweist den echten
    Wirkpfad: `clicked:false`, und die Studien-Anzahl des Charts bleibt
    exakt unveraendert (nichts anderes wurde geklickt/kompiliert)."""
    monkeypatch.setattr(pine_common, "CLICK_COMPILE_EXPRESSION", BOGUS_COMPILE_EXPRESSION)

    async def scenario() -> tuple[dict, dict, dict]:
        try:
            before = await _fresh_state()
            result = await pine_compile.pine_compile_and_add_to_chart({})
            after = await _fresh_state()
            return before, result, after
        finally:
            await connection.close_all()

    before, result, after = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "compile_button_unavailable"
    assert result["data"]["reason"] == "button_not_found"
    assert len(before["indicators"]) == len(after["indicators"])  # nichts wurde angelegt/veraendert


# -- Kernmine: TradingViews "Ungespeicherte Aenderungen"-Dialog wird nie mit "Speichern" beantwortet --


def test_live_compile_ungespeicherte_aenderungen_blockiert_hinzufuegen(protected_chart_state) -> None:
    """Live-Nachweis des per Screenshot entdeckten Befunds (23.07.2026, s.
    Moduldocstring): eine an ein gespeichertes Skript gebundene, geaenderte
    Session zeigt beim Klick auf 'Dem Chart hinzufuegen' TradingViews eigenen
    'Ungespeicherte Aenderungen'-Dialog -- `pine_compile_and_add_to_chart` beantwortet ihn
    AUSSCHLIESSLICH mit 'Abbrechen', meldet ok:false, und die Chart-Studien
    bleiben unveraendert (unabhaengiger `chart_get_state`-Vergleich vor/nach).
    Robust gegenueber der Ausgangslage der Session: laeuft diese eine ganz
    seltene Kombination gegen eine zufaellig unbenutzte Session, greift die
    Kernmine nicht -- dann wird der Erfolgspfad geprueft (`chart_effect`
    vorhanden, kein Dialog), keiner der beiden Zweige wird stillschweigend
    uebersprungen."""
    test_source = f'//@version=6\nindicator("TV_MCP_LIVE_TEST_DIALOGCHECK_{secrets.token_hex(4)}")\nplot(close)\n'

    async def scenario() -> tuple[dict, dict, dict, dict]:
        try:
            before = await _fresh_state()
            set_result = await pine_source.pine_set_editor_source({"source": test_source})
            compile_result = await pine_compile.pine_compile_and_add_to_chart({})
            after = await _fresh_state()
            return before, set_result, compile_result, after
        finally:
            await connection.close_all()

    before, set_result, compile_result, after = asyncio.run(scenario())

    assert set_result["ok"] is True, set_result

    if compile_result["ok"] is False and compile_result["status"] == "unsaved_changes_block_add_to_chart":
        assert compile_result["data"]["dialog_cancelled"] is True, compile_result
        assert compile_result["warnings"], compile_result
        assert len(before["indicators"]) == len(after["indicators"])  # nichts wurde angelegt -- Dialog blockierte
    else:
        # Seltener Fall: Session war unbenutzt/unbunden -- kein Dialog, echter Erfolgspfad.
        assert compile_result["ok"] is True, compile_result
        assert "chart_effect" in compile_result["data"], compile_result


# -- pine_save: NUR gegen ein eigens angelegtes Test-Skript -----------------


def test_live_pine_save_gegen_eigens_angelegtes_testskript(protected_chart_state) -> None:
    """Robust gegenueber beiden moeglichen Ausgangslagen der warmen Browser-
    Sitzung (s. Moduldocstring): ist die Session noch an KEIN Skript
    gebunden, erscheint der Namensdialog und `pine_save` speichert wirklich
    (status: saved_new) -- ist sie es (der Regelfall bei jedem Testlauf nach
    dem ersten), greift die Kernmine ('bound_to_different_script'):
    der zufaellige `test_name` passt nicht zum gebundenen Skript, `pine_save`
    bricht VOR jedem Ctrl+S ab. Beide Zweige werden geprueft, keiner wird
    stillschweigend uebersprungen. Der aeltere Sicherheitsnetz-Status
    ('saved_without_naming_dialog') bleibt als seltener Randfall zulaessig --
    er greift nur, wenn die Bindungspruefung selbst faelschlich 'ungebunden'
    meldete.

    Teardown: die Aufraeumung folgt dem Kontostand
    (`pine_scripts_state_guard.py`), nicht diesem Zweig -- auch der
    'saved_without_naming_dialog'-Randfall meldet zwar `ok:false`, kann aber
    trotzdem gespeichert haben (derselbe Fall, den der Kontostands-Waechter
    generell abfaengt); der Zweig unten entscheidet deshalb nur noch, ob die
    Rueecklese-Belege geprueft werden, nicht mehr, ob aufgeraeumt wird."""
    test_name = f"zz_test_pine_smoke_{secrets.token_hex(4)}"
    test_source = f'//@version=6\nindicator("{test_name}")\nplot(close)\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        # Sicher an dieser Stelle (und nur hier): der Testkoerper hat noch
        # nichts angelegt, ein Skip verwirft also keinen echten Fehlschlag.
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        async def scenario() -> tuple[dict, dict, dict]:
            try:
                await pine_scripts.pine_create_editor_template({"script_type": "indicator"})
                set_result = await pine_source.pine_set_editor_source({"source": test_source})
                save_result = await pine_save.pine_save({"name": test_name})
                return set_result, save_result, {}
            finally:
                await connection.close_all()

        set_result, save_result, _ = asyncio.run(scenario())
        assert set_result["ok"] is True, set_result

        if save_result["ok"] is False:
            # Kernmine: Session bereits an ein ANDERES Skript
            # gebunden -- 'bound_to_different_script' wird VOR jedem Ctrl+S
            # erkannt (Hauptpfad). 'saved_without_naming_dialog' bleibt als
            # Sicherheitsnetz zulaessig, falls die Bindungspruefung selbst
            # 'ungebunden' meldete, Ctrl+S aber dennoch direkt speicherte --
            # und DABEI dennoch gespeichert haben kann; die Aufraeumung im
            # `finally` prueft das ueber den Kontostand, nicht ueber diesen
            # Zweig.
            assert save_result["status"] in ("bound_to_different_script", "saved_without_naming_dialog"), save_result
            assert save_result["warnings"], save_result
            return

        assert save_result["data"]["saved"] is True, save_result

        async def followup_scenario() -> tuple[dict, dict]:
            try:
                list_result = await pine_scripts.pine_list_scripts({})
                open_result = await pine_scripts.pine_get_script_source({"name": test_name})
                return list_result, open_result
            finally:
                await connection.close_all()

        list_result, open_result = asyncio.run(followup_scenario())

        assert list_result["ok"] is True, list_result
        names = {s["editor_name"] for s in list_result["data"]["scripts"]}
        assert test_name in names, (test_name, names)
        assert open_result["ok"] is True, open_result
        # Gemessen (23.07.2026): die TradingView-Cloud liefert den Quelltext beim
        # Zurueckladen mit CRLF-Zeilenenden zurueck, unabhaengig vom LF-Original --
        # eine Normalisierung ihres Speichers, kein Fehler unserer Seite.
        assert open_result["data"]["source"].replace("\r\n", "\n") == test_source
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_pine_save_saved_updated_erfolgspfad_ueber_selbst_hergestellte_bindung(
    protected_chart_state,
) -> None:
    """End-zu-Ende-Beleg fuer den `saved_updated`-Erfolgspfad, ausdruecklich
    aus einer Ausgangslage heraus, in der die Session an ein ANDERES eigenes
    Skript gebunden ist -- der Regelfall im Vollauf, weil vorangegangene
    Pine-Tests die Session binden.

    Ablauf, in vier Schritten:
    1. Zielskript (`test_name`) ueber `_create_cloud_script_via_new_and_save()`
       anlegen -- damit existiert es in der Cloud, unabhaengig vom
       Ausgangszustand der Session (der Helfer entbindet vorher selbst ueber
       `pine_create_editor_template`).
    2. Ein ZWEITES, ANDERES eigenes Skript (`other_name`) auf demselben Weg
       anlegen -- die Session ist danach ausdruecklich an dieses ANDERE
       Skript gebunden, nicht an das Ziel. Das ist die geforderte
       Ausgangslage, hier selbst hergestellt statt abgewartet, und wird
       direkt im Anschluss gemessen und geprueft.
    3. `tools.pine_bind.pine_bind()` stellt den Bindungszeiger auf das
       bereits bestehende Zielskript um -- der eigentliche Ersatz fuer den
       frueher genutzten "Umbenennen..."-Umweg (`_bind_via_rename_menu()`,
       s. Moduldocstring): dieser Weg funktioniert AUSDRUECKLICH auch dann,
       wenn die Session bereits an ein anderes Skript gebunden ist, weil er
       ueber TradingViews Oeffnen-Dialog laeuft statt ueber eine Neuanlage.
    4. Kernmine dieses Tests bleibt unveraendert: Inhalt aendern, mit
       PASSENDEM Namen ueber den regulaeren Produktweg (`pine_save`) erneut
       speichern -> muss `saved_updated` sein (direktes Ctrl+S, kein
       Namensdialog), weil die Bindung aus Schritt 3 zum angeforderten Namen
       passt. Pflicht-Rueecklesung ueber `pine_get_script_source` danach (ein gruener
       Status allein belegt keine Speicherung -- Kernlehre): neuer Marker
       muss da sein, alter weg.

    Artefakt-Strategie: die Aufraeumung folgt dem Kontostand
    (`pine_scripts_state_guard.py`), nicht einer selbst gefuehrten
    `created`-Buchfuehrung -- ein Ueberschuss gegenueber der Vorher-Menge mit
    `zz_test_`-Praefix wird entfernt (hier: BEIDE selbst angelegten
    Skripte), auch wenn dieser Test seinen Erfolg nie verbucht hat. Kein
    Bestandsskript wird geoeffnet, gebunden, gespeichert oder geloescht --
    nur das hier selbst angelegte."""
    test_name = f"zz_test_saved_updated_{secrets.token_hex(4)}"
    other_name = f"zz_test_saved_updated_other_{secrets.token_hex(4)}"
    marker_initial = f"MARKER_INITIAL_{secrets.token_hex(4)}"
    marker_updated = f"MARKER_UPDATED_{secrets.token_hex(4)}"
    source_initial = f'//@version=6\nindicator("{test_name}")\nplot(close)\n// {marker_initial}\n'
    source_updated = f'//@version=6\nindicator("{test_name}")\nplot(close)\n// {marker_updated}\n'
    source_other = f'//@version=6\nindicator("{other_name}")\nplot(close)\n'

    scripts_before = snapshot_ids_now()
    if scripts_before is None:
        # Sicher an dieser Stelle (und nur hier): der Testkoerper hat noch
        # nichts angelegt, ein Skip verwirft also keinen echten Fehlschlag.
        pytest.skip("Cloud-Skript-Inventar vor dem Testlauf nicht lesbar -- Live-Voraussetzung fehlt")

    try:
        # Schritte 1+2: Zielskript UND ein davon verschiedenes Skript
        # anlegen. Nach Schritt 2 steht die geforderte Ausgangslage --
        # Session an ein ANDERES Skript gebunden -- und wird unten gemessen.
        async def setup_scenario() -> tuple[dict, dict, dict, dict, dict, dict, dict]:
            try:
                client, _config, failure = await resolve_chart_client({})
                assert failure is None, failure

                new_target, set_target, save_target = await _create_cloud_script_via_new_and_save(
                    test_name, source_initial
                )
                new_other, set_other, save_other = await _create_cloud_script_via_new_and_save(
                    other_name, source_other
                )
                # pine_save schliesst den Editor nach jedem Aufruf immer
                # (s. pine_save.py) -- der Bindungszeiger sitzt am
                # Titel-Button, der nur bei offenem Editor im DOM haengt.
                # Vor dem Lesen deshalb selbst wieder oeffnen, statt eine
                # offene Session vorauszusetzen, und den Erfolg pruefen.
                assert await pine_common.ensure_editor_open(client)
                binding_other = await pine_common.get_binding_state(client)

                return new_target, set_target, save_target, new_other, set_other, save_other, binding_other
            finally:
                await connection.close_all()

        (
            new_target,
            set_target,
            save_target,
            new_other,
            set_other,
            save_other,
            binding_other,
        ) = asyncio.run(setup_scenario())

        assert new_target["ok"] is True, new_target
        assert set_target["ok"] is True, set_target
        assert save_target["ok"] is True and save_target["status"] == "saved_new", save_target

        assert new_other["ok"] is True, new_other
        assert set_other["ok"] is True, set_other
        assert save_other["ok"] is True and save_other["status"] == "saved_new", save_other

        # Beleg der geforderten Ausgangslage: die Session steht ausdruecklich
        # auf `other_name`, einem ANDEREN Skript als dem gleich
        # angesteuerten Ziel -- gemessen, nicht angenommen.
        assert binding_other.get("ok") is True and binding_other.get("bound") is True, binding_other
        other_bound_name = (binding_other.get("script_name") or "").strip().lower()
        other_bound_title = (binding_other.get("script_title") or "").strip().lower()
        assert other_name.lower() in (other_bound_name, other_bound_title), binding_other
        assert test_name.lower() not in (other_bound_name, other_bound_title), binding_other

        # Schritt 3 -- der eigentliche Ersatzmechanismus: pine_bind stellt
        # den Bindungszeiger auf das bereits bestehende Zielskript um,
        # OBWOHL die Session gerade an ein anderes Skript gebunden ist.
        async def rebind_scenario() -> dict:
            try:
                return await pine_bind.pine_bind({"name": test_name})
            finally:
                await connection.close_all()

        bind_result = asyncio.run(rebind_scenario())
        assert bind_result["ok"] is True, bind_result
        assert bind_result["status"] == "bound", bind_result
        assert (bind_result["data"].get("bound_script_name") or "").strip().lower() == test_name.lower(), bind_result
        assert (
            bind_result["data"].get("previous_script_name") or ""
        ).strip().lower() == other_name.lower(), bind_result

        # Schritt 4 -- die eigentliche Kernmine dieses Tests: Inhalt aendern,
        # mit PASSENDEM Namen ueber den regulaeren Produktweg erneut
        # speichern -> muss saved_updated sein (direktes Ctrl+S, kein
        # Namensdialog), weil die Bindung aus Schritt 3 zum angeforderten
        # Namen passt.
        async def update_scenario() -> tuple[dict, dict]:
            try:
                set_result = await pine_source.pine_set_editor_source({"source": source_updated})
                save_result = await pine_save.pine_save({"name": test_name})
                return set_result, save_result
            finally:
                await connection.close_all()

        update_set_result, update_save_result = asyncio.run(update_scenario())
        assert update_set_result["ok"] is True, update_set_result
        assert update_save_result["ok"] is True, update_save_result
        assert update_save_result["status"] == "saved_updated", update_save_result
        assert update_save_result["data"]["saved"] is True, update_save_result

        # Pflicht-Rueecklesung (Kernlehre: ein gruener Status
        # allein belegt keine Speicherung): neuer Marker muss da sein, alter weg.
        async def readback_scenario() -> dict:
            try:
                return await pine_scripts.pine_get_script_source({"name": test_name})
            finally:
                await connection.close_all()

        open_result = asyncio.run(readback_scenario())
        assert open_result["ok"] is True, open_result
        read_source = open_result["data"]["source"].replace("\r\n", "\n")
        assert marker_updated in read_source, (marker_updated, read_source)
        assert marker_initial not in read_source, (marker_initial, read_source)
    finally:
        cleanup = cleanup_new_test_scripts_now(scripts_before)
        assert cleanup["after_count"] == cleanup["before_count"], cleanup


def test_live_pine_get_script_source_nichtvorhandenes_skript_scheitert_sauber(protected_chart_state) -> None:
    async def scenario() -> dict:
        try:
            return await pine_scripts.pine_get_script_source({"name": "ZZZ_NICHT_VORHANDEN_XYZ_123_TV_MCP"})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert result["ok"] is False
    assert result["status"] == "script_not_found"


# -- pine_lint_source_text_offline: rein, kein Browserzugriff (Sanity live mit echtem Quelltext) --


def test_live_pine_analyze_gegen_echten_geladenen_quelltext(protected_chart_state) -> None:
    """Selbststaendig: setzt zuerst einen bekannten Quelltext, statt sich auf
    liegengebliebenen Editor-Inhalt fruehere Tests zu verlassen (der Pine-
    Editor ist eine geteilte Sitzung -- kein Test soll implizit vom
    Nachbartest abhaengen)."""

    async def scenario() -> tuple[dict, dict]:
        try:
            await pine_source.pine_set_editor_source({"source": UMLAUT_SOURCE})
            source_result = await pine_source.pine_get_editor_source({})
            analyze_result = await pine_analyze.pine_lint_source_text_offline({"source": source_result["data"]["source"]})
            return source_result, analyze_result
        finally:
            await connection.close_all()

    source_result, analyze_result = asyncio.run(scenario())

    assert source_result["ok"] is True, source_result
    assert analyze_result["ok"] is True, analyze_result
    assert isinstance(analyze_result["data"]["issue_count"], int)
