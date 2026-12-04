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
- Verbindungsaufbau nach dem „DSM Login Web API Guide“ von Synology: Pfad, Version und
  Anfrageformat jeder API kommen aus `SYNO.API.Info`, die Anmeldung nutzt `SYNO.API.Auth`
  Version 6 mit Sitzungs-ID und CSRF-Token (`SynoToken`), und alle dokumentierten
  Fehlercodes werden unterschieden (z. B. gesperrte IP-Adresse, abgelaufenes Passwort,
  NAS ausgelastet).
- Konten mit 2-Faktor-Authentifizierung: Der Bestätigungscode wird einmalig abgefragt,
  danach meldet sich die Integration mit der Geräte-ID an, die DSM für das vertrauenswürdige
  Gerät „Home Assistant“ ausstellt.

### Entitäten

- Das NAS als Gerät mit Modell, Seriennummer und DSM-Version sowie die Sensoren
  **Temperatur**, **Installierter Arbeitsspeicher** und **DSM-Version**.

### Einrichtung

- Einrichtung über die Oberfläche (Host, Port, Benutzername, Passwort, SSL-Prüfung), dazu
  *Neu konfigurieren*, erneute Authentifizierung bei ungültigem Passwort und die Option
  *Abrufintervall*.
- Neuer Schritt **API-Gruppen** nach erfolgreicher Anmeldung, bei der Ersteinrichtung und
  bei *Neu konfigurieren*: Die Gruppen **Download Station** und **Virtual Machine Manager**
  lassen sich an- oder abwählen. Angeboten werden nur Gruppen, deren Paket auf dem NAS
  installiert ist. Entitäten für diese Gruppen gibt es noch nicht.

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
