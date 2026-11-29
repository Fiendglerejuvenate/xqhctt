// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Generischer Modal-Dialog-Waechter (Nacharbeit, Zustandsschutz-
 * Fixture): TradingViews neuere Dialog-Komponente traegt uniform
 * `[data-dialog-name]` -- gemessen 23.07.2026 an `select-broker-dialog`
 * (Trade-Knopf) UND `open-user-script-dialog` (Pine "Skript oeffnen") --
 * unabhaengig vom lokalisierten Namen selbst (der
 * Attributwert ist teils leer, teils lokalisiert, wird hier NICHT
 * gelesen, nur die Existenz des Attributs).
 *
 * `confirm-dialog` wird ausdruecklich AUSGENOMMEN: der hat seinen eigenen,
 * dedizierten Restore-Schritt (`pine_common.cancel_unsaved_changes_dialog`),
 * der NUR "Abbrechen" klickt, nie "Speichern" -- ein genereller Klick auf
 * einen Schliessen-Knopf oder ein blindes Escape darf dieses Sicherheitsnetz
 * nicht umgehen (nie "Speichern" bestaetigen).
 *
 * Der Pine-Editor-Dialog selbst gehoert NICHT zu dieser Familie (kein
 * `data-dialog-name`, gemessen) -- der bleibt beim bestehenden, eigenen
 * Restore-Schritt weiter oben.
 *
 * **Zwei Attribut-Konventionen fuer den Schliessen-Knopf gemessen
 * (23.07.2026, Nacharbeit):** `select-broker-dialog` hat KEINEN eigenen
 * Knopf. `open-user-script-dialog`s Kopfzeilen-Knopf traegt
 * `data-qa-id="close"` -- NICHT `data-name="close"` (das war der eigentliche
 * Fehler der ersten Fassung: der Knopf existiert, wurde aber nie gefunden,
 * jede Runde griff nur ins Leere). Beide Attribute werden deshalb geprueft.
 */
(() => {
  const out = [];
  document.querySelectorAll('[data-dialog-name]').forEach((el) => {
    if (el.getAttribute('data-name') === 'confirm-dialog') {
      return;
    }
    out.push({
      data_name: el.getAttribute('data-name'),
      has_close_button: !!el.querySelector('[data-name="close"], [data-qa-id="close"]'),
    });
  });
  return { ok: true, dialogs: out };
})();
