/*
 * Speichert den aktuellen Chart-Zustand in das Layout, an das die Sitzung
 * gerade gebunden ist (`layout_save`) -- ueber die interne API
 * `TradingViewApi._saveChartService.saveExistentChart(preHook, onSuccess,
 * onError)`, direkt aufgerufen wie `_saveChartService.createEmptyChart()` --
 * kein synthetischer Klick noetig.
 *
 * Gemessen (24.07.2026, Quelltext-Introspektion der minifizierten Methoden):
 * `saveExistentChart` reicht ihre drei Argumente an `_doSave` durch, das
 * intern `_chartSaver.saveChartSilently(successWrapper, errorWrapper,
 * {autoSave:false, changes})` aufruft. Die beiden Callbacks feuern
 * GEGENSEITIG AUSSCHLIESSEND genau einmal: bei Erfolg `onSuccess({uid, data})`
 * mit der gespeicherten Cloud-UID; bei Fehler `onError()` OHNE Fehlerdetails
 * (die durchgereichte `_doSave`-Kapselung verwirft das Fehlerobjekt). Der
 * eigentliche Wirkungsnachweis laeuft deshalb NICHT allein ueber dieses
 * Promise, sondern zusaetzlich ueber `layout_list` nach dem Aufruf
 * (Verifikations-Muster, s. `tools/layout_manage.py::layout_save`).
 *
 * Timeout als Sicherheitsnetz (15s, grosszuegig wie `layout_switch`s
 * 30s-Serverfenster), falls TradingView keinen der beiden Callbacks feuert.
 */
(() => new Promise((resolve) => {
    try {
      const api = window.TradingViewApi;
      const scs = api?._saveChartService;
      if (!scs || typeof scs.saveExistentChart !== "function") {
        resolve({ ok: false, error: "_saveChartService.saveExistentChart nicht verfuegbar" });
        return;
      }
      let settled = false;
      function finish(result) {
        if (settled) {
          return;
        }
        settled = true;
        resolve(result);
      }
      scs.saveExistentChart(
        undefined,
        (result) => {
          // onSuccess feuert laut Kopfkommentar immer mit {uid, data} --
          // result ist hier nachweislich nur Objekt oder undefined.
          finish({ ok: true, uid: result?.uid });
        },
        () => {
          finish({ ok: false, error: "save_reported_failure" });
        }
      );
      setTimeout(() => {
        finish({ ok: false, error: "timeout" });
      }, 15000);
    } catch (error) {
      resolve({ ok: false, error: String(error) });
    }
  }))();
