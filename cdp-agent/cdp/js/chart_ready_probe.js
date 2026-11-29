/*
 * Schnappschuss fuer wait_for_chart_ready().
 *
 * Kein Parameter, keine Sanitisierung noetig -- reiner Lesezugriff. Gemessen
 * (21.07.2026, Brave, de.tradingview.com/chart/): "Spinner weg" wird nicht per
 * DOM-Klasse geprueft (die einzige gefundene ".tv-spinner--shown"-Instanz war
 * der Avatar-Lader, nicht der Chart -- ein DOM-Fund, der in die Irre fuehrt,
 * s. Locale-/DOM-Falle), sondern ueber das interne Chart-Widget-Flag
 * "_inLoadingState" -- naeher an der Datenquelle, sprachunabhaengig.
 *
 * Wirft nie: jede Zwischenstufe (API noch nicht da, Widget noch nicht
 * aufgebaut) liefert ready_api:false statt eine Ausnahme -- der Python-Poller
 * behandelt das als ungueltigen Schnappschuss und pollt weiter.
 */
(() => {
  try {
    const api = window.TradingViewApi;
    if (!api || typeof api.activeChart !== "function") {
      return { ready_api: false };
    }
    const chart = api.activeChart();
    const symbol = chart.symbol();

    const widgetValue = api._activeChartWidgetWV?.value();
    const chartWidget = widgetValue?._chartWidget;
    if (!chartWidget) {
      return { ready_api: false };
    }
    const loading = !!chartWidget._inLoadingState;

    let barCount = null;
    try {
      const bars = chartWidget.model().mainSeries().bars();
      barCount = bars ? bars.size() : null;
    } catch {
      barCount = null;
    }

    return {
      ready_api: true,
      loading: loading,
      symbol: symbol || null,
      bar_count: barCount,
    };
  } catch (error) {
    return { ready_api: false, error: String(error) };
  }
})();
