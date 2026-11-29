// 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Liefert die Bildschirm-Koordinaten der Mitte des lebendigen Editor-
 * Containers (`pine_save`) -- gebraucht, um vor Ctrl+S per
 * echtem CDP-Mausklick (`Input.dispatchMouseEvent`) in den Editor zu
 * fokussieren. Gemessen 23.07.2026: `Ctrl+S` ohne vorherigen Fokus-Klick in
 * den Editor OEFFNET den Namensdialog NICHT -- TradingView scoped den
 * Shortcut auf den fokussierten Editor, ein reiner `editor.focus()`-Aufruf
 * wurde nicht gemessen/verwendet, der reale Mausklick schon (belegt).
 */
(() => {
  try {
    const containers = document.querySelectorAll(".monaco-editor.pine-editor-monaco");
    for (let i = 0; i < containers.length; i++) {
      if (!containers[i].isConnected) continue;
      const rect = containers[i].getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        return { ok: true, x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
      }
    }
    return { ok: false, reason: "editor_not_found" };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
