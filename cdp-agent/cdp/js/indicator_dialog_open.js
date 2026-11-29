/*
 * Oeffnet den Indikator-Dialog ueber den Toolbar-Button.
 *
 * `[data-name="open-indicators-dialog"]` ist lokalisierungsunabhaengig
 * -- anders als der Vorgaenger, der an Textselektoren scheiterte.
 *
 * Ist der Dialog schon offen (`[data-name="indicators-dialog"]` vorhanden),
 * ist das ein No-op ("already"), kein Fehler -- ein vorheriger, nicht sauber
 * geschlossener Aufruf darf den naechsten nicht blockieren.
 *
 * Wirft nie: eine fehlende Schaltflaeche liefert ok:false statt einer Ausnahme.
 */
(() => {
  try {
    if (document.querySelector('[data-name="indicators-dialog"]')) {
      return { ok: true, opened: "already" };
    }
    const button = document.querySelector('[data-name="open-indicators-dialog"]');
    if (!button) {
      return { ok: false, reason: "button_not_found" };
    }
    button.click();
    return { ok: true, opened: "clicked" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
