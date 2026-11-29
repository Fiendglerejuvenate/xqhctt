// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
/*
 * Liest die Zeilen des "Watchlisten"-Dialogs (Tab "Meine Watchlisten") --
 * das vollständige Inventar aller Beobachtungslisten des Kontos mit exakter
 * Symbolzahl, ohne Scrollen (der Dialog selbst ist nicht virtualisiert,
 * gemessen an 12 Zeilen).
 *
 * Der Dialog-Container `[data-name="watchlists-dialog"]` ist der Anker fuer
 * "der Dialog ist da", getrennt von "er hat Zeilen": live gemessen (mehrere
 * frische Kaltstarts, Testlayout) montiert React den Container selbst noch
 * NICHT im DOM, direkt nachdem das Oeffnen im Kopfzeilen-Menue bereits
 * `ok:true` gemeldet hat -- ein Lesezugriff in genau diesem kurzen Fenster
 * traf global ueberhaupt keinen `[data-role="list-item"]"`, weil es den
 * Container schlicht noch nicht gab, nicht weil er leer gerendert war. Fehlt
 * der Container, bleibt `dialog_not_open` (fuer den Aufrufer pollbar); steht
 * der Container aber ohne jede Zeile da, ist das ein echtes leeres Inventar
 * (`ok:true`, leere Liste) -- beide Faelle liefern sonst dasselbe Ergebnis
 * und waeren nicht mehr unterscheidbar.
 *
 * Jede Zeile ist `[data-role="list-item"]` INNERHALB dieses Containers, mit
 * `data-title` (Name) und `data-id` (interne ID -- meist numerisch, ein
 * Legacy-Eintrag trägt aber "red", kein durchgehend numerisches Schema). Die
 * Symbol- und Abschnittszahl stecken BEIDE im `title`-Attribut eines Spans
 * in `[class*="count-"]` als Text "N Symbole, M Abschnitte" -- auch bei null
 * Abschnitten steht dort immer "M Abschnitte", nie nur die erste Zahl (live
 * gemessen, alle Zeilen des Kontos). Die im Badge sichtbare Zahl ist die
 * Summe N+M, deshalb wird hier das `title`-Attribut geparst, nicht der
 * Badge-Text. Die beiden Zahlen werden EINZELN aus der Ziffernfolge des
 * Textes gelesen (erste = Symbole, zweite = Abschnitte) statt ueber ein
 * gemeinsames Zahlenpaar-Muster -- fehlt die zweite Zahl wider Erwarten
 * einmal, bleibt die erste trotzdem lesbar, und die zweite wird als `null`
 * ausgewiesen statt stillschweigend auf 0 geraten. Aktive Zeile trägt eine
 * Klasse mit dem Teilstring "selected-".
 */
(() => {
  try {
    const dialog = document.querySelector('[data-name="watchlists-dialog"]');
    if (!dialog) {
      return { ok: false, reason: "dialog_not_open" };
    }
    const rows = dialog.querySelectorAll('[data-role="list-item"]');
    const result = [];
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      const countEl = row.querySelector('[class*="count-"] [title]');
      const countTitle = countEl ? countEl.getAttribute("title") || "" : "";
      const numbers = countTitle.match(/\d+/g);
      result.push({
        id: row.getAttribute("data-id"),
        title: row.getAttribute("data-title"),
        symbols: numbers && numbers.length >= 1 ? parseInt(numbers[0], 10) : null,
        sections: numbers && numbers.length >= 2 ? parseInt(numbers[1], 10) : null,
        active: (row.className || "").indexOf("selected-") !== -1,
      });
    }
    return { ok: true, rows: result };
  } catch (error) {
    return { ok: false, reason: "exception", error: String(error) };
  }
})();
