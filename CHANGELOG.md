# Changelog

**Sprache:** Deutsch · [English](CHANGELOG.en.md)

Alle nennenswerten Änderungen an dieser Integration. Neue Einträge kommen zuerst unter
„Unreleased“; beim nächsten Release wird dieser Abschnitt zur Versionsnummer.

## Unreleased

Grundgerüst der Integration, übernommen aus dem Aufbau von UniFi Network Extended.
**Bisher nur mit automatischen Tests geprüft, nicht an einem echten Synology NAS.**

### Neu

- Grundgerüst der Integration `syno_extended`: Anbindung eines Synology NAS über die
  DSM Web API (HTTPS, Anmeldung mit Benutzername und Passwort, Sitzung wird
  wiederverwendet und bei Ablauf erneuert).

### Entitäten

- Das NAS als Gerät mit Modell, Seriennummer und DSM-Version sowie die Sensoren
  **Temperatur**, **Installierter Arbeitsspeicher** und **DSM-Version**.

### Einrichtung

- Einrichtung über die Oberfläche (Host, Port, Benutzername, Passwort, SSL-Prüfung), dazu
  *Neu konfigurieren*, erneute Authentifizierung bei ungültigem Passwort und die Option
  *Abrufintervall*. Konten mit 2-Faktor-Authentifizierung werden nicht unterstützt.

### Entwicklung

- Workflows für Tests (`pytest`, `ruff`), Validierung (`hassfest`, HACS), Releases,
  Vorabversionen und die wöchentliche Prüfung externer Komponenten; Dependabot.
- Tests für API-Client, Config Flow, Einrichtung, Sensoren, Diagnosedaten, Symbole und
  die Übereinstimmung der deutschen und englischen Dokumentation.

### Dokumentation

- README und Changelog auf Deutsch und Englisch, Entwicklungsregeln in `CLAUDE.md`.
- Index der offiziellen Synology-Entwicklerdokumentation unter `docs/synology/` (Dokumentliste,
  `SYNO.*`-APIs mit Dokument und Seite, Quell-URLs) und das Skript
  `tools/fetch_synology_docs.py`, das die Dokumente lokal lädt. Die Dokumente selbst sind
  urheberrechtlich geschützt und werden nicht ins Repository aufgenommen.
