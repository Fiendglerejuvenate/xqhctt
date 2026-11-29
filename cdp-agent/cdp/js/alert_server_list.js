// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die Alarm-Kennungen, die der SERVER führt -- über die interne API
 * `pricealerts.tradingview.com/list_alerts`, per In-Page-`fetch()` IM
 * Browser-Tab (echte Session-Cookies, `credentials:"include"`; gleiche
 * Begründung wie `pine_scripts_list.js`).
 *
 * Grund: die Alarm-Collection des Panels kann veralten. Gemessen 24.09.2026:
 * das Panel führte drei Alarme, der Server keinen; erst ein Neuladen der
 * Seite glich es an. Wer Anlegen/Löschen nur am Panel prüft, meldet dann
 * Fehlschläge für Alarme, die es nicht mehr gibt.
 *
 * Antwortform gemessen 24.09.2026: `{"s":"ok","r":[{alert_id, ...}, ...]}`.
 */
(() => fetch("https://pricealerts.tradingview.com/list_alerts", {
    credentials: "include",
  })
    .then((r) => r.json())
    .then((data) => {
      if (data?.s !== "ok" || !Array.isArray(data.r)) {
        return { ok: false, reason: "unexpected_response" };
      }
      return { ok: true, alert_ids: data.r.map((a) => a.alert_id) };
    })
    .catch((e) => ({ ok: false, reason: "fetch_failed", error: String(e) })))();
