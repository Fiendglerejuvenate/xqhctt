// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die vollständige Alarmliste des Kontos (`tv_alert_list_definitions`) -- über die
 * React-Fiber-Collection des Alarm-Panels, NICHT über den gerenderten DOM.
 *
 * GEMESSEN: `window.TradingViewApi._alerts`/`._alertService` lösen dauerhaft
 * zu `null` auf -- kein Objektweg über die öffentliche API. Ein Kopfleisten-
 * Knopf des Alarm-Panels traegt den Fiber stattdessen: `[data-name=
 * "alerts-settings-button"]`, ersatzweise `[data-name="alert-sort-button"]`
 * oder `[data-name="set-alert-button"]`. BEWUSST KEIN Zeilen-Anker -- ein
 * Zeilen-Element existiert bei einem Konto ohne Alarme gar nicht im DOM, die
 * drei Kopf-Anker tragen den Leer-Fall mit.
 *
 * Von dort führt die `.return`-Kette des `__reactFiber$`-Schlüssels (Tiefe 12
 * gemessen an `alerts-settings-button`) zu einem Knoten mit `memoizedProps.
 * value.viewModel`. `_alertsCollection` haengt NICHT direkt an diesem
 * `viewModel`, sondern liegt eine Ebene tiefer (`viewModel.manage.collection.
 * _alertsCollection`, gemessen) -- statt den festen Pfad zu verdrahten (der
 * bei den beiden Ersatz-Ankern anders liegen koennte), sucht dieser Baustein
 * `_alertsCollection` breadth-first unter `viewModel`, begrenzt auf wenige
 * Ebenen.
 *
 * Deren `_alerts` ist KEIN Array, sondern eine `Map` -- Form pruefen, nicht
 * `Array.isArray` annehmen: `Array.from(x.values())` ist der gemessene,
 * tragende Weg.
 *
 * Jeder Eintrag traegt das Rohmodell inkl. Bedingung: `conditions[0].type`
 * ("cross"/"less"/"greater"/weitere, z. B. "alert_cond" bei einem Pine-
 * Alarm) und `conditions[0].series[1]`, das bei einem Preisalarm
 * `{type:"value", value:<Zahl>}` traegt -- bei anderen Bedingungen (z. B.
 * eine Trendlinie als `line`-Serie, ein Pine-Plot als `study`-Serie) fehlt
 * dieser Eintrag, `threshold` bleibt dann `null`. Es wird NICHTS aus einem
 * Anzeigestring zurueckgerechnet.
 */
(() => {
  try {
    const anchorSelectors = [
      '[data-name="alerts-settings-button"]',
      '[data-name="alert-sort-button"]',
      '[data-name="set-alert-button"]',
    ];
    let anchor = null;
    for (const selector of anchorSelectors) {
      anchor = document.querySelector(selector);
      if (anchor) break;
    }
    if (!anchor) {
      return { ok: false, reason: "anchor_not_found" };
    }

    const fiberKey = Object.keys(anchor).find((k) => k.indexOf("__reactFiber$") === 0);
    if (!fiberKey) {
      return { ok: false, reason: "fiber_not_found" };
    }

    let current = anchor[fiberKey];
    let viewModel = null;
    for (let d = 0; d < 20 && current; d++) {
      const props = current.memoizedProps;
      if (props?.value?.viewModel) {
        viewModel = props.value.viewModel;
        break;
      }
      current = current.return;
    }
    if (!viewModel) {
      return { ok: false, reason: "viewmodel_not_found" };
    }

    // `_alertsCollection` liegt nicht direkt an `viewModel` (gemessen:
    // `viewModel.manage.collection._alertsCollection`) -- Breadth-First-Suche
    // statt festem Pfad, begrenzt auf wenige Ebenen und eine Knotenobergrenze.
    function findAlertsCollection(root) {
      const visited = new Set();
      const queue = [{ obj: root, depth: 0 }];
      const maxDepth = 6;
      let visitedCount = 0;
      while (queue.length && visitedCount < 500) {
        const { obj, depth } = queue.shift();
        if (!obj || typeof obj !== "object") continue;
        if (visited.has(obj)) continue;
        visited.add(obj);
        visitedCount++;
        if (Object.hasOwn(obj, "_alertsCollection")) {
          return obj._alertsCollection;
        }
        if (depth >= maxDepth) continue;
        let keys;
        try {
          keys = Object.keys(obj);
        } catch {
          continue;
        }
        for (const k of keys) {
          let val;
          try {
            val = obj[k];
          } catch {
            continue;
          }
          if (val && typeof val === "object") {
            queue.push({ obj: val, depth: depth + 1 });
          }
        }
      }
      return null;
    }

    const collection = findAlertsCollection(viewModel);
    if (!collection) {
      return { ok: false, reason: "collection_not_found" };
    }

    const raw = collection._alerts;
    let entries = null;
    if (Array.isArray(raw)) {
      entries = raw;
    } else if (raw && Array.isArray(raw._alerts)) {
      entries = raw._alerts;
    } else if (raw && typeof raw.values === "function") {
      entries = Array.from(raw.values());
    } else if (raw && typeof raw === "object") {
      entries = Object.values(raw);
    }
    if (!entries) {
      return { ok: false, reason: "alerts_form_unknown" };
    }

    const alerts = entries.map((entry) => {
      const conditions = Array.isArray(entry.conditions) ? entry.conditions : [];
      const firstCondition = conditions[0] || null;
      const series = firstCondition && Array.isArray(firstCondition.series) ? firstCondition.series : [];
      const valueSeries = series[1] || null;
      const threshold =
        valueSeries && valueSeries.type === "value" && typeof valueSeries.value === "number"
          ? valueSeries.value
          : null;
      return {
        alertId: entry.alertId != null ? entry.alertId : null,
        symbol: entry.symbol?.symbol ? entry.symbol.symbol : null,
        resolution: entry.resolution != null ? entry.resolution : null,
        type: entry.type != null ? entry.type : null,
        active: !!entry.active,
        lastStopReason: entry.lastStopReason != null ? entry.lastStopReason : null,
        name: entry.name != null ? entry.name : null,
        message: entry.message != null ? entry.message : null,
        conditionType: firstCondition ? firstCondition.type : null,
        threshold: threshold,
        email: !!entry.email,
        mobilePush: !!entry.mobilePush,
        popup: !!entry.popup,
        webhook: !!entry.webhook,
      };
    });

    return { ok: true, alerts: alerts };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
