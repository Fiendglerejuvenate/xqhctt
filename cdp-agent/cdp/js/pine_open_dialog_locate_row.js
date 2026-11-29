/*
 * Sucht im Oeffnen-Dialog die Zeile, deren EDITOR-NAME `__NAME__` entspricht,
 * und liefert deren Bildschirm-Mittelpunkt.
 *
 * Der Vergleich laeuft kleingeschrieben auf beiden Seiten. Vorher
 * verglich er zeichengleich -- `tv_pine_open_script_in_editor` versprach in
 * seiner Beschreibung "Gross-/Kleinschreibung egal", loeste das aber nur in
 * der nachgelagerten Bindungspruefung ein (`binding_matches()` in
 * `tools/pine_bind.py`); die Zeilenauswahl davor scheiterte bei abweichender
 * Schreibweise mit `script_not_found` und kam dort nie an.
 *
 * Folge fuer `matches`: Skripte, die sich nur in der Gross-/Kleinschreibung
 * unterscheiden ("Test" und "test"), zaehlen jetzt beide mit und fuehren zu
 * `ambiguous_script_name`. Das ist die gewollte Richtung -- vorher haette
 * eine der beiden Schreibweisen still die eine Zeile getroffen und die
 * andere gar keine.
 *
 * Der Dialog listet ausschliesslich EDITOR-Namen. Ein Code-Name (der Titel
 * aus dem indicator()-Aufruf) adressiert hier NICHT und findet keine Zeile --
 * anders als bei `tv_pine_get_script_source`, das ueber die
 * pine-facade-Liste geht und beide Namen kennt.
 *
 * Jede Zeile traegt ihren Namen in `[data-name="open-script-dialog-item-name"]`
 * (gemessen 23.07.2026). Der Skriptname selbst ist NUTZERTEXT und als Anker
 * zulaessig -- lokalisiert ist er nicht (gleiche Begruendung wie im
 * Loeschhelfer der Live-Tests).
 *
 * KEIN Teilstring-Treffer und KEIN "erste Zeile"-Rueckfall: die Auswahl
 * bindet die Editor-Session an das gewaehlte Skript, ein spaeteres
 * `pine_save` schreibt dann genau dorthin. Die falsche Zeile waere das
 * falsche Schreibziel.
 *
 * `matches` zaehlt ALLE exakt passenden Zeilen mit -- TradingView laesst
 * gleichnamige Skripte zu; bei mehr als einem Treffer entscheidet der
 * Aufrufer (`tools/pine_bind.py`) auf Abbruch statt zu raten.
 */
(() => {
  try {
    const target = __NAME__.toLowerCase();
    const items = document.querySelectorAll('[data-name="open-script-dialog-item-name"]');
    let matches = 0;
    let first = null;
    for (let i = 0; i < items.length; i++) {
      if ((items[i].textContent || "").trim().toLowerCase() === target) {
        matches += 1;
        if (first === null) {
          first = items[i];
        }
      }
    }
    if (first === null) {
      return { ok: false, reason: "exact_row_not_found", matches: 0, rows: items.length };
    }
    const rect = first.getBoundingClientRect();
    return {
      ok: true,
      matches: matches,
      rows: items.length,
      x: rect.x + rect.width / 2,
      y: rect.y + rect.height / 2,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
