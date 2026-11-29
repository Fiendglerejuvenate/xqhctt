"""Mock-Tests fuer das Cross-Prozess-Chart-Zustands-Schloss.

Die eigentliche Sperrlogik (`_try_lock_handle`/`acquire`/`release`) liegt in
`cdp/run_lock.py` -- hier getestet direkt gegen dieses Modul.
`live_run_lock.py` (dieses Verzeichnis) bleibt der duenne pytest-Einstieg
(`acquire_or_exit`/`release_if_own`) und wird nur noch fuer dessen eigenes
`pytest.exit()`-Verhalten separat geprueft (unterster Testblock).

Nachtrag 28.07.2026 (Identitaetspruefung): die fruehere Fassung
erkannte ein verwaistes Schloss an einer toten PID im Dateiinhalt -- brach
aber faelschlich ab, wenn Windows die beendete PID an ein voellig fremdes,
lebendes Programm neu vergeben hatte. Die jetzige Fassung prueft ueberhaupt
keine PID mehr, sondern haelt eine echte Betriebssystem-Datei-Sperre
(`msvcrt.locking`) auf einem offenen Handle. Diese Tests belegen genau das:
der Dateiinhalt ist fuer die Pruefung irrelevant (auch eine "recycelte", frei
erfundene fremde PID im Inhalt darf die Uebernahme nicht verhindern), waehrend
eine echte Sperre auf einem zweiten, tatsaechlich offenen Handle -- ob im
selben oder einem fremden Prozess -- weiterhin zuverlaessig blockiert. Kein
echter Fremdprozess noetig: ein zweites Handle im selben Testprozess sperrt
exakt so exklusiv wie ein fremder Prozess (empirisch bestaetigt, s. Kommentar
in `cdp/run_lock.py`).
"""

from __future__ import annotations

import msvcrt

import pytest

import live_run_lock
from cdp import run_lock


@pytest.fixture(autouse=True)
def _isoliertes_schloss(tmp_path, monkeypatch):
    """Zeigt `LOCK_PATH` auf eine Testdatei statt die echte Windows-Temp-Sperre
    -- diese Tests duerfen weder einen echten Live-Lauf blockieren noch
    dessen Sperrdatei anfassen. Setzt ausserdem den Modul-globalen
    `_held_handle`/`_refcount` nach jedem Test zurueck, falls ein Test sie
    gesetzt liess."""
    monkeypatch.setattr(run_lock, "LOCK_PATH", tmp_path / "test_live.lock")
    yield
    if run_lock._held_handle is not None:
        run_lock._held_handle.close()
        run_lock._held_handle = None
    run_lock._refcount = 0


def _open_and_lock_second_handle(path) -> "object":
    """Simuliert einen echten Halter: ein zweites, unabhaengiges Handle auf
    dieselbe Datei mit einer echten Betriebssystem-Sperre. Der Aufrufer muss
    das zurueckgegebene Handle am Ende selbst entsperren und schliessen."""
    path.touch(exist_ok=True)
    handle = open(path, "r+b")
    handle.write(b"0")
    handle.flush()
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    return handle


def _unlock_and_close(handle) -> None:
    handle.seek(0)
    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    handle.close()


# -- Frischer Erwerb ohne Vorgeschichte --------------------------------------


def test_try_lock_handle_erwirbt_die_sperre_ohne_bestehende_datei() -> None:
    assert not run_lock.LOCK_PATH.exists()
    handle = run_lock._try_lock_handle()
    try:
        assert handle is not None
        assert run_lock.LOCK_PATH.exists()
    finally:
        _unlock_and_close(handle)


# -- Der Kernfall: recycelte Fremd-PID im Inhalt ----------------------------


def test_try_lock_handle_uebernimmt_datei_mit_recycelter_fremder_pid_im_inhalt() -> None:
    """Schreibt eine frei erfundene, moeglicherweise "recycelte" fremde PID in
    die Datei -- OHNE die Datei tatsaechlich per Betriebssystem-Sperre zu
    halten (kein offenes Halter-Handle). Genau das war der einst gemessene
    Fehlalarm: der alte Code las diese Zahl und hielt sie faelschlich fuer
    einen lebenden Halter. Die neue Pruefung liest den Inhalt gar nicht mehr
    zur Entscheidung -- die Uebernahme muss trotzdem gelingen."""
    run_lock.LOCK_PATH.write_text("999999999", encoding="utf-8")

    handle = run_lock._try_lock_handle()
    try:
        assert handle is not None, (
            "Uebernahme trotz frei erfundener Fremd-PID im Inhalt fehlgeschlagen -- "
            "der einst gemessene Fehlalarm waere damit nicht behoben"
        )
    finally:
        _unlock_and_close(handle)


def test_acquire_gelingt_bei_verwaistem_schloss_mit_toter_pid_im_inhalt() -> None:
    """Derselbe Verwaisungsfall auf der Hoehe von `acquire()`/`RunLockHeld`:
    eine Datei mit einer Kennung, zu der kein Prozess laeuft,
    darf `acquire()` nicht verweigern -- der Aufruf muss anlaufen, statt mit
    `RunLockHeld` abzubrechen."""
    run_lock.LOCK_PATH.write_text("999999999", encoding="utf-8")

    run_lock.acquire()  # wirft nicht
    assert run_lock._held_handle is not None


# -- Gegenrichtung: eine ECHTE Sperre blockiert weiterhin --------------------


def test_try_lock_handle_scheitert_wenn_ein_anderes_handle_wirklich_sperrt() -> None:
    """Ein zweites, echtes Handle haelt die Betriebssystem-Sperre -- die
    Pruefung muss `None` liefern, sonst traegt der Schutz nichts mehr bei
    (Grundsatz 'Merkmal gegen den Gegenzustand messen')."""
    holder = _open_and_lock_second_handle(run_lock.LOCK_PATH)
    try:
        handle = run_lock._try_lock_handle()
        assert handle is None, "Erwarteter Abbruch bei echter Fremdsperre blieb aus"
    finally:
        _unlock_and_close(holder)


def test_acquire_wirft_run_lock_held_mit_halter_pid_wenn_echt_gesperrt() -> None:
    """Gegenprobe zu `test_acquire_gelingt_bei_verwaistem_schloss...`: ein
    tatsaechlich gehaltenes Schloss muss `acquire()` mit `RunLockHeld`
    abbrechen -- die Meldung nennt die haltende PID aus dem Dateiinhalt im
    Klartext."""
    holder = _open_and_lock_second_handle(run_lock.LOCK_PATH)
    holder.seek(run_lock._PID_OFFSET)
    holder.write(b"4242")
    holder.flush()
    try:
        with pytest.raises(run_lock.RunLockHeld) as exc_info:
            run_lock.acquire()
        assert "4242" in str(exc_info.value)
        assert run_lock._held_handle is None
    finally:
        _unlock_and_close(holder)


# -- Nach Freigabe des echten Halters geht der Erwerb wieder ----------------


def test_try_lock_handle_gelingt_nach_freigabe_des_echten_halters() -> None:
    holder = _open_and_lock_second_handle(run_lock.LOCK_PATH)
    assert run_lock._try_lock_handle() is None
    _unlock_and_close(holder)

    handle = run_lock._try_lock_handle()
    try:
        assert handle is not None
    finally:
        _unlock_and_close(handle)


# -- acquire(): Erfolgspfad und Reentranz ------------------------------------


def test_acquire_haelt_das_schloss_und_ist_reentrant_im_selben_prozess() -> None:
    run_lock.acquire()
    assert run_lock._held_handle is not None
    assert run_lock._refcount == 1
    # Zweiter Aufruf im selben Prozess -- kein erneutes Sperren, kein Fehler,
    # nur der Referenzzaehler steigt.
    run_lock.acquire()
    assert run_lock._refcount == 2


def test_acquire_schreibt_die_eigene_pid_nur_informativ() -> None:
    """Liest ueber das eigene, haltende Handle -- ein zweiter, unabhaengiger
    Lesezugriff (z. B. `Path.read_text()`) wuerde selbst an der gesperrten
    Region scheitern (`PermissionError`), das ist kein Test-Bug, sondern
    genau die Exklusivitaet, die diese Loesung herstellt."""
    import os

    run_lock.acquire()
    run_lock._held_handle.seek(run_lock._PID_OFFSET)
    content = run_lock._held_handle.read().decode("utf-8")
    assert content == str(os.getpid())


# -- release(): entfernt nur die eigene Sperre, respektiert den Zaehler -----


def test_release_entsperrt_und_entfernt_die_datei() -> None:
    run_lock.acquire()
    assert run_lock.LOCK_PATH.exists()

    run_lock.release()

    assert run_lock._held_handle is None
    assert not run_lock.LOCK_PATH.exists()
    # Nach der Freigabe muss ein neuer Erwerb wieder moeglich sein.
    handle = run_lock._try_lock_handle()
    try:
        assert handle is not None
    finally:
        _unlock_and_close(handle)


def test_release_loest_erst_bei_refcount_null_wirklich_auf() -> None:
    """Zwei verschachtelte `acquire()` (Session-Hold + ein `get_client()`-
    Aufruf darin) duerfen durch EINE `release()` nicht schon vollstaendig
    aufgeloest werden -- sonst koennte eine zweite Session waehrend einer
    laufenden ersten dazwischenschluepfen."""
    run_lock.acquire()
    run_lock.acquire()
    assert run_lock._refcount == 2

    run_lock.release()
    assert run_lock._held_handle is not None, "Erste release() hat die Sperre schon geloest"
    assert run_lock.LOCK_PATH.exists()

    run_lock.release()
    assert run_lock._held_handle is None
    assert not run_lock.LOCK_PATH.exists()


def test_release_fasst_ein_fremdes_schloss_nicht_an() -> None:
    """Diese Session haelt gar nichts (`_held_handle` ist `None`) -- eine
    zwischenzeitlich von einem anderen Prozess gehaltene Sperre darf
    `release()` nicht anfassen."""
    holder = _open_and_lock_second_handle(run_lock.LOCK_PATH)
    try:
        assert run_lock._held_handle is None
        run_lock.release()  # no-op
        # Die fremde Sperre besteht unveraendert weiter -- ein eigener
        # Erwerbsversuch scheitert immer noch.
        assert run_lock._try_lock_handle() is None
    finally:
        _unlock_and_close(holder)


# -- acquire_or_exit()/release_if_own(): duenner pytest-Einstieg -------------


def test_acquire_or_exit_haelt_das_schloss_und_ist_reentrant_im_selben_prozess() -> None:
    assert live_run_lock.acquire_or_exit() is True
    assert run_lock._held_handle is not None
    # Zweiter Aufruf im selben Prozess -- kein erneutes Sperren, kein Fehler.
    assert live_run_lock.acquire_or_exit() is True


def test_release_if_own_entsperrt_und_entfernt_die_datei() -> None:
    live_run_lock.acquire_or_exit()
    assert run_lock.LOCK_PATH.exists()

    live_run_lock.release_if_own()

    assert run_lock._held_handle is None
    assert not run_lock.LOCK_PATH.exists()


def test_release_if_own_fasst_ein_fremdes_schloss_nicht_an() -> None:
    holder = _open_and_lock_second_handle(run_lock.LOCK_PATH)
    try:
        assert run_lock._held_handle is None
        live_run_lock.release_if_own()  # no-op
        assert run_lock._try_lock_handle() is None
    finally:
        _unlock_and_close(holder)


def test_acquire_or_exit_bricht_bei_belegtem_schloss_per_pytest_exit_mit_returncode_1_ab(
    pytester, monkeypatch
) -> None:
    """Isolierte, aber echte Pytest-Session (wie beim Rot-Nachweis der
    Zustandsschutz-Fixtures) -- `pytest.exit()` terminiert eine ganze Session
    sofort und darf deshalb nicht direkt in dieser aeusseren Suite ausgeloest
    werden. `_try_lock_handle` wird im Kern-Modul auf `None` erzwungen, um den
    Abbruchpfad unabhaengig von der echten Datei-Sperre zu pruefen; der
    Rueckgabewert zeigt, dass ein Abbruch NICHT wie ein durchgelaufener
    (gruener) Lauf aussieht."""
    monkeypatch.setattr(run_lock, "_try_lock_handle", lambda: None)

    pytester.makepyfile(
        """
        import live_run_lock

        def test_innerer_versuch_bei_belegtem_schloss():
            live_run_lock.acquire_or_exit()
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")

    assert result.ret != 0, "Abbruch wegen belegtem Schloss lieferte Rueckgabewert 0 (wie ein gruener Lauf)"


def test_acquire_or_exit_erfolgspfad_liefert_andere_session_returncode_als_abbruch(
    pytester, monkeypatch
) -> None:
    """Gegenprobe zum vorigen Test: derselbe Aufbau, aber ohne erzwungenen
    Fehlschlag -- der Rueckgabewert muss sich vom Abbruchfall unterscheiden."""
    pytester.makepyfile(
        """
        import live_run_lock

        def test_innerer_erfolgreicher_versuch():
            assert live_run_lock.acquire_or_exit() is True
        """
    )
    result = pytester.runpytest_inprocess("-p", "no:cacheprovider")

    assert result.ret == 0
