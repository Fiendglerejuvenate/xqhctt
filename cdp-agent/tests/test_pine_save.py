# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""`pine_save` -- Kernmine "kein Tool darf versehentlich speichern"
(Ueberschreibpfad inzwischen geschlossen).

**Kernmine:** vor jedem `Ctrl+S` muss feststehen, ob die Editor-
Session an ein Cloud-Skript gebunden ist -- ein Nachher-Check kommt zu spaet,
weil TradingView bei einer gebundenen Session sofort speichert. Ist die
Session gebunden UND das Ziel (`name`) entspricht NICHT dem gebundenen
Skript, bricht `pine_save` ab, OHNE jemals `Ctrl+S` zu druecken (nachgewiesen
ueber `client.calls == []` -- kein Mausklick, kein Tastendruck). Entspricht
das Ziel dem gebundenen Skript, speichert `Ctrl+S` direkt (kein
Namensdialog) -- Ergebnis `status: saved_updated`. Ist die Session
ungebunden, oeffnet `Ctrl+S` den Namensdialog -- Ergebnis `status:
saved_new`.

Der aeltere Pfad ("kein Dialog nach Ctrl+S -> ok:false") bleibt als
Sicherheitsnetz fuer den Fall, dass die Bindungspruefung selbst falsch liegt
-- nicht mehr als Hauptpfad.

Zusaetzliche Kernmine (23.07.2026 nachgetragen, per Screenshot des
Nutzers entdeckt): steht TradingViews "Ungespeicherte Aenderungen"-
Dialog (`confirm-dialog`, Vorgabe-Knopf "Speichern") bereits offen, wenn
`pine_save` aufgerufen wird, wuerde der reale Fokus-Mausklick ihn treffen
statt des Editors -- `pine_save` prueft das VOR dem Klick und bricht ab.
"""

from __future__ import annotations

import asyncio

from conftest import ScriptedClient

from tools import pine_common, pine_save

# Kontrollrunde 1: `get_binding_state_stable()` ist ASYMMETRISCH --
# `bound:true` liefert nach EINER Lesung, `bound:false` erst nach dem VOLLEN
# Poll-Fenster (`pine_common.BINDING_STATE_STABLE_POLL_ATTEMPTS`). Mock-
# Antwortlisten unten spiegeln das: ein einzelner `bound:true`-Eintrag, aber
# `1 + BINDING_STATE_STABLE_POLL_ATTEMPTS` identische `bound:false`-Eintraege,
# wenn die Session im Test tatsaechlich ungebunden bleiben soll.
_BINDING_FALSE_READ = {"ok": True, "bound": False, "script_name": None, "script_title": None}
_BINDING_FALSE_FULL_WINDOW = [dict(_BINDING_FALSE_READ) for _ in range(1 + pine_common.BINDING_STATE_STABLE_POLL_ATTEMPTS)]

# Jeder ERFOLGSPFAD liest zum Schluss beide Namen frisch nach
# (`pine_save.read_names()`) und braucht dafuer zwei weitere Antworten --
# erst den Bindungszustand (Editor-Name), dann den Editor-Text (Code-Name).
# Fehlerpfade tun das nicht; dort bleibt es beim blossen
# `title_button_text` aus dem Save-State.
#
# `read_names()` schluckt Lesefehler bewusst (Beiwerk darf ein Speicher-
# Ergebnis nicht kippen) -- und damit auch den AssertionError, mit dem der
# ScriptedClient ein leergelaufenes Antwort-Skript meldet. Fehlen diese zwei
# Eintraege, laeuft der Test deshalb GRUEN, aber mit editor_name/code_name
# auf None. Genau dagegen pruefen die Erfolgsfaelle unten beide Felder
# ausdruecklich ab.
def _read_names_responses(editor_name: str, code_name: str = "zz_test_code") -> list[dict]:
    return [
        {"ok": True, "bound": True, "script_id": "USER;x", "script_name": editor_name, "script_title": code_name},
        {"ok": True, "source": f'//@version=6\nindicator("{code_name}")\nplot(close)\n'},
    ]


# Befund vom 20.08.2026: Der DIREKTE Speicherpfad belegt seinen
# Erfolg an der Cloud-Bibliothek statt am DOM-Merker. Jeder Durchlauf durch
# diesen Zweig liest die Skriptliste deshalb mindestens zweimal -- einmal VOR
# dem Ctrl+S (Vorher-Stand) und einmal je Poll-Runde danach. Fehlt der
# Vorher-Stand, wird gar nicht erst gedrueckt; die Mocks unten tragen ihn
# entsprechend mit, und die gebundene Session braucht jetzt eine `script_id`.
_BOUND_SCRIPT_ID = "USER;zz_bound"


def _listing(
    version: str,
    *,
    script_id: str = _BOUND_SCRIPT_ID,
    editor_name: str = "zz_test_bound_script",
    code_name: str = "zz_test_code",
) -> dict:
    """Eine Antwort der pine-facade-Liste, die genau dieses eine Skript fuehrt.
    `version` ist der Wert, an dem `_read_revision()` die Aenderung erkennt."""
    return {
        "ok": True,
        "scripts": [
            {
                "id": script_id,
                "editor_name": editor_name,
                "code_name": code_name,
                "version": version,
                "modified": f"2026-08-20T10:00:0{version[0]}",
            }
        ],
    }


def _bound(script_name: str = "zz_test_bound_script", *, script_id: str = _BOUND_SCRIPT_ID) -> dict:
    return {
        "ok": True,
        "bound": True,
        "script_id": script_id,
        "script_name": script_name,
        "script_title": script_name,
    }


# Der Speicher-Merker, wie ihn `pine_save` seit dem 21.08.2026 VOR dem
# Ctrl+S liest: "unsaved" heisst, es gibt etwas zu speichern -- der Ablauf
# geht dann regulaer weiter. Steht dort False, ist der Stand bereits in der
# Cloud und das Tool meldet already_saved, ohne zu druecken (eigener Test).
_DIRTY_SAVE_STATE = {"ok": True, "unsaved": True, "dialog_open": False, "title": None}


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(pine_save, "resolve_chart_client", fake_resolver)


async def _no_sleep(_seconds: float) -> None:
    return None


# -- Grundvalidierung ---------------------------------------------------------


def test_save_lehnt_fehlenden_namen_ab() -> None:
    result = asyncio.run(pine_save.pine_save({}))
    assert result["ok"] is False
    assert result["status"] == "invalid_parameter"


# -- Der Editor bleibt nach dem Aufruf OFFEN, Erfolg oder Fehlschlag --
# Seit 02.08.2026: frueher schloss pine_save den Editor auf jedem Pfad.
# Speichern und Schliessen sind getrennt -- geschlossen wird ueber
# tv_ui_close_panel. Beide Tests wachen jetzt in die andere Richtung.


def test_save_laesst_editor_offen_bei_erfolg(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _bound(),
            _listing("3.0"),  # Vorher-Stand aus der Bibliothek, VOR dem Ctrl+S gelesen
            _DIRTY_SAVE_STATE,  # save_state VOR dem Ctrl+S -- es gibt etwas zu speichern
            {"ok": True, "x": 500.0, "y": 400.0},
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "zz_test_bound_script"},
            _listing("4.0"),  # Nachher: Version gestiegen -> wirklich gespeichert
            *_read_names_responses("zz_test_bound_script"),
        ]
    )
    _patch_resolver(monkeypatch, client)
    close_calls: list[str] = []

    async def tracking_close_editor(_client):
        close_calls.append("closed")
        return {"ok": True}

    monkeypatch.setattr(pine_save.pine_common, "close_editor", tracking_close_editor)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_bound_script"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert close_calls == []


def test_save_laesst_editor_offen_bei_fehlschlag(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": True},  # Dialog schon offen -- frueher Abbruch
        ]
    )
    _patch_resolver(monkeypatch, client)
    close_calls: list[str] = []

    async def tracking_close_editor(_client):
        close_calls.append("closed")
        return {"ok": True}

    monkeypatch.setattr(pine_save.pine_common, "close_editor", tracking_close_editor)

    result = asyncio.run(pine_save.pine_save({"name": "Test"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert close_calls == []  # auch beim Fehlschlag bleibt der Editor stehen


# -- Kernmine: ein bereits offener "Ungespeicherte Aenderungen"-Dialog wird NICHT angeklickt --


def test_save_bricht_ab_wenn_ungespeicherte_aenderungen_dialog_bereits_offen(monkeypatch) -> None:
    """Kernmine: steht der Dialog schon offen, klickt pine_save NICHTS (kein
    Fokus-Klick, kein Ctrl+S) -- der Vorgabe-Knopf des Dialogs ('Speichern')
    koennte sonst getroffen werden. Nachgewiesen ueber `client.calls == []`."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": True},  # is_unsaved_changes_dialog_open -- Dialog schon da
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Test"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_dialog_already_open"
    assert result["warnings"], result
    assert client.calls == []  # kein Klick, keine Taste -- nichts angefasst


def test_save_bricht_auch_beim_zweiten_dialogtyp_ab(monkeypatch) -> None:
    """Derselbe Schutz gilt fuer den zweiten, spaeter gefundenen
    Dialogtyp (`warning-dialog`, erscheint beim Auswaehlen eines Skripts im
    Oeffnen-Dialog). Sein Speichern-Knopf heisst `ok-btn` statt `yes-btn` --
    fuer pine_save aendert das nichts: nichts anfassen, Typ melden."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": True, "dialog_type": "warning-dialog"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Test"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_changes_dialog_already_open"
    assert result["data"]["dialog_type"] == "warning-dialog"
    assert client.calls == []  # kein Klick, keine Taste -- nichts angefasst


def test_save_bricht_ab_wenn_dialog_pruefung_scheitert(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": False, "reason": "exception", "error": "boom"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Test"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "unsaved_dialog_check_failed"
    assert client.calls == []


# -- Kernmine: Bindungspruefung VOR jedem Tastendruck ------------------------


def test_save_bricht_ab_wenn_bindungszustand_nicht_lesbar(monkeypatch) -> None:
    """Kann der Bindungszustand nicht gelesen werden, wird NICHTS geklickt --
    im Zweifel scheitern statt raten."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # pre_existing_dialog
            {"ok": False, "reason": "facade_not_found"},  # get_binding_state
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Test"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "binding_state_check_failed"
    assert client.calls == []  # kein Klick, keine Taste


def test_save_bricht_ab_wenn_gebunden_an_anderes_skript(monkeypatch) -> None:
    """DIE Kernmine hier: die Session ist an ein ANDERES Cloud-
    Skript gebunden als 'name' -- pine_save bricht ab, OHNE jemals Ctrl+S zu
    druecken (kein Fokus-Klick, kein Tastendruck ueberhaupt). Das ist der
    Ueberschreibpfad, den der alte Entwurf erst NACH dem Tastendruck erkannt
    haette -- zu spaet."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # pre_existing_dialog
            {  # get_binding_state -- gebunden an ein ANDERES Skript
                "ok": True,
                "bound": True,
                "script_name": "zz_test_pine_smoke_fc1d9028",
                "script_title": "zz_test_pine_smoke_fc1d9028",
            },
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Mein Neues Ziel"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "bound_to_different_script"
    assert result["data"]["requested_name"] == "Mein Neues Ziel"
    assert result["data"]["bound_script_name"] == "zz_test_pine_smoke_fc1d9028"
    assert result["warnings"], result
    # Nachweis: NICHT EIN EINZIGER Klick oder Tastendruck -- weder Fokus-Klick
    # noch Ctrl+S. Genau DREI evaluate()-Aufrufe (open, pre_existing, binding)
    # -- `bound:true` ist selbstbelegend und braucht KEINE Stabilisierungs-
    # Lesung (Kontrollrunde 1: asymmetrische Pruefung), kein
    # weiterer Aufruf (kein container_rect, kein Dialog-Poll).
    assert client.calls == []
    assert len(client.expressions) == 3, client.expressions


def test_save_bricht_ab_wenn_gebunden_ohne_lesbaren_namen(monkeypatch) -> None:
    """Ist 'bound' True, aber weder Name noch Titel lesbar (leer/None),
    gilt das defensiv als Mismatch -- kein automatischer Freifahrtschein."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            {"ok": True, "bound": True, "script_name": None, "script_title": None},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Test"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "bound_to_different_script"
    assert client.calls == []


# -- Gebunden UND Ziel passt -> Direkt-Speichern (saved_updated) --------------


def test_save_direkt_wenn_gebunden_und_name_passt(monkeypatch) -> None:
    """Die Session ist an GENAU das angeforderte Ziel gebunden -- Ctrl+S
    speichert direkt (kein Namensdialog erwartet), das Ergebnis meldet
    saved_updated statt des generischen saved_new."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # pre_existing_dialog
            _bound(),
            _listing("3.0"),  # Vorher-Stand aus der Bibliothek, VOR dem Ctrl+S gelesen
            _DIRTY_SAVE_STATE,  # save_state VOR dem Ctrl+S -- es gibt etwas zu speichern
            {"ok": True, "x": 500.0, "y": 400.0},  # container_rect
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "zz_test_bound_script"},  # save_state (poll)
            _listing("4.0"),  # Nachher: Version gestiegen -> wirklich gespeichert
            *_read_names_responses("zz_test_bound_script"),  # read_names: Bindung, dann Quelltext
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_bound_script"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_updated"
    assert result["data"]["saved"] is True
    # Statt des Titel-Knopf-Texts stehen jetzt beide Namen da,
    # frisch nachgelesen. Nicht-None beweist zugleich, dass read_names()
    # wirklich gelaufen ist und nicht still in seinen except-Zweig fiel.
    assert result["data"]["editor_name"] == "zz_test_bound_script"
    assert result["data"]["code_name"] == "zz_test_code"
    assert "title" not in result["data"]
    assert result["side_effects"] == ["pine_skript_in_cloud_gespeichert"]
    # Ein Fokus-Klick + Ctrl+S sind dabei passiert (Input-Domain).
    # GEÄNDERT: Plattform-Abfrage (Cmd/Ctrl) kommt als sechster Aufruf dazu
    assert len(client.calls) == 6, client.calls


def test_save_direkt_case_insensitive_gegen_den_code_namen(monkeypatch) -> None:
    """Der Zielname darf den CODE-Namen des gebundenen Skripts
    treffen -- nachgeschlagen in der pine-facade-Liste ueber die gebundene
    script_id, NICHT aus dem Redux-Feld `script_title`.

    Frueher stand hier `script_title` als zweiter Vergleichswert. Live traegt
    das Feld aber den Editor-Namen (gemessen 02.08.2026), sodass dieser
    Mock eine Konstellation beschrieb, die es so nicht gab: der Test war
    gruen, das Verhalten trat nie ein. Jetzt liefert die Liste den
    Code-Namen und der Treffer ist echt."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            # Redux meldet den Editor-Namen -- auch als `script_title`, genau
            # wie live gemessen. Ueber dieses Feld ist "mein titel" nicht zu
            # finden; der Treffer MUSS aus der Liste kommen.
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;abc",
                "script_name": "internal_name",
                "script_title": "internal_name",
            },
            # bound_code_name(): Liste ueber die gebundene script_id
            {
                "ok": True,
                "scripts": [
                    {"id": "USER;fremd", "editor_name": "was_anderes", "code_name": "Mein Titel"},
                    {"id": "USER;abc", "editor_name": "internal_name", "code_name": "Mein Titel"},
                ],
            },
            # Vorher-Stand aus der Bibliothek, VOR dem Ctrl+S gelesen
            _listing("7.0", script_id="USER;abc", editor_name="internal_name", code_name="Mein Titel"),
            _DIRTY_SAVE_STATE,  # save_state VOR dem Ctrl+S -- es gibt etwas zu speichern
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "Mein Titel"},
            # Nachher: Version gestiegen -> wirklich gespeichert
            _listing("8.0", script_id="USER;abc", editor_name="internal_name", code_name="Mein Titel"),
            *_read_names_responses("internal_name", code_name="Mein Titel"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "mein titel"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_updated"


def test_save_bricht_ab_wenn_der_code_name_zu_einem_FREMDEN_skript_gehoert(monkeypatch) -> None:
    """Der Code-Name wird ueber die GEBUNDENE script_id nachgeschlagen, nicht
    ueber den ersten Namenstreffer in der Liste. Traegt ein anderes Skript
    denselben Code-Namen, ist das nicht das gebundene -- Ctrl+S wuerde sonst
    das gebundene Skript ueberschreiben, obwohl ein fremdes gemeint war."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;abc",
                "script_name": "internal_name",
                "script_title": "internal_name",
            },
            {
                "ok": True,
                "scripts": [
                    {"id": "USER;fremd", "editor_name": "was_anderes", "code_name": "Fremder Titel"},
                    {"id": "USER;abc", "editor_name": "internal_name", "code_name": "Mein Titel"},
                ],
            },
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Fremder Titel"}, sleep=_no_sleep))

    assert result["ok"] is False, result
    assert result["status"] == "bound_to_different_script"
    assert result["data"]["bound_script_code_name"] == "Mein Titel"
    assert client.calls == []  # kein Fokus-Klick, kein Ctrl+S


def test_save_direkt_nicht_bestaetigt_meldet_ok_false(monkeypatch) -> None:
    """Bleibt 'unsaved' nach dem Poll-Fenster True (und erscheint kein
    Dialog), wird das NICHT als Erfolg gemeldet."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _bound("zz_test_x", script_id="USER;zz_x"),
            _listing("2.0", script_id="USER;zz_x", editor_name="zz_test_x"),  # Vorher-Stand
            _DIRTY_SAVE_STATE,  # save_state VOR dem Ctrl+S -- es gibt etwas zu speichern
            {"ok": True, "x": 1.0, "y": 1.0},
        ]
        # Je Poll-Runde erst der Save-State (nur noch Dialog-Wache und
        # Diagnose), dann die Bibliothek -- die Version bleibt stehen.
        + [
            {"ok": True, "unsaved": True, "dialog_open": False, "title": "zz_test_x"},
            _listing("2.0", script_id="USER;zz_x", editor_name="zz_test_x"),
        ]
        * pine_save.REVISION_POLL_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_x"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "not_confirmed_saved_direct"


def test_save_direkt_meldet_keinen_erfolg_wenn_die_cloud_version_stehen_bleibt(monkeypatch) -> None:
    """Regressionswaechter zum Befund vom 20.08.2026.

    Die Lage: der DOM-Merker steht schon VOR dem Ctrl+S auf "gespeichert"
    (`unsaved: False`) -- nach einem Seiten-Neuladen reproduzierbar, obwohl
    neuer Text im Editor liegt. Der Tastendruck bewirkt nichts, die
    Cloud-Version bleibt stehen.

    Der fruehere Pfad las nur den Merker NACH dem Ctrl+S, fand dort dasselbe
    `false` vor und brach in der ERSTEN Poll-Runde mit `saved_updated`/`ok:true`
    ab -- zweimal hintereinander live gemessen, waehrend die Cloud-Version
    unveraendert auf 4.0 stand. Genau diese Antwortfolge liegt hier im Mock:
    unveraendert `unsaved: False`, unveraenderte Version. Der Test ist gruen,
    wenn das Tool den Vorgang NICHT als Erfolg meldet."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _bound("zz_test_stale", script_id="USER;zz_stale"),
            _listing("4.0", script_id="USER;zz_stale", editor_name="zz_test_stale"),  # Vorher-Stand
            _DIRTY_SAVE_STATE,  # save_state VOR dem Ctrl+S -- es gibt etwas zu speichern
            {"ok": True, "x": 1.0, "y": 1.0},
        ]
        # Der Merker sagt durchgehend "gespeichert" -- und beweist damit
        # nichts, weil er das schon vor dem Tastendruck tat.
        + [
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "zz_test_stale"},
            _listing("4.0", script_id="USER;zz_stale", editor_name="zz_test_stale"),
        ]
        * pine_save.REVISION_POLL_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_stale"}, sleep=_no_sleep))

    assert result["ok"] is False, result
    assert result["status"] == "not_confirmed_saved_direct"
    # Der Merker steht in der Zeitreihe -- als Diagnose, nicht als Massstab.
    # Genau sein `False` hat frueher den falschen Erfolg ausgeloest.
    assert result["data"]["observe_timeline"][0]["unsaved"] is False
    assert result["data"]["version"] == "4.0"


def test_save_drueckt_nichts_wenn_der_vorher_stand_nicht_lesbar_ist(monkeypatch) -> None:
    """Ohne Vorher-Stand gibt es hinterher nichts zu vergleichen -- dann waere
    ein Speichererfolg wieder nur behauptet. Also gar nicht erst druecken
    (im Zweifel scheitern statt raten, dieselbe Linie wie
    binding_state_check_failed)."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _bound("zz_test_z", script_id="USER;zz_z"),
            {"ok": False, "reason": "fetch_failed", "error": "network"},  # Liste nicht lesbar
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_z"}, sleep=_no_sleep))

    assert result["ok"] is False, result
    assert result["status"] == "revision_check_failed"
    assert client.calls == []  # kein Fokus-Klick, kein Ctrl+S


def test_save_direkt_aber_unerwarteter_dialog_wird_sicher_abgeschlossen(monkeypatch) -> None:
    """Erscheint entgegen der Erwartung im gebundenen+passenden Zweig doch
    ein Namensdialog, wird er sicher abgeschlossen (Name ist bereits als Ziel
    bestaetigt) statt ignoriert -- Status bleibt saved_updated."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _bound("zz_test_y", script_id="USER;zz_y"),
            _listing("1.0", script_id="USER;zz_y", editor_name="zz_test_y"),  # Vorher-Stand
            _DIRTY_SAVE_STATE,  # save_state VOR dem Ctrl+S -- es gibt etwas zu speichern
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "unsaved": True, "dialog_open": True, "title": None},  # save_state -- Dialog doch da
            {"ok": True},  # type_name
            {"ok": True, "clicked": True},  # confirm
            {"ok": True, "title": "zz_test_y", "unsaved": False, "dialog_open": False},  # save_state nach Bestaetigen
            *_read_names_responses("zz_test_y"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_y"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_updated"


# -- Ungebundener Zweig (Neuanlage) -- bestehendes Verhalten, jetzt mit Poll --


def test_save_kein_dialog_nach_ctrl_s_meldet_ok_false_und_bestaetigt_nichts(monkeypatch) -> None:
    """Sicherheitsnetz: die Bindungspruefung meldete 'ungebunden', aber nach
    dem vollen Poll-Fenster erscheint dennoch kein Namensdialog -- das Tool
    tippt/bestaetigt NICHTS."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # pre_existing_dialog check -- kein Dialog
            *_BINDING_FALSE_FULL_WINDOW,  # get_binding_state, volles asymmetrisches Fenster
            {"ok": True, "x": 500.0, "y": 400.0},  # container_rect
        ]
        + [{"ok": True, "present": False}] * pine_save.POST_CTRL_S_POLL_ATTEMPTS  # dialog_state -- KEIN Dialog, volles Poll-Fenster
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Mein Testskript"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "saved_without_naming_dialog"
    # open, pre_existing, binding UEBER DAS VOLLE asymmetrische Fenster
    # (1 + BINDING_STATE_STABLE_POLL_ATTEMPTS -- Kontrollrunde 1),
    # container_rect, + volles Dialog-Poll-Fenster -- kein weiterer Aufruf
    # fuer Tippen oder Bestaetigen.
    assert (
        len(client.expressions)
        == 2 + (1 + pine_common.BINDING_STATE_STABLE_POLL_ATTEMPTS) + 1 + pine_save.POST_CTRL_S_POLL_ATTEMPTS
    ), client.expressions
    # Fokus-Klick + Ctrl+S sind bereits passiert (Input-Domain, kein evaluate) --
    # aber kein WEITERER Tastendruck (z. B. Enter zum Bestaetigen) danach.
    assert len(client.calls) == 6, client.calls  # 3 Maus-Events + Plattform-Abfrage + 2 Key-Events (Ctrl+S)


def test_save_dialog_erscheint_erst_spaet_im_poll_fenster(monkeypatch) -> None:
    """Gemessener Befund (24.07.2026): eine feste Wartezeit reichte live
    einmal nicht -- der Dialog kann spaeter als beim ersten Poll-Versuch
    erscheinen. Das Tool darf das nicht als 'kein Dialog' fehldeuten."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            *_BINDING_FALSE_FULL_WINDOW,  # volles asymmetrisches Fenster
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "present": False},  # 1. Poll-Versuch -- noch nicht da
            {"ok": True, "present": False},  # 2. Poll-Versuch -- noch nicht da
            {"ok": True, "present": True},  # 3. Poll-Versuch -- da
            {"ok": True},  # type_name
            {"ok": True, "clicked": True},  # confirm
            {"ok": True, "title": "TV_MCP_TESTSCRIPT", "unsaved": False, "dialog_open": False},  # save_state
            *_read_names_responses("TV_MCP_TESTSCRIPT"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "TV_MCP_TESTSCRIPT"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_new"


def test_save_editor_nicht_fokussierbar_meldet_ok_false(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # is_unsaved_changes_dialog_open -- kein Dialog
            *_BINDING_FALSE_FULL_WINDOW,  # get_binding_state, volles asymmetrisches Fenster
            {"ok": False, "reason": "editor_not_found"},  # container_rect
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Test"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "editor_not_focusable"
    assert client.calls == []  # kein Klick, keine Taste -- nichts angefasst


def test_save_voller_erfolgspfad_mit_namensdialog(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # pre_existing_dialog check
            *_BINDING_FALSE_FULL_WINDOW,  # get_binding_state, volles asymmetrisches Fenster
            {"ok": True, "x": 500.0, "y": 400.0},  # container_rect
            {"ok": True, "present": True},  # dialog_state (1. Poll-Versuch)
            {"ok": True},  # type_name
            {"ok": True, "clicked": True},  # confirm
            {"ok": True, "title": "TV_MCP_TESTSCRIPT", "unsaved": False, "dialog_open": False},  # save_state
            *_read_names_responses("TV_MCP_TESTSCRIPT"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "TV_MCP_TESTSCRIPT"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_new"
    assert result["data"]["saved"] is True
    assert result["data"]["editor_name"] == "TV_MCP_TESTSCRIPT"
    assert result["data"]["code_name"] == "zz_test_code"
    assert "title" not in result["data"]
    assert result["side_effects"] == ["pine_skript_in_cloud_gespeichert"]


def test_save_tippen_fehlgeschlagen_bricht_ab_und_bricht_dialog_ab(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},  # pre_existing_dialog check
            *_BINDING_FALSE_FULL_WINDOW,  # get_binding_state, volles asymmetrisches Fenster
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "present": True},  # dialog_state
            {"ok": False, "reason": "input_not_found"},  # type_name
            {"ok": True, "closed": "clicked"},  # cancel (best-effort Aufraeumen)
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "X"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "dialog_type_failed"


def test_save_bestaetigen_fehlgeschlagen_bricht_dialog_ab(monkeypatch) -> None:
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},  # pre_existing_dialog check
            *_BINDING_FALSE_FULL_WINDOW,  # get_binding_state, volles asymmetrisches Fenster
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "present": True},  # dialog_state
            {"ok": True},  # type_name
            {"ok": False, "reason": "save_button_disabled"},  # confirm
            {"ok": True, "closed": "clicked"},  # cancel
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "X"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "dialog_confirm_failed"


def test_save_dialog_bleibt_nach_bestaetigen_offen_ist_kein_erfolg(monkeypatch) -> None:
    """Ein Dialog, der ueber das GANZE Poll-Fenster offen bleibt, ist kein
    Erfolg. Entscheidend ist das ganze Fenster, nicht der erste Blick --
    deshalb liefert der Mock hier durchgaengig `dialog_open: True`."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},  # pre_existing_dialog check
            *_BINDING_FALSE_FULL_WINDOW,  # get_binding_state, volles asymmetrisches Fenster
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "present": True},  # dialog_state
            {"ok": True},
            {"ok": True, "clicked": True},
        ]
        + [{"ok": True, "title": None, "unsaved": None, "dialog_open": True}] * pine_save.POST_CONFIRM_POLL_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "X"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "dialog_still_open"
    # Auch dieser Fehlerfall traegt die Zeitreihe -- sie unterscheidet einen
    # Dialog, der nie zuging, von einem, der zu spaet zuging.
    assert len(result["data"]["observe_timeline"]) == pine_save.POST_CONFIRM_POLL_ATTEMPTS


def test_save_dialog_geht_erst_spaeter_zu_und_ist_dann_ein_erfolg(monkeypatch) -> None:
    """Gegenprobe zum Test darueber: derselbe Ausgangszustand, aber der
    Dialog geht innerhalb des Fensters doch noch zu und `unsaved` faellt.
    Dann ist es ein Erfolg -- der erste Blick allein haette `dialog_still_open`
    gemeldet."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            *_BINDING_FALSE_FULL_WINDOW,
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "present": True},
            {"ok": True},
            {"ok": True, "clicked": True},
        ]
        + [{"ok": True, "title": None, "unsaved": None, "dialog_open": True}] * 3
        + [{"ok": True, "title": "X", "unsaved": False, "dialog_open": False}]
        + _read_names_responses("X")
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "X"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_new"


def test_save_nicht_als_gespeichert_bestaetigt(monkeypatch) -> None:
    """`not_confirmed_saved` erst, wenn `unsaved` ueber das GANZE Poll-Fenster
    True bleibt -- also ein Bruch, kein zu frueher Blick."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},  # pre_existing_dialog check
            *_BINDING_FALSE_FULL_WINDOW,  # get_binding_state, volles asymmetrisches Fenster
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "present": True},  # dialog_state
            {"ok": True},
            {"ok": True, "clicked": True},
        ]
        + [{"ok": True, "title": "X", "unsaved": True, "dialog_open": False}] * pine_save.POST_CONFIRM_POLL_ATTEMPTS
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "X"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "not_confirmed_saved"
    timeline = result["data"]["observe_timeline"]
    assert len(timeline) == pine_save.POST_CONFIRM_POLL_ATTEMPTS
    assert all(entry["read_ok"] is True and entry["unsaved"] is True for entry in timeline), timeline
    # Poll-Fenster voll ausgeschoepft -- keine weiteren Aufrufe, insbesondere
    # kein read_names() (es wurde ja nichts gespeichert).
    assert len(client.expressions) == 2 + (1 + pine_common.BINDING_STATE_STABLE_POLL_ATTEMPTS) + 1 + 1 + 2 + pine_save.POST_CONFIRM_POLL_ATTEMPTS, (
        client.expressions
    )


def test_save_spaet_bestaetigt_ist_ein_erfolg_nicht_not_confirmed_saved(monkeypatch) -> None:
    """DER Fix: springt `unsaved` innerhalb des Fensters auf `False`, ist
    gespeichert worden -- `ok:true`, nicht `not_confirmed_saved`.

    Vorher entschied hier der erste Blick nach fester Frist, und ein zu
    frueher Blick lieferte `ok:false` fuer einen Vorgang, der stattgefunden
    hatte. Live gemessen: der Aufruf meldete `not_confirmed_saved`, waehrend
    das Skript nachweislich in der Bibliothek lag und die eigene Zeitreihe
    ueber alle Messpunkte `unsaved: False` zeigte.
    """
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            *_BINDING_FALSE_FULL_WINDOW,
            {"ok": True, "x": 1.0, "y": 1.0},
            {"ok": True, "present": True},
            {"ok": True},
            {"ok": True, "clicked": True},
        ]
        + [{"ok": True, "title": "X", "unsaved": True, "dialog_open": False}] * 4
        + [{"ok": True, "title": "TV_MCP_TESTSCRIPT", "unsaved": False, "dialog_open": False}]
        + _read_names_responses("TV_MCP_TESTSCRIPT")
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "TV_MCP_TESTSCRIPT"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_new"
    assert result["data"]["saved"] is True
    assert result["data"]["editor_name"] == "TV_MCP_TESTSCRIPT"
    # Der Poll bricht bei der ERSTEN Bestaetigung ab, laeuft das Fenster also
    # nicht leer -- fuenf Runden, nicht POST_CONFIRM_POLL_ATTEMPTS.
    timeline = result["data"]["observe_timeline"]
    assert len(timeline) == 5, timeline
    assert [entry["unsaved"] for entry in timeline] == [True] * 4 + [False]
    # Die verzoegerte Bestaetigung wird ehrlich gemeldet, nicht verschwiegen.
    assert result["data"]["confirmed_after_seconds"] == timeline[-1]["elapsed_seconds"]
    assert result["warnings"], result


def test_save_erfolgsfall_traegt_keine_beobachtungsschleife_und_keine_zusaetzlichen_lesezugriffe(monkeypatch) -> None:
    """Erfolgsfall bleibt unveraendert: kein `observe_timeline` in `data`,
    keine zusaetzlichen Lesezugriffe gegenueber dem Stand vor der
    Anreicherung (Nachweis ueber die Anzahl der `evaluate()`-Aufrufe)."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            *_BINDING_FALSE_FULL_WINDOW,
            {"ok": True, "x": 500.0, "y": 400.0},
            {"ok": True, "present": True},
            {"ok": True},
            {"ok": True, "clicked": True},
            {"ok": True, "title": "TV_MCP_TESTSCRIPT", "unsaved": False, "dialog_open": False},
            *_read_names_responses("TV_MCP_TESTSCRIPT"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "TV_MCP_TESTSCRIPT"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert "observe_timeline" not in result["data"]
    # open, pre_existing, binding (volles asymmetrisches Fenster),
    # container_rect, dialog_state, type_name, confirm, EIN save_state --
    # plus GENAU ZWEI Lesezugriffe fuer read_names (Bindung, Quelltext).
    # Der Waechter haelt die Zahl fest: die beiden sind der bewusst
    # akzeptierte Preis fuer editor_name/code_name im Erfolgsfall, ein
    # dritter waere ein unbemerkt eingeschlichener.
    erwartet = 2 + (1 + pine_common.BINDING_STATE_STABLE_POLL_ATTEMPTS) + 1 + 1 + 3 + 2
    assert len(client.expressions) == erwartet, client.expressions


# -- Fehlerzweige der beiden Namens-Helfer ------------------------------------


def test_read_names_kippt_das_speicher_ergebnis_nicht_wenn_nichts_lesbar_ist(monkeypatch) -> None:
    """`read_names()` ist Beiwerk: laesst sich weder Bindung noch Quelltext
    lesen, stehen beide Namen auf None -- gespeichert ist trotzdem
    gespeichert. Das Antwort-Skript endet bewusst NACH dem save_state, sodass
    der ScriptedClient die beiden read_names-Lesungen mit einem AssertionError
    quittiert; genau den faengt read_names ab."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _bound(),
            _listing("3.0"),  # Vorher-Stand aus der Bibliothek, VOR dem Ctrl+S gelesen
            _DIRTY_SAVE_STATE,  # save_state VOR dem Ctrl+S -- es gibt etwas zu speichern
            {"ok": True, "x": 500.0, "y": 400.0},
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "zz_test_bound_script"},
            _listing("4.0"),  # Nachher: Version gestiegen -> wirklich gespeichert
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_bound_script"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_updated"
    assert result["data"]["saved"] is True
    assert result["data"]["editor_name"] is None
    assert result["data"]["code_name"] is None


def test_save_bricht_ab_wenn_der_code_name_nicht_nachschlagbar_ist(monkeypatch) -> None:
    """Sicherheitsrelevanter Zweig: passt der Zielname nicht auf den
    Editor-Namen und laesst sich die Cloud-Liste NICHT lesen, wird kein
    Ctrl+S gedrueckt. Im Zweifel scheitern statt ein Schreibziel zu
    behaupten -- ein falsches target_matches_binding fuehrt den Tastendruck
    aus, die unsichere Richtung ist immer die teurere."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            {
                "ok": True,
                "bound": True,
                "script_id": "USER;abc",
                "script_name": "internal_name",
                "script_title": "internal_name",
            },
            # bound_code_name(): Liste nicht lesbar
            {"ok": False, "reason": "fetch_failed", "error": "network"},
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "irgendein anderer Name"}, sleep=_no_sleep))

    assert result["ok"] is False, result
    assert result["status"] == "bound_to_different_script"
    assert result["data"]["bound_script_code_name"] is None
    assert client.calls == []  # kein Fokus-Klick, kein Ctrl+S


# --- Bindung an einen ENTWURF statt an ein gespeichertes Skript -------------
#
# TradingView vergibt die `script_id` bereits fuer einen nie gespeicherten
# Entwurf. Der meldet `bound: true` wie ein echtes Cloud-Skript, obwohl es
# nichts gibt, das ueberschrieben werden koennte. Die drei Tests unten
# trennen die Lagen: nur der belegte Entwurf laeuft durch.


def _binding_bound(script_id: str = "USER;entwurf", name: str = "Alter Kopfname") -> dict:
    return {"ok": True, "bound": True, "script_id": script_id, "script_name": name, "script_title": name}


def _scripts_listing(*ids: str) -> dict:
    return {"ok": True, "scripts": [{"id": i, "code_name": f"code_{i}"} for i in ids]}


def test_save_legt_neu_an_wenn_die_bindung_auf_einen_entwurf_zeigt(monkeypatch) -> None:
    """DER Sackgassen-Fix: die Session haengt an einem nie gespeicherten
    Entwurf, der Zielname passt nicht zum Kopfnamen. Frueher brach das mit
    `bound_to_different_script` ab -- zusammen mit den Sperren von
    `pine_create_editor_template`/`pine_open_script_in_editor` gab es aus
    diesem Zustand keinen Werkzeugweg heraus, nur einen Klick von Hand.

    Jetzt: die gebundene ID steht NICHT in der Bibliothek, also kann kein
    Cloud-Skript beschaedigt werden -- regulaere Neuanlage ueber den
    Namensdialog."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _binding_bound("USER;entwurf"),
            _scripts_listing("USER;fremd"),  # bound_code_name -- Entwurf nicht dabei
            _scripts_listing("USER;fremd"),  # classify_binding_target -> "draft"
            {"ok": True, "x": 1.0, "y": 1.0},  # container_rect
            {"ok": True, "present": True},  # dialog_state
            {"ok": True},  # type_name
            {"ok": True, "clicked": True},  # confirm
            {"ok": True, "title": "Neues Skript", "unsaved": False, "dialog_open": False},
            *_read_names_responses("Neues Skript"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Neues Skript"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_new"
    # Die Ausnahme steht im Ergebnis, nicht nur im Quelltext.
    assert any("Entwurf" in w for w in result["warnings"]), result["warnings"]


def test_save_bricht_weiter_ab_wenn_die_bindung_auf_ein_gespeichertes_skript_zeigt(monkeypatch) -> None:
    """Gegenprobe zum Test darueber -- dieselbe Lage, aber die gebundene ID
    STEHT in der Bibliothek. Das Schutzgitter bleibt zu: kein Klick, kein
    Tastendruck."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _binding_bound("USER;echt"),
            _scripts_listing("USER;echt"),  # bound_code_name
            _scripts_listing("USER;echt"),  # classify_binding_target -> "saved"
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Neues Skript"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "bound_to_different_script"
    assert result["data"]["binding_target"] == "saved"
    assert client.calls == [], "kein Fokus-Klick, kein Ctrl+S"


def test_save_bricht_weiter_ab_wenn_die_skriptliste_nicht_lesbar_ist(monkeypatch) -> None:
    """Die gefaehrlichste Variante: laesst sich nicht feststellen, ob ein
    gespeichertes Skript hinter der Bindung steht, gilt die STRENGERE
    Lesart. Ein fehlgeschlagener Lesezugriff darf kein Schutzgitter
    oeffnen."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _binding_bound("USER;unbekannt"),
            {"ok": False, "error": "facade_not_found"},  # bound_code_name
            {"ok": False, "error": "facade_not_found"},  # classify_binding_target -> "unknown"
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "Neues Skript"}, sleep=_no_sleep))

    assert result["ok"] is False
    assert result["status"] == "bound_to_different_script"
    assert result["data"]["binding_target"] == "unknown"
    assert any("NICHT feststellen" in w for w in result["warnings"]), result["warnings"]
    assert client.calls == [], "kein Fokus-Klick, kein Ctrl+S"


# -- already_saved -----------------------------------------------------------
# Befund vom 21.08.2026, zweimal reproduziert: stand der Editor-Inhalt bereits
# in der Cloud (weil ein vorheriges tv_pine_compile_and_add_to_chart ihn
# dorthin geschrieben hatte), aenderte Ctrl+S die Revision nicht mehr -- und
# der Poll wertete das als Misserfolg (`not_confirmed_saved_direct`). Dabei
# stand `unsaved: false` schon in der ERSTEN Poll-Runde. Der Nutzer las "nicht
# bestaetigt", obwohl sein Stand gesichert war, und versuchte es erneut.


def test_save_meldet_already_saved_ohne_zu_druecken(monkeypatch) -> None:
    """Nichts zu speichern ist kein Fehlschlag, sondern das erreichte Ziel --
    und es wird gar nicht erst gedrueckt. Nachgewiesen ueber `client.calls`:
    kein Fokus-Klick, kein Tastendruck."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},  # is_editor_open
            {"ok": True, "present": False},  # pre_existing_dialog
            _bound(),
            _listing("7.0"),  # Vorher-Stand
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "zz_test_bound_script"},
            *_read_names_responses("zz_test_bound_script"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_bound_script"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "already_saved"
    assert result["data"]["saved"] is True
    assert result["data"]["version"] == "7.0"
    assert result["data"]["editor_name"] == "zz_test_bound_script"
    assert result["warnings"], "der Grund muss benannt sein"
    assert result["side_effects"] == [], "es wurde nichts geschrieben"
    assert client.calls == [], "kein Fokus-Klick, kein Ctrl+S"


def test_save_drueckt_weiterhin_wenn_der_merker_unbekannt_ist(monkeypatch) -> None:
    """Gegenprobe: liefert der Merker `None` (Knopf nicht im DOM, Lesefehler),
    ist der Zustand UNBEKANNT -- dann wird regulaer gespeichert und belegt,
    statt eine Zusicherung zu raten. Ohne diese Gegenprobe koennte aus einem
    unlesbaren Merker ein stilles 'schon gespeichert' werden."""
    client = ScriptedClient(
        [
            {"ok": True, "open": True},
            {"ok": True, "present": False},
            _bound(),
            _listing("3.0"),
            {"ok": True, "unsaved": None, "dialog_open": False, "title": None},  # unbekannt
            {"ok": True, "x": 500.0, "y": 400.0},  # container_rect -- es wird gedrueckt
            {"ok": True, "unsaved": False, "dialog_open": False, "title": "zz_test_bound_script"},
            _listing("4.0"),  # Version gestiegen -> echter Speichervorgang
            *_read_names_responses("zz_test_bound_script"),
        ]
    )
    _patch_resolver(monkeypatch, client)

    result = asyncio.run(pine_save.pine_save({"name": "zz_test_bound_script"}, sleep=_no_sleep))

    assert result["ok"] is True, result
    assert result["status"] == "saved_updated"
    assert result["side_effects"] == ["pine_skript_in_cloud_gespeichert"]
    assert client.calls, "hier MUSS gedrueckt worden sein"
