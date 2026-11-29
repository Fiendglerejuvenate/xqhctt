// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Stellt sicher, dass im bereits geöffneten Alarm-Panel ein bestimmter
 * Reiter aktiv ist -- sprachunabhängig über die stabile Element-`id`, NIE
 * über den lokalisierten Anzeigetext ("Alarme"/"Protokoll").
 *
 * Gemessen 30.07.2026: `[data-qa-id="alerts-widget-header-tabs"] button
 * [role="tab"]` trägt zwei Reiter mit den `id`-Werten `list` (Alarmliste,
 * Position 0) und `log` (Protokoll, Position 1); der jeweils aktive trägt
 * `aria-selected="true"` und zusätzlich `aria-controls=
 * "id_alert-widget-tabs-slots_tabpanel_<id>"`. Die `id` ist der Anker, die
 * Position nur der Rückfallweg -- eine vertauschte Reihenfolge würde sonst
 * unbemerkt den falschen Reiter klicken.
 *
 * Der Reiter "Protokoll" wird automatisch aktiv, sobald ein Alarm auslöst,
 * und dieser Zustand überlebt sowohl `Browser.close` als auch einen neuen
 * `ensure_ready` -- ein Konto mit einem kürzlich ausgelösten Alarm öffnet
 * das Panel deshalb u. U. direkt auf "Protokoll". Ohne die passende
 * Vorbedingung liefert die React-Fiber-Collection der jeweils anderen Seite
 * nichts.
 *
 * `previous_tab_id` nennt den Reiter, der VOR dem Klick aktiv war -- damit
 * ein Aufrufer, der den Reiter nur zum Lesen wechselt, den Ausgangszustand
 * danach wiederherstellen kann.
 *
 * Klickt NUR, wenn der Zielreiter nicht schon aktiv ist (IST-Zustand-Prüfung
 * vor dem Klick) -- ein Klick auf den bereits aktiven Reiter ist unnötig und
 * im Zweifel schädlich. Der Klick-Effekt (aria-selected-Wechsel) ist gemessen
 * synchron (drei Läufe, 0.004s-0.016s bis zum nächsten Lesezugriff, kein
 * Polling nötig) -- die Funktion liest deshalb direkt im selben Aufruf
 * zurück, ob der Klick griff.
 *
 * __TAB_ID__ ist ein bereits sanitisiertes JS-String-Literal.
 * __FALLBACK_INDEX__ ist eine bereits geprüfte Ganzzahl.
 */
(() => {
  try {
    const container = document.querySelector('[data-qa-id="alerts-widget-header-tabs"]');
    if (!container) {
      return { ok: false, reason: "tabs_not_found" };
    }
    const tabs = container.querySelectorAll('button[role="tab"]');
    if (tabs.length < 1) {
      return { ok: false, reason: "tabs_empty" };
    }

    let previousTabId = null;
    for (let i = 0; i < tabs.length; i++) {
      if (tabs[i].getAttribute("aria-selected") === "true") {
        previousTabId = tabs[i].id || null;
        break;
      }
    }

    let target = null;
    for (let i = 0; i < tabs.length; i++) {
      if (tabs[i].id === __TAB_ID__) {
        target = tabs[i];
        break;
      }
    }
    if (!target && tabs.length > __FALLBACK_INDEX__) {
      target = tabs[__FALLBACK_INDEX__];
    }
    if (!target) {
      return { ok: false, reason: "tab_not_found", previous_tab_id: previousTabId };
    }

    const wasActive = target.getAttribute("aria-selected") === "true";
    if (!wasActive) {
      target.click();
    }
    const nowActive = target.getAttribute("aria-selected") === "true";
    return {
      ok: true,
      previous_tab_id: previousTabId,
      was_active: wasActive,
      now_active: nowActive,
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
