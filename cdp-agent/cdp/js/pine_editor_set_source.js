// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schreibt Code in den geoeffneten Pine-Editor und liest ihn sofort zurueck
 * (`pine_set_source`) -- die Rueecklesung ist Teil DIESES
 * Bausteins, nicht ein zweiter Aufruf, damit zwischen Schreiben und Lesen
 * garantiert kein zweiter Editor-Zustand dazwischenfunkt.
 *
 * Der Parameter fuer den neuen Quelltext ist bereits durch
 * `cdp.sanitize.safe_string()` gelaufen.
 * Der FIND-MONACO-Baustein kommt aus `pine_find_monaco.js`.
 */
(() => {
  try {
    const m = __FIND_MONACO__;
    if (!m) {
      return { ok: false, reason: "editor_not_found" };
    }
    m.editor.setValue(__SOURCE__);
    const readback = m.editor.getValue();
    return { ok: true, source: readback };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
