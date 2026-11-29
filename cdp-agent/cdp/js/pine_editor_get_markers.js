// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die Monaco-Marker (Compile-Diagnosen) des geoeffneten Editors
 * (`pine_get_errors`/`pine_compile`).
 *
 * `severity` filtert NICHT hier -- das ist die Kernmine dieser Tool-Gruppe
 * und geschieht bewusst auf der Python-Seite (`tools/pine_compile.py`), wo
 * ein Mock-Test sie ohne echten Browser beweisen kann. Monaco-
 * `MarkerSeverity`: 1 = Hint, 2 = Info, 4 = Warning, 8 = Error (gemessen
 * 23.07.2026 gegen die deutschsprachige Oberflaeche: ein unbekannter
 * Bezeichner liefert severity 8).
 *
 * KORRIGIERT 26.07.2026 (direkt gemessen -- die fruehere Aussage
 * "Marker entstehen erst NACH einem Kompilier-Durchlauf" war falsch): der
 * Lint-Durchlauf haengt an der QUELLTEXTAENDERUNG, nicht am
 * `add-script-to-chart`-Klick. Zwei Messrunden ohne jeden Klick (und eine
 * dritte, in der der Klick mit `button_not_found` scheiterte) lieferten die
 * Marker trotzdem. Zeitverlauf je Quelltextwechsel, gemessen ueber
 * `onDidChangeMarkers`:
 *   - die Marker des VORHERIGEN Skripts werden 2-50 ms nach der Aenderung
 *     geloescht (die Liste ist danach leer),
 *   - das Lint-Ergebnis erscheint 0.87-1.75 s nach der Aenderung (n=8,
 *     davon 4 unter der Last der Pine-Testgruppe),
 *   - ein FEHLERFREIES Skript erzeugt ueberhaupt kein Ergebnis-Ereignis.
 * Daraus folgt die harte Grenze dieser Datenlage: eine leere Markerliste ist
 * NICHT von "Lint laeuft noch" unterscheidbar -- es gibt kein positives
 * "fertig"-Signal. Ein Compile-Klick fuegt zusaetzlich ein zweites
 * Diagnose-Set desselben Fehlers unter dem Owner "owner" hinzu (das
 * Editor-Lint schreibt unter `_generated_diagnostic_collection_name_#0`).
 *
 * `pine_get_errors` liest den zuletzt bekannten Stand und kompiliert selbst
 * nicht neu.
 *
 * Der FIND-MONACO-Baustein kommt aus `pine_find_monaco.js`.
 */
(() => {
  try {
    const m = __FIND_MONACO__;
    if (!m) {
      return { ok: false, reason: "editor_not_found" };
    }
    const model = m.editor.getModel();
    if (!model) {
      return { ok: false, reason: "no_model" };
    }
    const markers = m.env.editor.getModelMarkers({ resource: model.uri });
    return {
      ok: true,
      markers: markers.map((mk) => ({ line: mk.startLineNumber, column: mk.startColumn, message: mk.message, severity: mk.severity })),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
