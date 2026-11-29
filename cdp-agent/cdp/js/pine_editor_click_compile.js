/*
 * Klickt "Dem Chart hinzufuegen" (Kompilieren, `pine_compile`) --
 * ausschliesslich ueber `data-qa-id="add-script-to-chart"`
 * (lokalisierungsunabhaengig, gemessen 23.07.2026 gegen die deutsch-
 * sprachige Oberflaeche: Button-Text "Dem Chart hinzufuegen", `data-qa-id`
 * bleibt konstant). KEIN Fallback auf einen anderen Button oder Tastatur-
 * Shortcut: wird der Button nicht gefunden, ist er deaktiviert oder
 * ausgeblendet, endet der Aufruf mit `clicked:false` und es wird NICHTS
 * anderes geklickt -- die Kernmine dieser Tool-Gruppe: der Vorgaenger fiel
 * hier auf den falschen, lokalisierten "Speichern"-Button durch und
 * ueberschrieb ein echtes Nutzerskript.
 */
(() => {
  // `attempted` haelt fest, ob `btn.click()` schon
  // betreten war, als die Ausnahme flog. Ohne diese Marke muesste der
  // Aufrufer im Ausnahmefall raten, ob etwas ausgeloest wurde -- und die
  // teurere Fehlannahme ist "es ist nichts passiert" (dieselbe Abwaegung wie
  // bei `bound` in `pine_editor_binding_state.js`).
  let attempted = false;
  try {
    const btn = document.querySelector('[data-qa-id="add-script-to-chart"]');
    if (!btn) {
      return { ok: true, clicked: false, reason: "button_not_found" };
    }
    if (btn.disabled) {
      return { ok: true, clicked: false, reason: "button_disabled" };
    }
    if (btn.offsetParent === null) {
      return { ok: true, clicked: false, reason: "button_hidden" };
    }
    attempted = true;
    btn.click();
    return { ok: true, clicked: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error), attempted: attempted };
  }
})();
