// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schaltet Mail- und App-Push-Benachrichtigung im geöffneten
 * Benachrichtigungs-Unterdialog (`[data-qa-id="alerts-notifications-edit-
 * dialog"]`) aktiv AUS -- `send-email` und `notify-on-app` sind im
 * Alarm-Dialog von Haus aus eingeschaltet (mehrfach gemessene Grundlage),
 * können aber je nach vorheriger Sitzung auch bereits aus sein (gemessen
 * 28.07.2026: in einer laufenden Sitzung waren beide schon aus). Prüft
 * deshalb je Schalter den IST-Zustand (`input.checked`) und klickt das
 * zugehörige `<label>` NUR, wenn er gerade an ist -- ein blinder Klick
 * würde einen bereits ausgeschalteten Schalter wieder einschalten.
 * `webhook` bleibt unangetastet (von Haus aus aus, nicht Teil dieses
 * Werkzeugs).
 */
(() => {
  try {
    const container = document.querySelector('[data-qa-id="alerts-notifications-edit-dialog"]');
    if (!container) {
      return { ok: false, reason: "subdialog_not_open" };
    }
    const names = ["send-email", "notify-on-app"];
    const before = {};
    const flipped = [];
    for (const name of names) {
      const label = container.querySelector(`label[data-qa-id="${name}"]`);
      if (!label) {
        return { ok: false, reason: "toggle_not_found", detail: name };
      }
      const input = label.querySelector("input");
      const wasChecked = !!input?.checked;
      before[name] = wasChecked;
      if (wasChecked) {
        label.click();
        flipped.push(name);
      }
    }
    return { ok: true, before: before, flipped: flipped };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
