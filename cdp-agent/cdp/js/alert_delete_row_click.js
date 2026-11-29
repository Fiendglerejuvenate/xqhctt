/*
 * Klickt den Lösch-Knopf (`[data-name="alert-delete-button"]`) EINER Zeile
 * im geöffneten Alarm-Panel -- gefunden über die `alertId`, nicht über den
 * Anzeigetext. Zeilen tragen keine `alertId` als DOM-Attribut, aber der
 * React-Fiber jedes Zeilen-Wrappers führt in seiner `.return`-Kette zu einem
 * Vorfahren-Knoten mit `memoizedProps.state.id` -- demselben Rohmodell-Feld,
 * das auch die Fiber-Collection liefert. Dieser Baustein läuft die Kette
 * deshalb Knoten für Knoten hoch und nimmt den ERSTEN Treffer, statt auf
 * eine feste Tiefe zu springen: die Tiefe hängt am internen Aufbau der
 * Zeilenkomponente und würde bei jedem Umbau der Zeilenstruktur verrutschen,
 * ohne dass ein fester Sprung das bemerken würde.
 *
 * Klickt NUR bei GENAU EINER Fund-Zeile -- bei 0 oder >1 Treffern wird
 * nichts angeklickt. 0 Treffer heißt: der Alarm existiert (die Collection
 * kennt ihn), aber keine aktuell gerenderte Zeile trägt seine `id` --
 * z. B. eine Zeile außerhalb des aktuell gerenderten Fensters einer langen
 * Liste. >1 Treffer wäre eine doppelte DOM-Zeile mit identischer `id` --
 * ein struktureller Rendering-Defekt, kein Alltagsfall, aber auch dann wird
 * nicht geraten. `match_count` steht immer im Ergebnis, damit der Aufrufer
 * beide Fälle unterscheiden kann.
 *
 * __ALERT_ID__ ist bereits durch `cdp.sanitize.require_finite()` gelaufen
 * und als reines Zahlenliteral eingesetzt (kein String-Quoting nötig).
 */
(() => {
  try {
    const targetId = __ALERT_ID__;
    const rows = Array.from(document.querySelectorAll('[data-name="alert-item-description"]'))
      .map((desc) => desc.parentElement)
      .filter(Boolean);

    function findRowId(rowEl) {
      const fiberKey = Object.keys(rowEl).find((k) => k.indexOf("__reactFiber$") === 0);
      if (!fiberKey) return undefined;
      let current = rowEl[fiberKey];
      for (let d = 0; d < 25 && current; d++) {
        const props = current.memoizedProps;
        if (typeof props?.state === "object" && props.state !== null && props.state.id !== undefined) {
          return props.state.id;
        }
        current = current.return;
      }
      return undefined;
    }

    const matches = rows.filter((row) => findRowId(row) === targetId);
    if (matches.length !== 1) {
      return { ok: false, reason: "row_not_unique", match_count: matches.length };
    }
    const row = matches[0];
    const delBtn = row.querySelector('[data-name="alert-delete-button"]');
    if (!delBtn) {
      return { ok: false, reason: "delete_button_not_found", match_count: matches.length };
    }
    delBtn.click();
    return { ok: true, match_count: matches.length };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
