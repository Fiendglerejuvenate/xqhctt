// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die Bildschirmkoordinaten (`getBoundingClientRect()`) von
 * `[data-name="set-alert-button"]` -- der Knopf öffnet den "Alarm
 * erstellen"-Dialog NUR bei echtem CDP-Mausklick (gemessen: ein
 * synthetisches `.click()` blieb wirkungslos, ohne Fehler zu melden).
 * Der Aufrufer klickt die Mitte des gelieferten Rechtecks per
 * `cdp.keyboard.click_at`.
 */
(() => {
  try {
    const btn = document.querySelector('[data-name="set-alert-button"]');
    if (!btn) {
      return { ok: false, reason: "button_not_found" };
    }
    const rect = btn.getBoundingClientRect();
    return { ok: true, rect: { left: rect.left, top: rect.top, width: rect.width, height: rect.height } };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
