# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Entwurfs-Schutz vor einem Eingriff, der den Editor-Inhalt ersetzt.

Herausgeloest aus `pine_chart_source.py`, damit dort die Anker-Mechanik
allein steht. Die Regel selbst ist die von `pine_bind.bind_to_target()` und
gemessen (22.08.2026, beide Faelle live am Quellcode-Icon der Legende):

- **Gebundene Session + ungespeicherte Aenderungen** -> TradingView zeigt
  seinen `warning-dialog`, dessen Vorgabe-Knopf das gebundene Cloud-Skript
  ueberschreiben wuerde. Der Aufruf bricht VOR dem ersten Klick ab.
- **Ungebundene Session + Entwurf** -> der Entwurf wird ohne Rueckfrage
  verworfen. Kein Cloud-Skript kann Schaden nehmen; der Text wird vorher
  gelesen und zurueckgegeben, damit er nicht still verschwindet.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Optional

from cdp.js_loader import load_js

from . import pine_common
from .contract import build_result

SAVE_STATE_EXPRESSION = load_js("pine_save_state")

_Sleep = Optional[Callable[[float], Awaitable[None]]]


async def check(client, *, sleep: _Sleep) -> tuple[Optional[dict], Optional[str]]:
    """Entwurfs-Schutz vor dem ersten Klick (Muster `pine_bind.bind_to_target`).

    Liefert `(fehlschlag, verworfener_entwurf)`. Ist `fehlschlag` gesetzt,
    reicht der Aufrufer es unveraendert als Tool-Ergebnis weiter und klickt
    nichts.
    """
    offen = await pine_common.is_unsaved_changes_dialog_open(client)
    if not offen.get("ok"):
        return build_result(False, "unsaved_dialog_check_failed", data={"detail": offen.get("error", "")}), None
    if offen.get("present"):
        return (
            build_result(
                False,
                "unsaved_changes_dialog_already_open",
                data={"dialog_type": offen.get("dialog_type")},
                warnings=[
                    "TradingViews 'Ungespeicherte Aenderungen'-Dialog stand bereits offen "
                    f"({offen.get('dialog_type')}) -- es wurde NICHTS geklickt."
                ],
            ),
            None,
        )

    binding = await pine_common.get_binding_state_stable(client, sleep=sleep)
    if not binding.get("ok"):
        return build_result(False, "binding_state_check_failed", data={"detail": binding.get("reason", "")}), None

    state = await client.evaluate(SAVE_STATE_EXPRESSION)
    if not state.get("ok"):
        return build_result(False, "editor_state_check_failed", data={"detail": state.get("error", "")}), None
    if state.get("unsaved") is None:
        return (
            build_result(
                False,
                "unsaved_state_unknown",
                warnings=[
                    "Ob der Editor ungespeicherte Aenderungen traegt, liess sich nicht feststellen "
                    "-- es wurde NICHTS geklickt (im Zweifel scheitern statt raten)."
                ],
            ),
            None,
        )

    bound = bool(binding.get("bound"))
    unsaved = bool(state.get("unsaved"))

    if bound and unsaved:
        return (
            build_result(
                False,
                "unsaved_changes_in_editor",
                data={
                    "bound_script_name": binding.get("script_name"),
                    "bound_script_title": binding.get("script_title"),
                },
                warnings=[
                    "Der Pine-Editor traegt ungespeicherte Aenderungen an einem bereits gebundenen "
                    "Cloud-Skript. Ein Oeffnen ueber das Quellcode-Icon loest TradingViews Rueckfrage "
                    "'Das Script speichern, bevor Sie ein neues oeffnen?' aus -- dieses Tool "
                    "beantwortet sie NIE (weder mit Speichern, das das Cloud-Skript ueberschreibt, "
                    "noch mit Nicht speichern, das die Aenderungen verwirft). Erst speichern oder den "
                    "Editor-Inhalt selbst verwerfen."
                ],
            ),
            None,
        )

    if unsaved:
        # Ungebundener Entwurf: TradingView verwirft ihn beim Oeffnen OHNE
        # Rueckfrage (gemessen). Vorher lesen, damit er nicht still verschwindet.
        draft = await pine_common.get_source(client)
        if not draft.get("ok"):
            return build_result(False, "source_check_failed", data={"detail": draft.get("error", "")}), None
        return None, draft.get("source")

    return None, None
