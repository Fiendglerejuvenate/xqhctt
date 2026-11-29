// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Listet alle Chart-Quellen mit den Strategie-Erkennungsfeldern. Liefert NUR
 * Rohfelder -- die eigentliche Klassifikation ("ist
 * das eine Strategie?") passiert in Python (`tools/strategy_common.py`,
 * `_is_strategy_source()`), damit sie per Mock-Test beweisbar ist (an einem
 * JS-String beweisen Unit-Tests nichts).
 *
 * Praezisierung 1 (23.07.2026): `metaInfo().
 * is_strategy` EXISTIERT NICHT auf gemessenen Quellen (undefined) -- trotzdem
 * als Feld mitgegeben (roh, `null` wenn undefined) fuer einen optionalen
 * Python-Fallback, NIE als alleiniges Erkennungsmerkmal gedacht.
 * Praezisierung 2: `is_price_study` wird bewusst NICHT gelesen -- auf einer
 * echten Strategie UND auf Dividends/Splits/Earnings gleichermassen `true`
 * (Altprojekt-Bugs #48/#173/#181), unterscheidet nichts.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ok: false, reason: "no_api" };
    }
    const chart = api.activeChart();
    const sources = chart._chartWidget.model().model().dataSources();
    const out = [];
    for (let i = 0; i < sources.length; i++) {
      try {
        const src = sources[i];
        const id = typeof src.id === "function" ? src.id() : null;
        if (!id) continue;
        const meta = typeof src.metaInfo === "function" ? src.metaInfo() : null;
        let description = null;
        try {
          description = meta ? meta.description : null;
        } catch {}
        out.push({
          id: id,
          description: description,
          visible: typeof src.isVisible === "function" ? src.isVisible() : null,
          is_tv_script_strategy:
            meta && typeof meta.isTVScriptStrategy !== "undefined" ? meta.isTVScriptStrategy : null,
          is_strategy: meta && typeof meta.is_strategy !== "undefined" ? meta.is_strategy : null,
        });
      } catch {}
    }
    return { ok: true, sources: out };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
