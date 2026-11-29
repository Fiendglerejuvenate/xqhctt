// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die aktuelle Trefferliste des GEOEFFNETEN Indikator-Dialogs.
 * Parameterlos -- wird vom Stabilitaets-Poller
 * (`tools/indicator_dialog.py`) wiederholt aufgerufen, waehrend
 * `indicator_dialog_type_query.js` nur einmal tippt.
 *
 * Jede Zeile traegt `data-role="list-item"` plus `data-id`/`data-title` --
 * beides lokalisierungsunabhaengig (anders als die Abschnitts-Ueberschriften
 * "Meine Scripts"/"Editors' Picks" im Dialog, die de_DE-Text sind und
 * deshalb hier bewusst NICHT gelesen werden). `data-id` traegt das
 * Praefix, aus dem sich die Herkunft ableiten laesst (STD;=eingebaut,
 * PUB;=Community, USER;=eigenes Skript) -- die Zuordnung passiert in Python
 * (`indicator_dialog.classify_source`), nicht hier.
 *
 * `ok:false` bedeutet: der Dialog ist (mittlerweile) nicht offen -- kein
 * Fehler, sondern das Signal an den Aufrufer, dass geschlossen wurde.
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="indicators-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const rows = dialog.querySelectorAll('[data-role="list-item"]');
    const items = [];
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      items.push({
        id: row.getAttribute("data-id"),
        title: row.getAttribute("data-title"),
      });
    }
    return { ok: true, count: items.length, items: items };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
