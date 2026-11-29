// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Code aus dem geoeffneten Pine-Editor (`pine_get_source`).
 * Der FIND-MONACO-Baustein kommt aus `pine_find_monaco.js`.
 */
(() => {
  try {
    const m = __FIND_MONACO__;
    if (!m) {
      return { ok: false, reason: "editor_not_found" };
    }
    const source = m.editor.getValue();
    return { ok: true, source: source, length: source.length, line_count: source.split("\n").length };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
