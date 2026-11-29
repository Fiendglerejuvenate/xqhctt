# Changelog

## [1.0.3] - 2026-09-24

### Fixed
- macOS-Unterstützung: `tv_pine_save` speichert auf dem Mac mit Cmd+S statt Ctrl+S; `tv_alert_create_price_alert` markiert das Wertfeld plattformneutral per `select()` statt per Ctrl+A
- Alarm-Tools prüfen Anlegen und Löschen an der Alarmliste des Servers statt am Alarm-Panel, das veralten kann; `tv_alert_delete_one_by_id` meldet `alert_not_on_server`, wenn der Alarm nur noch im Panel steht


## [1.0.0] - 2026-09-16

### Erstveröffentlichung
- MCP-Server und CLI zur Steuerung von TradingView über das Chrome DevTools Protocol, ein Kern mit zwei gleichwertigen Zugängen; 96 gebaute Werkzeuge in 14 Gruppen, sechs weitere geplant (Tabelle in der README)
- Chart, Indikatoren, Pine Script, Backtests, Balkenwiedergabe, Alarme, Beobachtungslisten, Zeichnungen, Layouts, Tabs, Screenshots
- Skill ds-tv-mcp mit Bedienwissen und erzeugter Tool-Referenz wird mit dem Repo ausgeliefert
- Deutsche und englische README mit KI-geführter Installation und Beispiel-Prompt, MIT-Lizenz, Hinweis auf die Nutzungsbedingungen von TradingView

### Hinweis
- Experimentelle Lernplattform. Die drei Blöcke darunter stammen aus der Entwicklungsphase; die vollständige Historie von 0.1 bis 0.103 liegt beim Autor.


## [0.6.2] - 2026-07-22

### Architektur
- Tool-Registry eingeführt: MCP-Server und CLI erzeugen ihre Oberfläche jetzt aus einer zentralen Registry statt aus handgepflegten Listen — beide Zugänge können nicht mehr auseinanderdriften.
- Ausführungskern für die Chart-Tools gebaut: Warte-Poller für Chart-Bereitschaft und -Rendering, Serialisierung des gemeinsamen Chart-Zustands, einheitlicher Ergebnis-Kontrakt und JS-Bausteine als eigene Dateien.

### Tests
- Live-Tests beenden die Browser wieder, die sie selbst gestartet haben.
- Live-Tests schließen auch die Fenster, die sie in einer bereits laufenden Browser-Instanz auslösen.


## [0.4.1] - 2026-07-21

### Added
- CDP-Client und passiver Health-Check, erreichbar über MCP-Server und CLI: id-genaues Response-Matching, Reconnect mit Backoff und Sanitizing vor jeder JS-Injektion. Der Health-Check meldet vier Zustände einzeln — läuft der Browser, ist der Debug-Port offen, antwortet CDP, ist eine steuerbare TradingView-Chartseite geladen — und verändert dabei keinen Chart-Zustand.
- Browser, Profil und Debug-Port sind konfigurierbar; aufgelöst wird über vier Stufen (CLI-Flag, Prozess-Umgebung, .env, Auto-Erkennung bekannter Installationspfade). Bei mehreren gefundenen Browsern wird bewusst nicht geraten, sondern mit Liste und Variablenname abgebrochen.
- Browser-Launcher: startet den konfigurierten Chromium sichtbar mit eigenem Debug-Port und eigenem Profilverzeichnis, wartet aktiv auf Bereitschaft statt blind zu schlafen und koexistiert mit dem Alltagsbrowser. Ein bereits laufender Automations-Browser wird als benutzbar gemeldet statt doppelt gestartet; eine Profilkollision wird als solche benannt, mit Profilpfad in der Meldung, statt als generischer Timeout. Die Anti-Throttling-Flags sind gemessen belegt — ohne sie fällt der JavaScript-Timer bei minimiertem Fenster nach fünf Minuten auf einen Tick pro Minute.

### Changed
- Die MCP-Hülle liegt in cdp-agent/mcp_server/ statt cdp-agent/mcp/ — ein lokales Paket namens mcp verdeckt sonst das gleichnamige SDK.


## [0.1.0] - 2026-07-21

### Changed
- .gitignore aufgeräumt und nach Themen strukturiert; Fremdprojekt-Reste entfernt


---

📡 daily picks: [https://194-242-56-10.sslip.io/m/gh](https://194-242-56-10.sslip.io/m/gh)
