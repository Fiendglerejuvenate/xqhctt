/*
 * Klickt den "Entfernen"-Knopf in der Zeile eines bestimmten Skripts im
 * Oeffnen-Dialog (`[data-name="open-user-script-dialog"]`) -- der einzige
 * gemessene Loeschweg der Oberflaeche (02.08.2026: das Titelmenue des
 * Editors hat KEINEN Loeschpunkt, seine sieben Eintraege sind Speichern,
 * Kopie erstellen, Umbenennen, Aenderungen verwerfen, move-to-bottom, Neu
 * erstellen und Oeffnen).
 *
 * Der Knopf traegt `data-name="remove-button"` -- sprachunabhaengig, kein
 * Textvergleich noetig. Sein `aria-label`/`title` ist lokalisiert
 * ("Entfernen") und wird bewusst NICHT ausgewertet.
 *
 * Der ZEILENNAME steht im `title`-Attribut des umschliessenden
 * `itemInfo`-Elements, nicht im Text der Zeile: der sichtbare Name ist zur
 * Suchhervorhebung in einzelne `<span>` je Buchstabe zerlegt, und die Zeile
 * traegt zusaetzlich "Version: ...". Verglichen wird deshalb das
 * title-Attribut, exakt und ohne Teilstring-Fallback -- getroffen werden
 * muss genau ein Skript, sonst wird NICHT geklickt.
 *
 * Der Klick loescht noch nichts: er oeffnet TradingViews Rueckfrage
 * (`[data-name="confirm-dialog"]`), s. `pine_delete_confirm_state.js`.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="open-user-script-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "open_dialog_not_found" };
    }
    const zeilen = [...dialog.querySelectorAll('[data-name="open-script-dialog-item-name"]')].map((eintrag) => {
      const info = eintrag.closest("[title]");
      return {
        name: (info?.getAttribute("title") || "").trim(),
        row: eintrag.closest('[class*="itemRow"]'),
      };
    });
    // `__NAME__` kommt bereits als fertiges JS-String-Literal aus
    // `sanitize.safe_string()` -- keine eigenen Anfuehrungszeichen drumherum.
    const ziel = __NAME__;
    const treffer = zeilen.filter((z) => z.name === ziel && z.row);
    if (treffer.length !== 1) {
      return {
        ok: false,
        reason: treffer.length === 0 ? "script_not_visible" : "ambiguous_script",
        matches: treffer.length,
        visible_names: zeilen.map((z) => z.name),
      };
    }
    const button = treffer[0].row.querySelector('[data-name="remove-button"]');
    if (!button) {
      return { ok: false, reason: "remove_button_not_found" };
    }
    button.click();
    return { ok: true, clicked: true, name: ziel };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
