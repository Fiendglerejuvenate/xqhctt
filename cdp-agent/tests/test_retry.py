# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Backoff-Werte der Reconnect-Politik: 5 Versuche, Basis 500 ms, Deckel 30 s."""

from __future__ import annotations

from cdp.retry import RetryPolicy


def test_vorgabe_entspricht_dem_altcode() -> None:
    policy = RetryPolicy()
    assert (policy.attempts, policy.base_seconds, policy.cap_seconds) == (5, 0.5, 30.0)
    # Fuenf Versuche heisst vier Pausen dazwischen.
    assert policy.delays() == [0.5, 1.0, 2.0, 4.0]


def test_deckel_greift_bei_vielen_versuchen() -> None:
    delays = RetryPolicy(attempts=9, base_seconds=0.5, cap_seconds=30.0).delays()
    assert delays == [0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0]


def test_ein_einziger_versuch_hat_keine_pause() -> None:
    assert RetryPolicy(attempts=1).delays() == []
