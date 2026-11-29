// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Findet den LEBENDIGEN Pine-Monaco-Editor ueber React-Fiber.
 *
 * Kein API-Weg vorhanden -- TradingView haengt den Editor nicht an
 * `window.TradingViewApi`. Der DOM-Container `.monaco-editor.pine-editor-monaco`
 * traegt zwei gemessene Fallen (live gemessen 23.07.2026, Technik identisch
 * zum JS-Vorgaenger):
 *   1) Eine 0x0-Karteileiche ohne React-Fiber haengt permanent unter
 *      `.chart-page`, auch bei geschlossenem Editor -- ein blosses
 *      `querySelector()` kann sie treffen.
 *   2) `env.editor.getEditors()` haeuft ueber mehrere Oeffnen/Schliessen-
 *      Zyklen "tote" Editor-Instanzen an; sie beantworten `getValue()`/
 *      `setValue()` klaglos, obwohl nicht im DOM verankert.
 * Kriterium fuer "lebendig": `isConnected` + tatsaechliche Bildschirmgroesse
 * -- NICHT `offsetParent` (misst bei diesem `position:fixed`-Dialog
 * durchgehend `null`, obwohl sichtbar; gemessen 23.07.2026 am offenen
 * Pine-Dialog: 996x759px auf dem Bildschirm, `offsetParent === null`).
 *
 * Ergebnis dieses Fragments: `{editor, env}` bei einem lebendigen Editor,
 * sonst `null`. Wird ueber den `FIND_MONACO`-Platzhalter (`cdp.js_loader`)
 * in andere Bausteine eingesetzt -- kein Sanitizing noetig, statischer Code,
 * kein Nutzerwert.
 *
 * Gemessen 23.07.2026 (nach einem sehr langen Testlauf mit vielen Dutzend
 * Oeffnen/Schliessen-Zyklen in derselben Sitzung, einmalig reproduziert):
 * `getEditors()` haeuft mit jedem Zyklus eine weitere Instanz an (Falle 2
 * oben) -- IN SELTENEN FAELLEN meldet dabei kurzzeitig mehr als eine
 * Instanz gleichzeitig `isConnected` + nicht-null Groesse (z. B. waehrend
 * einer Dialog-Animation). `getEditors()` liefert sie in Anlege-Reihenfolge
 * (aelteste zuerst) -- ein Scan von VORNE traf in diesem Fall die AELTERE,
 * bereits inhaltlich veraltete Instanz. Deshalb Scan von HINTEN: die
 * ZULETZT angelegte Instanz gewinnt unter mehreren gleichzeitig lebendig
 * wirkenden Kandidaten.
 */
(function findMonacoEditor() {
  function pickLiveEditor(editors) {
    let fallback = null;
    for (let e = editors.length - 1; e >= 0; e--) {
      const node = editors[e].getDomNode?.();
      if (!node?.isConnected) continue;
      const rect = node.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) return editors[e];
      if (!fallback) fallback = editors[e];
    }
    return fallback;
  }
  const containers = Array.prototype.slice.call(
    document.querySelectorAll(".monaco-editor.pine-editor-monaco")
  );
  containers.sort((a, b) => (b.offsetParent ? 1 : 0) - (a.offsetParent ? 1 : 0));
  for (let c = containers.length - 1; c >= 0; c--) {
    let el = containers[c];
    let fiberKey;
    for (let i = 0; i < 20; i++) {
      if (!el) break;
      fiberKey = Object.keys(el).find((k) => k.startsWith("__reactFiber$"));
      if (fiberKey) break;
      el = el.parentElement;
    }
    if (!fiberKey) continue;
    let current = el[fiberKey];
    for (let d = 0; d < 15; d++) {
      if (!current) break;
      if (current.memoizedProps?.value?.monacoEnv) {
        const env = current.memoizedProps.value.monacoEnv;
        if (env.editor && typeof env.editor.getEditors === "function") {
          const live = pickLiveEditor(env.editor.getEditors());
          if (live) return { editor: live, env: env };
        }
      }
      current = current.return;
    }
  }
  return null;
})()
