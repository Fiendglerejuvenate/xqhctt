// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schnappschuss: steht TradingViews Oeffnen-Dialog
 * (`[data-name="open-user-script-dialog"]`) offen und traegt er sein
 * Suchfeld?
 *
 * Gepollt statt fest gewartet (gemessen in
 * `tests/test_pine_dialogs_live_smoke.py`): in einer laengeren Sitzung
 * braucht der Dialog erkennbar laenger als 2s, und eine zu frueh befuellte
 * Suchbox filtert gar nicht -- der Testlauf sah dann alle Vorschau-Eintraege
 * statt des gesuchten Skripts.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="open-user-script-dialog"]');
    if (!dialog) {
      return { ok: true, present: false, has_search: false };
    }
    return { ok: true, present: true, has_search: !!dialog.querySelector("input") };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
