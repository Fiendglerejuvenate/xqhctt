// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
/*
 * Findet den Menuepunkt "Neu erstellen" im geoeffneten Skript-Titelmenue --
 * ausschliesslich ueber `aria-haspopup="menu"`. Der Eintrag traegt weder
 * `data-name` noch `data-qa-id` noch `aria-keyshortcuts` (gemessen); unter
 * den Eintraegen des Titelmenues ist er der EINZIGE mit `aria-haspopup`,
 * das macht dieses Attribut zu einem lokalisierungsunabhaengigen Anker.
 *
 * Liefert nur die Bildschirmkoordinaten (fuer einen echten Mausklick) und
 * den `aria-controls`-Wert, ueber den sich das zugehoerige Untermenue
 * gezielt finden laesst -- die ID selbst ist React-generiert und wechselt
 * bei jedem Neu-Mount, deshalb wird sie hier zur Laufzeit gelesen statt
 * fest verdrahtet.
 *
 * Das Untermenue oeffnet sich gemessen NUR bei echtem Mauskontakt (ein
 * reales `mouseMoved`-Event auf diese Koordinaten) -- ein synthetisches
 * `.click()` aendert `aria-expanded` nachweislich NICHT.
 */
(() => {
  try {
    const trigger = document.querySelector('[role="menuitem"][aria-haspopup="menu"]');
    if (!trigger) {
      return { ok: false, reason: "trigger_not_found" };
    }
    const rect = trigger.getBoundingClientRect();
    return {
      ok: true,
      x: rect.x + rect.width / 2,
      y: rect.y + rect.height / 2,
      aria_controls: trigger.getAttribute("aria-controls"),
    };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
