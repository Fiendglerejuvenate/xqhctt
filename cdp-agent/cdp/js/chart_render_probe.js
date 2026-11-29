// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Schnappschuss fuer wait_for_chart_render() -- strenger als
 * chart_ready_probe.js: zusaetzlich zu Symbol/Aufloesung eine Canvas-Signatur,
 * damit Screenshots nicht einen alten Frame erwischen (Altcode-Begruendung,
 * Issue #144).
 *
 * Canvas-Signatur = Breite x Hoehe des groessten Canvas-Elements plus eine
 * billige Pruefsumme ueber einen 50x50-Pixelausschnitt (jedes 17. Byte der
 * ImageData) -- teuer genug, um einen echten Redraw zu erkennen, billig genug
 * fuer einen 200-ms-Takt. Gemessen (21.07.2026, Brave): getImageData() auf dem
 * lokal gerenderten Chart-Canvas ist nicht "tainted", liefert stabile Werte
 * bei ruhigem Chart.
 *
 * Kein Parameter, keine Sanitisierung noetig. Wirft nie: jede Zwischenstufe
 * liefert ready_api:false statt eine Ausnahme.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ready_api: false };
    }
    const chart = api.activeChart();
    const symbol = chart.symbol();
    const resolution = chart.resolution();

    const canvases = Array.prototype.slice.call(document.querySelectorAll("canvas"));
    if (canvases.length === 0) {
      return { ready_api: true, symbol: symbol || null, resolution: resolution || null, canvas_signature: null };
    }
    const main = canvases.reduce((a, b) => a.width * a.height > b.width * b.height ? a : b);

    let signature = `${main.width}x${main.height}`;
    try {
      const width = Math.min(50, main.width);
      const height = Math.min(50, main.height);
      const ctx = width > 0 && height > 0 ? main.getContext("2d") : null;
      if (ctx) {
        const data = ctx.getImageData(0, 0, width, height).data;
        let sum = 0;
        for (let i = 0; i < data.length; i += 17) {
          sum = (sum + data[i]) % 1000000007;
        }
        signature += `:${sum}`;
      }
    } catch {
      signature += ":unreadable";
    }

    return {
      ready_api: true,
      symbol: symbol || null,
      resolution: resolution || null,
      canvas_signature: signature,
    };
  } catch (error) {
    return { ready_api: false, error: String(error) };
  }
})();
