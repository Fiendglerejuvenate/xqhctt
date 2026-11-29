// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest, ob der geoeffnete Pine-Editor SCHREIBGESCHUETZT ist
 * (`pine_chart_source`). Der FIND-MONACO-Baustein kommt aus
 * `pine_find_monaco.js`.
 *
 * Gemessen 22.08.2026: nach dem Oeffnen eines fremden, quelloffen
 * veroeffentlichten Skripts ueber das `{}`-Icon der Legende meldet Monaco
 * `getRawOptions().readOnly === true` (TradingView zeigt daneben den Hinweis
 * "Dieses Script ist schreibgeschuetzt"). Bei einem EIGENEN Skript bleibt der
 * Wert `false`. Der Schreibschutz ist damit ein GEMESSENER Zustand und keine
 * Eigenschaft des Weges -- deshalb wird er gelesen und mitgeliefert, statt
 * behauptet zu werden.
 *
 * `getRawOptions()` statt `getOption(<nummer>)`: die Nummern der
 * Monaco-Optionen sind eine interne Aufzaehlung und verschieben sich mit
 * jeder Monaco-Version.
 */
(() => {
  try {
    const m = __FIND_MONACO__;
    if (!m) {
      return { ok: false, reason: "editor_not_found" };
    }
    let readOnly = null;
    try {
      readOnly = m.editor.getRawOptions ? m.editor.getRawOptions().readOnly === true : null;
    } catch {
      readOnly = null;
    }
    return { ok: true, read_only: readOnly };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
