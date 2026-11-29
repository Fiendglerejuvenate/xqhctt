// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Misst das Quellcode-Icon (`{}`) EINER Legendenzeile
 * (`pine_chart_source`) -- reine Messung, kein Klick. Die Bewertung faellt
 * bewusst NICHT hier, sondern im Python-Aufrufer: dort ist sie gegen
 * gespeicherte Antworten testbar (gleiches Prinzip wie
 * `layout_menu_items.js`).
 *
 * `__ENTITY_ID__` ist bereits durch `cdp.sanitize.safe_string()` gelaufen.
 *
 * **Warum `data-entity-id` und nicht Text oder Bildschirmlage:** Die
 * Legendenzeile traegt die Entity-ID der Studie, dieselbe, die
 * `tv_chart_get_state` liefert (gemessen 22.08.2026:
 * `[data-qa-id="legend-source-item"][data-entity-id="WSag5V"]`). Der
 * Anzeigetext ist der lokalisierte Kurzname, und ein Nachbar der Zeile ist
 * "Entfernen" -- 28 px daneben. Ueber die Lage zu zielen loescht frueher
 * oder spaeter den Indikator des Nutzers.
 *
 * **Drei unabhaengige Messungen, die der Aufrufer alle drei fordert:**
 *   1. die Zeile ueber `data-entity-id`,
 *   2. das Icon ueber `data-qa-id="legend-pine-action"` INNERHALB der Zeile,
 *      dazu sein SVG-Vektorpfad (der Aufrufer vergleicht dessen Signatur),
 *   3. die Trefferprobe: `document.elementFromPoint()` auf dem Mittelpunkt
 *      muss ueber wenige Ebenen wieder genau auf dieses Icon UND diese Zeile
 *      fuehren.
 *
 * **Ohne Hover ist das Icon nicht treffbar** (gemessen 22.08.2026):
 * `pointer-events: none`, `opacity: 0` -- `elementFromPoint()` liefert dann
 * die darunterliegende `pane-top-canvas`. Erst wenn die Maus ueber der Zeile
 * steht, schaltet TradingView die Knoepfe scharf. Der Titel der Zeile ist
 * auch ohne Hover treffbar; deshalb kommt sein Mittelpunkt (`title_x`,
 * `title_y`) mit -- dorthin faehrt der Aufrufer zuerst.
 *
 * **Fehlt das Quellcode-Icon,** ist es NICHT aus dem DOM verschwunden: bei
 * eingebauten Studien (Volume) und bei geschuetzt veroeffentlichten Skripten
 * traegt es eine zusaetzliche Klasse und misst 0x0 (gemessen). Deshalb
 * entscheidet die GEMESSENE Groesse, nicht der Klassenname -- die Klassen
 * sind rotierende Build-Hashes.
 *
 * `pine_id` kommt aus `metaInfo().scriptIdPart` derselben Studie
 * (z. B. `PUB;deadbeef...`) -- der Aufrufer prueft damit NACH dem Klick, ob
 * die Editor-Session tatsaechlich an dieses Skript gebunden ist, statt dem
 * Klick zu glauben.
 */
(() => {
  const rect_of = (el) => {
    const r = el.getBoundingClientRect();
    return { x: r.x, y: r.y, w: r.width, h: r.height };
  };
  try {
    const wanted = __ENTITY_ID__;
    const rows = document.querySelectorAll('[data-qa-id="legend-source-item"]');
    const entity_ids = [];
    let row = null;
    for (let i = 0; i < rows.length; i++) {
      const id = rows[i].getAttribute("data-entity-id");
      entity_ids.push(id);
      if (id === wanted) {
        row = rows[i];
      }
    }
    if (!row) {
      return { ok: true, found: false, row_count: rows.length, entity_ids: entity_ids };
    }

    // Der Titel ist auch ohne Hover treffbar -- der Anfahrpunkt fuer die Maus.
    const title = row.querySelector('[data-qa-id~="legend-source-title"]');
    const title_rect = title ? rect_of(title) : null;

    const button = row.querySelector('[data-qa-id="legend-pine-action"]');
    if (!button) {
      return {
        ok: true,
        found: true,
        row_count: rows.length,
        entity_ids: entity_ids,
        title_rect: title_rect,
        button_present: false,
      };
    }

    const paths = [];
    button.querySelectorAll("svg path").forEach((p) => {
      paths.push(p.getAttribute("d") || "");
    });
    const r = rect_of(button);
    const click_x = r.x + r.w / 2;
    const click_y = r.y + r.h / 2;

    // Trefferprobe nur, wenn ueberhaupt eine Flaeche da ist -- auf 0x0
    // liefert elementFromPoint() den Knoten am Nullpunkt und damit Unsinn.
    let hit_qa_id = null;
    let hit_entity_id = null;
    if (r.w > 0 && r.h > 0) {
      let node = document.elementFromPoint(click_x, click_y);
      for (let d = 0; d < 8 && node; d++) {
        if (node.getAttribute) {
          if (!hit_qa_id && node.getAttribute("data-qa-id")) {
            hit_qa_id = node.getAttribute("data-qa-id");
          }
          if (node.getAttribute("data-entity-id")) {
            hit_entity_id = node.getAttribute("data-entity-id");
            break;
          }
        }
        node = node.parentElement;
      }
    }

    // Die Nachbarn derselben Zeile -- damit der Aufrufer belegen kann, dass
    // der Klickpunkt in KEINEM anderen Knopf liegt (der Papierkorb sitzt
    // 28 px daneben).
    const neighbours = [];
    row.querySelectorAll('[class*="button-"]').forEach((other) => {
      if (other === button) {
        return;
      }
      const nr = rect_of(other);
      if (nr.w > 0 && nr.h > 0) {
        neighbours.push({ qa_id: other.getAttribute("data-qa-id"), x: nr.x, y: nr.y, w: nr.w, h: nr.h });
      }
    });

    // Pine-ID derselben Studie -- Nachweisgrundlage fuer "der Editor zeigt
    // wirklich DIESES Skript".
    let pine_id = null;
    let indicator_name = null;
    try {
      const api = window.TradingViewApi;
      const sources = api.activeChart()._chartWidget.model().model().dataSources();
      for (let i = 0; i < sources.length; i++) {
        const src = sources[i];
        let sid = null;
        try {
          sid = src.id ? src.id() : null;
        } catch {}
        if (sid !== wanted) {
          continue;
        }
        try {
          const mi = src.metaInfo();
          pine_id = mi.scriptIdPart || null;
          indicator_name = mi.description || mi.shortDescription || null;
        } catch {}
        break;
      }
    } catch {}

    return {
      ok: true,
      found: true,
      row_count: rows.length,
      entity_ids: entity_ids,
      title_rect: title_rect,
      button_present: true,
      icon_path: paths.join("|"),
      rect: r,
      click_x: click_x,
      click_y: click_y,
      hit_qa_id: hit_qa_id,
      hit_entity_id: hit_entity_id,
      neighbours: neighbours,
      pine_id: pine_id,
      indicator_name: indicator_name,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
