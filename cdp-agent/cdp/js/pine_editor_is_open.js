/*
 * Prueft, ob ein lebendiger Pine-Editor im DOM haengt
 * (`tools/pine_common.is_editor_open`). Der FIND-MONACO-Baustein kommt aus
 * `pine_find_monaco.js` (Platzhalter, kein Nutzerwert -- kein Sanitizing).
 */
(() => {
  try {
    const m = __FIND_MONACO__;
    return { ok: true, open: m !== null };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
