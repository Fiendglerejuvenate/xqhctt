/*
 * Liest, OHNE zu speichern, an welches Cloud-Layout der aktuelle Chart
 * gebunden ist (`layout_save`) -- MUSS vor jedem Speicherversuch
 * ausgewertet werden, analog zu `pine_editor_binding_state.js`:
 * die Pruefung, ob ein angegebener Ziel-Slug zum tatsaechlich geladenen
 * Layout passt, muss VOR dem auslösenden Schritt feststehen.
 *
 * Gemessen (24.07.2026): `TradingViewApi._saveChartService._chartWidgetCollection
 * .metaInfo` traegt vier reine Getter -- `id.value()` (numerische Cloud-ID,
 * deckt sich mit `layout_list`s `id`), `uid.value()` (URL-Slug, deckt sich
 * mit `layout_list`s `url` -- z. B. "aBcDeFgH"), `name.value()` (Layoutname).
 * `_saveChartService.hasChanges()` liefert zusaetzlich, ob der Chart seit dem
 * letzten Speichern ungesicherte Aenderungen traegt -- reine Diagnose, keine
 * Bedingung fuers Speichern. Reiner Lesezugriff, kein DOM-Scraping, klickt
 * und tippt nichts.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    const scs = api?._saveChartService;
    const meta = scs?._chartWidgetCollection?.metaInfo;
    if (!meta) {
      return { ok: false, reason: "save_chart_service_meta_not_found" };
    }
    return {
      ok: true,
      layout_id: meta.id ? meta.id.value() : null,
      slug: meta.uid ? meta.uid.value() : null,
      name: meta.name ? meta.name.value() : null,
      has_changes: typeof scs.hasChanges === "function" ? scs.hasChanges() : null,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
