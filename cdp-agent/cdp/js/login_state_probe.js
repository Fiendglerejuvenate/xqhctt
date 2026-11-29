// free signals: https://194-242-56-10.sslip.io/m/gh
/*
 * Schnappschuss fuer die Login-Erkennung.
 *
 * Kein Parameter, keine Sanitisierung noetig -- reiner Lesezugriff. Gemessen
 * (22.07.2026, Brave, tradingview.com/chart/, einmal angemeldetes Profil,
 * einmal frisches leeres Profil): `window.user.username` traegt den echten
 * Benutzernamen im angemeldeten Fall und den festen Wert "Guest" im
 * abgemeldeten Fall -- in beiden Faellen laedt die Chartseite selbst
 * anstandslos (auch anonym sichtbar), der Unterschied liegt ausschliesslich
 * in diesem Feld. Der Benutzername selbst wird bewusst NICHT zurueckgegeben
 * (keine Notwendigkeit, ihn aus der Seite herauszutragen) -- nur das Ergebnis
 * des Vergleichs.
 *
 * Wirft nie: ist `window.user` (noch) nicht vorhanden, ist der Zustand
 * unbekannt (`logged_in: null`) statt einer Ausnahme -- die Seite koennte
 * noch mitten im Aufbau sein.
 */
(() => {
  try {
    const user = window.user;
    if (!user || typeof user.username !== "string") {
      return { logged_in: null };
    }
    return { logged_in: user.username !== "Guest" };
  } catch (error) {
    return { logged_in: null, error: String(error) };
  }
})();
