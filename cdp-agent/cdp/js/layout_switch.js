// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Laedt ein gespeichertes Layout per Name, URL-Slug oder ID (`layout_switch`).
 *
 * Gemessen (22.07.2026): `TradingViewApi.loadChartFromServer(chart)` braucht
 * das VOLLE Objekt aus `getSavedCharts()` (mit `.url`) -- eine blosse
 * numerische ID liefert intern `/chart/undefined/json/` (404), weil der Code
 * `chart.url` erwartet. Deshalb erst in der Liste suchen, dann das gefundene
 * Objekt unveraendert weiterreichen. Bleibt im selben Tab (kein neues Target,
 * anders als `layout_new_and_activate` -- gemessen: `location.href` wechselt nur den Pfad,
 * kein `Target.createTarget`).
 *
 * Direkt `_loadChartService.loadChart(chart, false, true)` statt der duenneren
 * `loadChartFromServer(chart)`-Huelle (die nur `loadChart(chart, false)`
 * aufruft): der dritte Parameter uebergeht TradingViews eigene "Layout vorher
 * speichern?"-Bestaetigung, die sonst erscheint, sobald der Chart nicht
 * gespeicherte Aenderungen traegt (`hasChanges()===true`, z. B. nach einem
 * vorherigen `multichart_set_grid`/`chart_set_symbol` in derselben Sitzung) --
 * gemessen (22.07.2026): OHNE den dritten Parameter blockiert dieser Dialog
 * jede weitere Interaktion (er wartet auf einen echten Klick), was
 * `Runtime.evaluate(awaitPromise)` mit "Promise was collected" scheitern
 * laesst. Mit `n=true` wird konsequent NICHT gespeichert -- deckt sich mit
 * der Projektregel, keinen Save-Weg zu erfinden: dieses Tool speichert
 * nie, es verwirft nicht gespeicherte Aenderungen beim Wechsel, wie es auch
 * ein Nutzerklick auf "Nicht speichern" taete.
 *
 * __IDENTIFIER__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => new Promise((resolve) => {
    const api = window.TradingViewApi;
    if (!api || typeof api.getSavedCharts !== "function" || !api._loadChartService) {
      resolve({ ok: false, error: "TradingViewApi.getSavedCharts/_loadChartService nicht verfuegbar" });
      return;
    }
    try {
      api.getSavedCharts((charts) => {
        const identifier = __IDENTIFIER__;
        const match = (charts || []).find((c) => String(c.id) === identifier || c.url === identifier || c.name === identifier);
        if (!match) {
          resolve({ ok: false, error: "not_found", available_count: (charts || []).length });
          return;
        }
        Promise.resolve(api._loadChartService.loadChart(match, false, true))
          .then(() => {
            resolve({
              ok: true,
              layout: { id: match.id, name: match.name, url: match.url, resolution: match.resolution },
            });
          })
          .catch((error) => {
            resolve({
              ok: false,
              error: String(error),
              layout: { id: match.id, name: match.name, url: match.url },
            });
          });
      });
    } catch (error) {
      resolve({ ok: false, error: String(error) });
    }
  }))();
