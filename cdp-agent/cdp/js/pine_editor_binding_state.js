// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest den Bindungszustand der Pine-Editor-Session -- MUSS vor
 * jedem Ctrl+S in `pine_save.py` ausgewertet werden, weil TradingView bei
 * einer bereits an ein Cloud-Skript gebundenen Session sofort und OHNE
 * Namensdialog speichert (der Ueberschreibpfad, der zu echtem Datenverlust
 * bei einem gebundenen Skript fuehrte).
 *
 * Gemessen 24.07.2026: der dafuer naheliegende DOM-Text
 * (`[data-qa-id="pine-script-title-button"]`) traegt bei einer Session, die
 * in diesem Tab noch NIE gespeichert/geoeffnet wurde, den lokalisierten
 * Platzhalter "Unbenanntes Skript" -- ein Textvergleich darauf waere derselbe
 * Fehler wie ein lokalisierter Selektor (nie ueber lokalisierten Text als
 * Anker). `editor.setValue()` (also `pine_new`/`pine_set_source`) aendert
 * diesen Zustand NICHT.
 *
 * Stattdessen wird der interne Redux-State ueber React-Fiber gelesen
 * (Technik analog `pine_find_monaco.js`): die PineFacade-Instanz haengt als
 * `facade`-Prop an einem Vorfahren des Titel-Buttons,
 * `facade._editorStore._reduxState.getState().script` traegt den
 * Bindungszeiger.
 *
 * **Korrigiertes Merkmal (live gemessen 25.07.2026):** bis dahin
 * galt `created !== ""` als Bindung. Das ist ZU SCHMAL und hat denselben
 * Datenverlustpfad wieder geoeffnet -- reproduziert, nicht
 * hergeleitet: nach TradingViews Menuepunkt "Kopie erstellen" ist die
 * Session nachweislich an das neu angelegte Cloud-Skript gebunden
 * (`scriptIdPart: "USER;abcdef..."`, `scriptName` gesetzt, Speichern-Knopf
 * auf "gespeichert"), aber `created` bleibt LEER -- und zwar dauerhaft, bis
 * zum naechsten Speichern (ueber mehrere Minuten und mehrere Prozesse
 * nachgelesen -- anders als ein Hydration-Race, das sich binnen Millisekunden
 * von selbst aufloest, bleibt dieser Zustand dauerhaft). Ein
 * `pine_save` mit abweichendem Zielnamen nahm daraufhin den ungebundenen
 * Zweig, drueckte Ctrl+S, schrieb live in das gebundene Skript und meldete
 * `ok:false`/`saved_without_naming_dialog` -- exakt der Datenverlust-Befund,
 * den diese Bindungspruefung schliessen sollte.
 *
 * Unterscheidendes Merkmal ist `scriptIdPart` (die Cloud-ID des gebundenen
 * Skripts), gegen eine tatsaechlich ungebundene Session gemessen (Zustand
 * nach dem Loeschen des gebundenen Skripts, TradingView setzt den Zeiger
 * dabei zurueck):
 *
 *   gebunden ueber "Kopie erstellen": created "",  scriptIdPart "USER;abcd..."
 *   echt ungebunden:                  created "",  scriptIdPart FEHLT ganz
 *
 * Beide Merkmale werden ODER-verknuepft ausgewertet -- bewusst konservativ:
 * ein falsches `bound:true` verhindert nur einen Tastendruck (`pine_save`
 * meldet dann `bound_to_different_script`), ein falsches `bound:false`
 * FUEHRT ihn aus. Die unsichere Richtung ist immer die teurere.
 *
 * Live verifiziert (24.07.2026): unmittelbar nach `pine_new` und nach
 * `pine_set_source` bleibt der Bindungszeiger unveraendert -- beide aendern
 * nur den sichtbaren Text.
 */
(() => {
  try {
    const titleBtn = document.querySelector('[data-qa-id="pine-script-title-button"]');
    if (!titleBtn) {
      return { ok: false, reason: "title_button_not_found" };
    }
    const fiberKey = Object.keys(titleBtn).find((k) => k.indexOf("__reactFiber$") === 0);
    if (!fiberKey) {
      return { ok: false, reason: "fiber_not_found" };
    }
    let current = titleBtn[fiberKey];
    let facade = null;
    for (let d = 0; d < 30 && current; d++) {
      if (current.memoizedProps?.facade) {
        facade = current.memoizedProps.facade;
        break;
      }
      current = current.return;
    }
    if (!facade?._editorStore?._reduxState) {
      return { ok: false, reason: "facade_not_found" };
    }
    const script = facade._editorStore._reduxState.getState().script;
    if (!script) {
      return { ok: false, reason: "script_state_not_found" };
    }
    // `scriptIdPart` als fuehrendes Merkmal, `created`
    // nur noch zusaetzlich -- s. Kopfkommentar fuer die Messung.
    const scriptId = script.scriptIdPart || "";
    return {
      ok: true,
      bound: scriptId !== "" || script.created !== "",
      script_id: scriptId || null,
      script_name: script.scriptName || null,
      script_title: script.scriptTitle || null,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
