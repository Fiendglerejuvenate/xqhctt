/*
 * Misst, ob der Indikator-Dialog offen UND benutzbar ist.
 *
 * Zwei getrennte Anker, beide lokalisierungsunabhaengig:
 * - `[data-name="indicators-dialog"]` -- der Dialog selbst.
 * - `#indicators-dialog-search-input` -- das Suchfeld. Es wird von React
 *   ERST NACH dem Dialog gemountet (gemessen 22.07.2026, s.
 *   `tools/indicator_dialog.py`, TYPE_RETRY_ATTEMPTS): der Dialog meldet
 *   sich als offen, bevor getippt werden kann. Wer nur den Dialog prueft,
 *   behauptet Benutzbarkeit, die noch nicht da ist -- deshalb hier beide
 *   Felder getrennt, statt eines geglaetteten "offen".
 *
 * Reiner Lesezugriff, veraendert nichts. Wirft nie.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="indicators-dialog"]');
    const input = document.getElementById("indicators-dialog-search-input");
    return {
      ok: true,
      open: Boolean(dialog),
      search_input_ready: Boolean(input),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
