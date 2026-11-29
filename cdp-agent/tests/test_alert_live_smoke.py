# free signals: https://194-242-56-10.sslip.io/m/gh
"""Live-Smoke-Test der Tool-Gruppe Alarme -- `tv_alert_list_definitions` (rein lesend,
gegen die echten Alarme des Nutzerkontos) sowie, weiter unten,
`tv_alert_create_price_alert`/`tv_alert_delete_one_by_id` (ausschließlich auf `zz_test_`-
präfigierten Testalarmen, über `protected_test_alerts`, s.
`alert_state_guard.py`). `tv_alert_delete_one_by_id` löscht ausschließlich EINEN Alarm
über seine `alert_id` -- einen Sammel-Löschweg gibt es bewusst nicht, mittlerweile
auch nicht mehr als Parameter im Schema (s. `tools/alert_delete.py`).

Der erste Testblock nagelt sich NICHT auf die konkreten Alarme des Kontos
fest (die können sich ändern), sondern prüft die Struktur: Kontrakt-Ergebnis,
jeder Eintrag trägt eine numerische `alert_id` und ein voll qualifiziertes
Symbol (Doppelpunkt), ein vorhandener `threshold` ist eine Zahl, kein String.

Ein zweiter Test belegt die Panel-Vorbedingung: die Widgetbar wird bewusst
auf die Watchlist gestellt (die Kopf-Anker des Alarm-Panels fehlen dann
vollständig im DOM), `tv_alert_list_definitions` muss die Vorbedingung selbst herstellen
und trotzdem liefern.

Symbol `BINANCE:BTCUSDT` -- die schreibenden Tests stellen es zu Beginn selbst
her (`_ensure_test_symbol`, Rückstellung über `protected_chart_state`), statt
es vom Testlayout vorauszusetzen. Schwellenwerte weit
vom Kurs entfernt und richtungsabhängig sicher gewählt: `greater_than`
deutlich ÜBER dem Kurs (200000), `less_than`/`crossing` deutlich UNTER dem
Kurs (1) -- "weit entfernt" ist keine Richtung, dieselbe Schwelle wäre bei
`less_than` sofort erfüllt (gemessen).

Ein normaler Testlauf überspringt diese Datei. Manuell anstoßen mit:
    .venv\\Scripts\\python.exe -m pytest -m live tests/test_alert_live_smoke.py
"""

from __future__ import annotations

import asyncio

import pytest

import alert_state_guard
from cdp import connection
from tools import alert_delete, alert_log, alert_read, alert_write, chart_control
from tools.chart_common import resolve_chart_client
from tools.contract import has_contract_fields
from tools.ui_panel import _toggle_widgetbar_panel

pytestmark = pytest.mark.live

SYMBOL = "BINANCE:BTCUSDT"


# Kulisse selbst herstellen statt voraussetzen. `alert_create_price_alert`
# prueft das Wunschsymbol gegen das Chart-Symbol (`symbol_mismatch`, s.
# `tools/alert_write.py`) -- stand das Testlayout auf einem anderen Symbol,
# scheiterten alle schreibenden Alarm-Tests, ohne dass am Werkzeug etwas
# defekt war. Die Rueckstellung uebernimmt `protected_chart_state`.
async def _ensure_test_symbol() -> None:
    result = await chart_control.chart_set_symbol({"symbol": SYMBOL})
    assert result["ok"] is True, result


@pytest.fixture(autouse=True, scope="module")
def _restore_watchlist_panel_afterwards():
    """Hinterlässt die Widgetbar wieder auf der Watchlist, unabhängig davon,
    auf welcher Seite die Tests sie zurücklassen -- derselbe Grundsatz wie
    bei jedem anderen Live-Test dieser Suite: der Arbeitsplatz steht danach
    so, wie er vorgefunden wurde."""
    yield

    async def _reset() -> None:
        client, _config, failure = await resolve_chart_client({})
        if failure is not None:
            return
        try:
            await _toggle_widgetbar_panel(client, "watchlist", "open")
        finally:
            await connection.close_all()

    asyncio.run(_reset())


async def _read_alerts() -> dict:
    client, _config, failure = await resolve_chart_client({})
    if failure is not None:
        pytest.skip(f"Chart-Client nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
    try:
        return await alert_read.alert_list_definitions({})
    finally:
        await connection.close_all()


def test_live_alert_list_liefert_kontrakt_und_plausible_struktur() -> None:
    result = asyncio.run(_read_alerts())

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    alerts = result["data"]["alerts"]
    assert result["data"]["count"] == len(alerts), result

    for alert in alerts:
        assert isinstance(alert["alert_id"], (int, float)), alert
        assert isinstance(alert["symbol"], str) and ":" in alert["symbol"], alert
        threshold = alert["threshold"]
        if threshold is not None:
            assert isinstance(threshold, (int, float)) and not isinstance(threshold, bool), alert


async def _read_alerts_after_forcing_watchlist_panel() -> dict:
    client, _config, failure = await resolve_chart_client({})
    if failure is not None:
        pytest.skip(f"Chart-Client nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
    try:
        forced = await _toggle_widgetbar_panel(client, "watchlist", "open")
        assert forced.get("ok") is True, forced
        return await alert_read.alert_list_definitions({})
    finally:
        await connection.close_all()


def test_live_alert_list_stellt_panel_vorbedingung_selbst_her() -> None:
    """Widgetbar bewusst vorher auf die Watchlist gestellt -- `tv_alert_list_definitions`
    muss das Alarm-Panel selbst öffnen und trotzdem liefern, statt den
    Panel-Zustand vorauszusetzen."""
    result = asyncio.run(_read_alerts_after_forcing_watchlist_panel())

    assert result["ok"] is True, result


async def _read_alerts_after_forcing_protokoll_tab() -> dict:
    """Stellt das Alarm-Panel her und klickt danach absichtlich auf den
    ZWEITEN Reiter ("Protokoll", Index 1) -- sprachunabhängig über Position,
    kein Text. Genau dieser Zustand entsteht real, sobald ein Alarm auslöst
    (der Reiter wechselt dann automatisch), und überlebt sowohl
    `Browser.close` als auch `system_ensure_chart_session_ready`."""
    client, _config, failure = await resolve_chart_client({})
    if failure is not None:
        pytest.skip(f"Chart-Client nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
    try:
        opened = await _toggle_widgetbar_panel(client, "alerts", "open")
        assert opened.get("ok") is True, opened

        forced = await client.evaluate(
            """(() => {
              const container = document.querySelector('[data-qa-id="alerts-widget-header-tabs"]');
              if (!container) return { ok: false, reason: "tabs_not_found" };
              const tabs = container.querySelectorAll('button[role="tab"]');
              if (tabs.length < 2) return { ok: false, reason: "not_enough_tabs" };
              tabs[1].click();
              return { ok: true, selected: tabs[1].getAttribute("aria-selected") };
            })();"""
        )
        assert forced.get("ok") is True, forced
        assert forced.get("selected") == "true", forced  # Beleg: Reiter "Protokoll" ist jetzt wirklich aktiv

        return await alert_read.alert_list_definitions({})
    finally:
        await connection.close_all()


def test_live_alert_list_stellt_reiter_vorbedingung_selbst_her() -> None:
    """Reiter absichtlich auf 'Protokoll' gestellt (Index 1) -- `tv_alert_list_definitions`
    muss den Reiter 'Alarme' selbst herstellen und trotzdem liefern,
    statt den Reiter-Zustand vorauszusetzen (derselbe Fehler wie beim
    Panel-Zustand oben, hier am Reiter innerhalb des bereits offenen
    Panels)."""
    result = asyncio.run(_read_alerts_after_forcing_protokoll_tab())

    assert result["ok"] is True, result
    assert result["data"]["count"] >= 0, result


# -- tv_alert_create_price_alert / tv_alert_delete_one_by_id --------------------------------------


def test_live_alert_create_alle_bedingungsarten_und_delete(protected_test_alerts, protected_chart_state) -> None:
    """Vollständiger Durchlauf: Validierungs-Fehlschläge OHNE Kontozugriff
    (kein Alarm entsteht, Liste vorher==nachher), alle drei Bedingungsarten
    einzeln angelegt und über `tv_alert_list_definitions` roh zurückgelesen, danach
    einzeln gelöscht."""

    async def scenario() -> dict:
        protokoll: dict = {}

        await _ensure_test_symbol()

        vor_liste = await alert_read.alert_list_definitions({})
        assert vor_liste["ok"] is True, vor_liste

        # -- Fehlschlag ohne Kontozugriff: unbekannte Bedingungsart --------
        bad_condition = await alert_write.alert_create_price_alert(
            {"condition": "unsinnige_bedingung", "threshold": 1.0, "name": "zz_test_bad_condition"}
        )
        assert bad_condition["ok"] is False, bad_condition
        assert bad_condition["status"] == "invalid_parameter", bad_condition

        nach_bad_condition = await alert_read.alert_list_definitions({})
        assert nach_bad_condition["data"]["alerts"] == vor_liste["data"]["alerts"], (
            "Liste nach fehlerhaftem condition-Aufruf verändert -- kein leerer Fehlschlag",
            vor_liste["data"]["alerts"],
            nach_bad_condition["data"]["alerts"],
        )

        # -- Fehlschlag ohne Kontozugriff: abweichendes Wunschsymbol -------
        bad_symbol = await alert_write.alert_create_price_alert(
            {
                "condition": "crossing",
                "threshold": 1.0,
                "name": "zz_test_bad_symbol",
                "symbol": "NASDAQ:AAPL",
            }
        )
        assert bad_symbol["ok"] is False, bad_symbol
        assert bad_symbol["status"] == "symbol_mismatch", bad_symbol

        nach_bad_symbol = await alert_read.alert_list_definitions({})
        assert nach_bad_symbol["data"]["alerts"] == vor_liste["data"]["alerts"], (
            "Liste nach abweichendem Symbol verändert -- kein leerer Fehlschlag",
            vor_liste["data"]["alerts"],
            nach_bad_symbol["data"]["alerts"],
        )

        # -- Drei Bedingungsarten, einzeln angelegt und zurückgelesen -----
        cases = [
            ("crossing", 1.0, "zz_test_crossing", "cross"),
            ("greater_than", 200000.0, "zz_test_greater", "greater"),
            ("less_than", 1.0, "zz_test_less", "less"),
        ]
        created_ids = []
        for condition, threshold, name, expected_raw_condition in cases:
            create_result = await alert_write.alert_create_price_alert(
                {"condition": condition, "threshold": threshold, "name": name, "symbol": SYMBOL}
            )
            assert create_result["ok"] is True, create_result
            alert_id = create_result["data"]["alert_id"]
            created_ids.append(alert_id)
            protokoll[condition] = create_result["data"]

            listed = await alert_read.alert_list_definitions({})
            entry = next((a for a in listed["data"]["alerts"] if a["alert_id"] == alert_id), None)
            assert entry is not None, (condition, listed["data"]["alerts"])
            assert entry["condition"] == expected_raw_condition, entry
            assert entry["threshold"] == threshold, entry
            assert entry["symbol"] == SYMBOL, entry
            assert entry["notify_email"] is False, entry
            assert entry["notify_mobile_push"] is False, entry

        # -- Delete: unbekannte Kennung -------------------------------------
        delete_missing = await alert_delete.alert_delete_one_by_id({"alert_id": -1})
        assert delete_missing["ok"] is False, delete_missing
        assert delete_missing["status"] == "alert_not_found", delete_missing

        # -- Eigene Testalarme wieder löschen, einzeln zurückgelesen ------
        for alert_id in created_ids:
            before_delete = await alert_read.alert_list_definitions({})
            before_count = before_delete["data"]["count"]
            delete_result = await alert_delete.alert_delete_one_by_id({"alert_id": alert_id})
            assert delete_result["ok"] is True, delete_result
            assert delete_result["data"]["before_count"] == before_count, delete_result
            assert delete_result["data"]["after_count"] == before_count - 1, delete_result

            after_delete = await alert_read.alert_list_definitions({})
            assert not any(a["alert_id"] == alert_id for a in after_delete["data"]["alerts"]), (
                alert_id,
                after_delete["data"]["alerts"],
            )

        return protokoll

    protokoll = asyncio.run(scenario())
    assert protokoll["crossing"]["condition"] == "crossing"
    assert protokoll["greater_than"]["condition"] == "greater_than"
    assert protokoll["less_than"]["condition"] == "less_than"


def test_live_alert_delete_findet_zeile_ueber_id_bei_identischem_anzeigetext(
    protected_test_alerts, protected_chart_state
) -> None:
    """Zwei Alarme mit identischer, automatisch erzeugter Anzeigenachricht
    (gleiche condition/threshold/symbol, `message` bleibt leer -> TradingView
    baut denselben Text), unterschiedlichem Name -- früher für BEIDE
    `row_ambiguous`, weil die Zeile über den Anzeigetext gesucht wurde. Jetzt
    einzeln über die `alert_id` löschbar, weil die DOM-Zeile über den
    React-Fiber (`memoizedProps.state.id`) gefunden wird, nicht über den
    Text. Legt seine zwei Testalarme selbst an, löscht beide gezielt und
    einzeln, prüft nach JEDEM Löschvorgang die volle ID-Menge."""

    async def scenario() -> dict:
        await _ensure_test_symbol()

        vor_liste = await alert_read.alert_list_definitions({})
        assert vor_liste["ok"] is True, vor_liste
        vor_ids = {a["alert_id"] for a in vor_liste["data"]["alerts"]}

        create_a = await alert_write.alert_create_price_alert(
            {"condition": "greater_than", "threshold": 200000.0, "name": "zz_test_dup_a", "symbol": SYMBOL}
        )
        assert create_a["ok"] is True, create_a
        id_a = create_a["data"]["alert_id"]

        create_b = await alert_write.alert_create_price_alert(
            {"condition": "greater_than", "threshold": 200000.0, "name": "zz_test_dup_b", "symbol": SYMBOL}
        )
        assert create_b["ok"] is True, create_b
        id_b = create_b["data"]["alert_id"]

        nach_anlegen = await alert_read.alert_list_definitions({})
        assert nach_anlegen["ok"] is True, nach_anlegen
        alerts_by_id = {a["alert_id"]: a for a in nach_anlegen["data"]["alerts"]}
        assert id_a in alerts_by_id and id_b in alerts_by_id, (id_a, id_b, alerts_by_id)
        # Beleg: identischer Anzeigetext, unterschiedlicher Name -- genau der
        # Fall, an dem die frühere, textbasierte Suche für BEIDE Alarme
        # scheiterte (row_ambiguous).
        assert alerts_by_id[id_a]["message"] == alerts_by_id[id_b]["message"], alerts_by_id
        assert alerts_by_id[id_a]["name"] != alerts_by_id[id_b]["name"], alerts_by_id

        ids_vor_erstem_delete = {a["alert_id"] for a in nach_anlegen["data"]["alerts"]}

        delete_a = await alert_delete.alert_delete_one_by_id({"alert_id": id_a})
        assert delete_a["ok"] is True, delete_a
        assert delete_a["status"] == "ok", delete_a

        nach_erstem_delete = await alert_read.alert_list_definitions({})
        ids_nach_erstem_delete = {a["alert_id"] for a in nach_erstem_delete["data"]["alerts"]}
        # Genau EINE ID verschwunden -- die angeforderte, keine andere,
        # insbesondere NICHT id_b trotz identischem Anzeigetext.
        assert ids_vor_erstem_delete - ids_nach_erstem_delete == {id_a}, (
            ids_vor_erstem_delete,
            ids_nach_erstem_delete,
        )
        assert id_b in ids_nach_erstem_delete, ids_nach_erstem_delete

        delete_b = await alert_delete.alert_delete_one_by_id({"alert_id": id_b})
        assert delete_b["ok"] is True, delete_b
        assert delete_b["status"] == "ok", delete_b

        nach_zweitem_delete = await alert_read.alert_list_definitions({})
        ids_nach_zweitem_delete = {a["alert_id"] for a in nach_zweitem_delete["data"]["alerts"]}
        assert ids_nach_zweitem_delete == vor_ids, (
            "Alarmbestand nach beiden Löschungen weicht vom Ausgangszustand ab",
            vor_ids,
            ids_nach_zweitem_delete,
        )

        return {"id_a": id_a, "id_b": id_b}

    result = asyncio.run(scenario())
    assert result["id_a"] != result["id_b"], result


# -- Zustandsschutz der Testalarme, beide Richtungen ------------------------


def test_live_waechter_entfernt_testalarm_auch_bei_erzwungenem_fehlschlag_und_laesst_fremde_alarme_in_ruhe(
    pytester,
) -> None:
    """Rot->Grün-Nachweis für `alert_state_guard.protected_test_alerts`
    selbst -- isolierte, aber echte Pytest-Session (Vorbild
    `test_watchlist_live_smoke.py`): ein generierter Test benutzt die ECHTE
    Fixture, legt einen `zz_test_`-Alarm an und wirft danach absichtlich
    eine Ausnahme. Die äußere Assertion sieht dessen Fehlschlag -- das ist
    der Beweis, dass wirklich mitten im Test abgebrochen wurde, keine
    Attrappe. Danach wird UNABHÄNGIG gemessen, dass (a) der Testalarm
    wieder weg ist und (b) alle übrigen Alarme unverändert sind."""

    async def _snapshot():
        return await alert_state_guard._snapshot_cycle()

    before = asyncio.run(_snapshot())
    assert before is not None, "Alarmliste vor dem Nachweis nicht lesbar"
    assert not any(alert_state_guard._is_test_alert(a) for a in before), (
        "Es steht bereits ein Testalarm im Konto -- Nachweis wäre nicht sauber",
        before,
    )
    before_ids = {a["alert_id"] for a in before}

    pytester.makepyfile(
        f"""
        import asyncio
        from alert_state_guard import protected_test_alerts
        from tools import alert_write

        def test_erzwungener_fehlschlag_nach_alarm_anlegen(protected_test_alerts):
            result = asyncio.run(alert_write.alert_create_price_alert(
                {{"condition": "crossing", "threshold": 1.0, "name": "zz_test_rot_nachweis", "symbol": {SYMBOL!r}}}
            ))
            assert result["ok"] is True, result
            raise RuntimeError("erzwungener Fehlschlag nach dem Anlegen des Testalarms")
        """
    )

    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")
    result.assert_outcomes(failed=1)

    after = asyncio.run(_snapshot())
    assert after is not None, "Alarmliste nach dem Nachweis nicht lesbar"

    # Richtung (a): der selbst angelegte Testalarm ist trotz erzwungenem
    # Fehlschlag wieder weg.
    after_ids = {a["alert_id"] for a in after}
    assert after_ids <= before_ids, (
        "Testalarm nach erzwungenem Fehlschlag NICHT entfernt",
        sorted(after_ids - before_ids),
    )

    # Richtung (b): alle übrigen Alarme sind unverändert geblieben.
    before_by_id = {a["alert_id"]: a for a in before}
    after_by_id = {a["alert_id"]: a for a in after if a["alert_id"] in before_ids}
    assert after_by_id == before_by_id, (
        "Fremde Alarme wurden durch den Rot-Nachweis verändert",
        before_by_id,
        after_by_id,
    )


# -- tv_alert_list_triggered_events: Protokoll-Reiter -----------------------------------------


ACTIVE_TAB_EXPRESSION = """
(() => {
  const container = document.querySelector('[data-qa-id="alerts-widget-header-tabs"]');
  if (!container) return { ok: false, reason: "tabs_not_found" };
  const tabs = [...container.querySelectorAll('button[role="tab"]')];
  const active = tabs.find((t) => t.getAttribute("aria-selected") === "true");
  return { ok: true, active_id: active ? active.id : null, ids: tabs.map((t) => t.id) };
})();
"""


async def _read_active_tab(client) -> dict:
    """Liest den aktiven Reiter unabhaengig vom Produktionsbaustein -- ein
    reiner Lesezugriff auf denselben DOM, kein Nachbau der Klick-Logik."""
    return await client.evaluate(ACTIVE_TAB_EXPRESSION)


def test_live_alert_log_liefert_kontrakt_und_plausible_struktur() -> None:
    """Rein lesend gegen das echte Protokoll des Kontos. Nagelt sich NICHT
    auf konkrete Eintraege fest (die aendern sich), sondern auf die
    Struktur: Kontrakt-Ergebnis, jeder Eintrag traegt eine Kennung, einen
    echten Unix-Zeitstempel (Zahl, kein String) und ein voll qualifiziertes
    Symbol."""

    async def scenario() -> dict:
        client, _config, failure = await resolve_chart_client({})
        if failure is not None:
            pytest.skip(f"Chart-Client nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
        try:
            return await alert_log.alert_list_triggered_events({})
        finally:
            await connection.close_all()

    result = asyncio.run(scenario())

    assert has_contract_fields(result)
    assert result["ok"] is True, result
    events = result["data"]["events"]
    assert result["data"]["count"] == len(events), result
    assert set(result["data"]["filters"]) == {"symbol", "resolution", "types"}, result

    for event in events:
        assert isinstance(event["event_id"], str) and event["event_id"], event
        fired_at = event["fired_at"]
        assert isinstance(fired_at, int) and not isinstance(fired_at, bool), event
        assert fired_at > 1_000_000_000, event  # plausibler Unix-Zeitstempel in Sekunden
        assert isinstance(event["fired_at_iso"], str) and event["fired_at_iso"].endswith("Z"), event
        assert isinstance(event["symbol"], str) and ":" in event["symbol"], event


def test_live_alert_log_stellt_den_ausgangsreiter_in_beide_richtungen_wieder_her() -> None:
    """Aus "Alarme" heraus aufgerufen steht danach "Alarme", aus "Protokoll"
    heraus aufgerufen steht danach "Protokoll" -- beide Richtungen, jeweils
    unabhaengig am DOM nachgelesen statt dem Rueckgabewert zu glauben."""

    async def scenario() -> dict:
        client, _config, failure = await resolve_chart_client({})
        if failure is not None:
            pytest.skip(f"Chart-Client nicht erreichbar -- Live-Voraussetzung fehlt: {failure}")
        gemessen = {}
        try:
            # Richtung 1: Ausgangszustand "Alarme".
            gestellt = await alert_read.switch_alert_tab(client, alert_read.ALERTS_TAB_ID)
            assert gestellt.get("ok") is True, gestellt
            gemessen["vor_1"] = await _read_active_tab(client)
            gemessen["ergebnis_1"] = await alert_log.alert_list_triggered_events({})
            gemessen["nach_1"] = await _read_active_tab(client)

            # Richtung 2: Ausgangszustand "Protokoll".
            gestellt = await alert_read.switch_alert_tab(client, alert_read.LOG_TAB_ID)
            assert gestellt.get("ok") is True, gestellt
            gemessen["vor_2"] = await _read_active_tab(client)
            gemessen["ergebnis_2"] = await alert_log.alert_list_triggered_events({})
            gemessen["nach_2"] = await _read_active_tab(client)
            return gemessen
        finally:
            # Der Arbeitsplatz steht danach auf "Alarme" -- so, wie ihn jeder
            # andere Test dieser Datei erwartet.
            await alert_read.switch_alert_tab(client, alert_read.ALERTS_TAB_ID)
            await connection.close_all()

    gemessen = asyncio.run(scenario())

    assert gemessen["vor_1"]["active_id"] == "list", gemessen["vor_1"]
    assert gemessen["ergebnis_1"]["ok"] is True, gemessen["ergebnis_1"]
    assert gemessen["nach_1"]["active_id"] == "list", gemessen["nach_1"]
    assert gemessen["ergebnis_1"]["side_effects"] == ["reiter_zurueckgestellt_auf_list"]

    assert gemessen["vor_2"]["active_id"] == "log", gemessen["vor_2"]
    assert gemessen["ergebnis_2"]["ok"] is True, gemessen["ergebnis_2"]
    assert gemessen["nach_2"]["active_id"] == "log", gemessen["nach_2"]
    assert gemessen["ergebnis_2"]["side_effects"] == []


def test_live_alert_log_liest_eine_echte_ausloesung(protected_test_alerts, protected_chart_state) -> None:
    """Der eigentliche Beleg: ein selbst angelegter Testalarm, der SOFORT
    ausloest (`less_than` mit einer Schwelle weit UEBER dem Kurs -- die
    Bedingung ist damit im selben Moment erfuellt, gemessen), erscheint als
    Protokoll-Eintrag mit Name, Meldungstext und Zeitpunkt. Mail- und
    App-Push sind von `tv_alert_create_price_alert` immer abgeschaltet, die Wirkung
    bleibt auf einen lokalen Hinweis begrenzt.

    Nach dem Loeschen des Alarms verschwindet auch sein Protokoll-Eintrag
    (TradingViews eigenes Verhalten) -- das wird mitgeprueft, damit der Test
    nichts hinterlaesst, was er nicht selbst wieder abraeumt."""

    name = "zz_test_log_ausloesung"

    async def scenario() -> dict:
        try:
            await _ensure_test_symbol()

            vorher = await alert_log.alert_list_triggered_events({})
            assert vorher["ok"] is True, vorher
            vorher_ids = {e["event_id"] for e in vorher["data"]["events"]}

            created = await alert_write.alert_create_price_alert(
                {
                    "condition": "less_than",
                    "threshold": 999999.0,
                    "name": name,
                    "message": f"{name} Protokollnachweis",
                    "symbol": SYMBOL,
                }
            )
            assert created["ok"] is True, created
            alert_id = created["data"]["alert_id"]

            # Die Ausloesung laeuft ueber TradingViews Server -- auf die
            # Bestaetigung warten, nicht auf eine feste Frist.
            neu = None
            for _ in range(20):
                await asyncio.sleep(1.0)
                zwischen = await alert_log.alert_list_triggered_events({})
                assert zwischen["ok"] is True, zwischen
                kandidaten = [
                    e for e in zwischen["data"]["events"] if e["event_id"] not in vorher_ids
                ]
                if kandidaten:
                    neu = kandidaten[0]
                    break

            geloescht = await alert_delete.alert_delete_one_by_id({"alert_id": alert_id})
            nachher = await alert_log.alert_list_triggered_events({})
            return {"neu": neu, "geloescht": geloescht, "nachher": nachher, "vorher_ids": vorher_ids}
        finally:
            await connection.close_all()

    ergebnis = asyncio.run(scenario())

    neu = ergebnis["neu"]
    assert neu is not None, (
        "Der Testalarm hat innerhalb von 20 s keinen Protokoll-Eintrag erzeugt -- "
        "ohne echten Eintrag ist der Leseweg nicht belegt"
    )
    assert neu["name"] == name, neu
    assert neu["message"] == f"{name} Protokollnachweis", neu
    assert neu["symbol"] == SYMBOL, neu
    assert isinstance(neu["fired_at"], int) and neu["fired_at"] > 1_000_000_000, neu
    assert isinstance(neu["fire_time_display"], str) and neu["fire_time_display"], neu

    assert ergebnis["geloescht"]["ok"] is True, ergebnis["geloescht"]
    nachher_ids = {e["event_id"] for e in ergebnis["nachher"]["data"]["events"]}
    assert neu["event_id"] not in nachher_ids, (
        "Der Protokoll-Eintrag des geloeschten Testalarms steht noch im Protokoll",
        neu,
        nachher_ids,
    )
