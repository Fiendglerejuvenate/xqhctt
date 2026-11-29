// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Klickt eine Ergebniszeile im GEOEFFNETEN Indikator-Dialog per `data-id` --
 * fuegt eingebaute Studien UND Community-Skripte hinzu.
 * Letztere lehnt `chart.createStudy()` nachweislich ab (gemessen
 * 22.07.2026: die Promise verwirft mit "unexpected study id" fuer jede
 * `PUB;...`-ID) -- der Dialog-Klick ist deshalb der einzige Weg, der beide
 * Kategorien abdeckt (`indicator_add`). `chart_manage_indicator` bleibt der
 * schnellere, dialogfreie Weg fuer eingebaute Studien per vollem Namen.
 *
 * Der Vergleich laeuft ueber `getAttribute('data-id') === __STUDY_ID__`
 * statt ueber einen dynamisch gebauten CSS-Attribut-Selektor -- eine
 * Study-ID kann Zeichen enthalten (z. B. ';'), die einen Selektor-String
 * unnoetig verkomplizieren wuerden.
 *
 * __STUDY_ID__ ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="indicators-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const rows = dialog.querySelectorAll('[data-role="list-item"]');
    let target = null;
    for (let i = 0; i < rows.length; i++) {
      if (rows[i].getAttribute("data-id") === __STUDY_ID__) {
        target = rows[i];
        break;
      }
    }
    if (!target) {
      return { ok: false, reason: "row_not_found" };
    }
    target.click();
    return { ok: true };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
