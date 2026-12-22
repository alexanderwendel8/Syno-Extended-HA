# Entwicklungsregeln

- Die Integration (`custom_components/syno_extended`, Domain `syno_extended`) bindet ein
  Synology NAS über die **DSM Web API** an. Grundlage ist der „DSM Login Web API Guide“
  von Synology: `SYNO.API.Info` liefert Pfad und Versionen einer API, `SYNO.API.Auth`
  öffnet eine Sitzung, deren ID (`_sid`) jede weitere Anfrage mitschickt
  (lokal: `docs/synology/text/dsm-login-web-api.md`).
- Der Verbindungsaufbau folgt dem Guide (Kapitel 2 „API Workflow“, Kapitel 3 „Base API“):
  `SYNO.API.Info` immer über `entry.cgi`; Pfad, Version und `requestFormat` jeder anderen
  API von dort, nie fest verdrahten. Anmeldung mit `SYNO.API.Auth` Version 6 (empfohlen),
  `format=sid` und `enable_syno_token=yes`; `_sid` und `SynoToken` gehen mit jeder Anfrage
  mit. 2FA: einmalig `otp_code` mit `enable_device_token`, danach `device_id` (im Config
  Entry gespeichert). Fehlercodes stehen als Tabellen in `api.py` (`AUTH_ERRORS`,
  `SESSION_ERRORS`, `BUSY_ERRORS`); neue nur aus der Doku ergänzen.
- Basis-URL: `https://{host}:{port}/webapi/<Pfad>` (Standard-Port 5001). Nur HTTPS, weil
  das Passwort übertragen wird. Abweichend von den Beispielen im Guide stehen die Parameter
  im Request-Body (POST), nicht in der URL; der Guide erlaubt GET und POST. Ausnahme:
  `_sid` und `SynoToken` stehen wie im Guide in der URL, weil ein echtes NAS Anfragen mit
  beiden im Body mit Fehlercode 119 abgelehnt hat. APIs mit eigener CGI (nicht `entry.cgi`,
  z. B. `DownloadStation/info.cgi`) bekommen wie in ihren Guides eine GET-Anfrage mit allen
  Parametern in der URL; die Anmeldung nie, sie überträgt das Passwort.
- `SYNO.DSM.Info` (Systemdaten) steht in keinem der offiziellen Guides; für solche
  DSM-internen APIs gibt es keine offizielle Dokumentation. Verhalten am echten NAS prüfen
  und im Docstring vermerken, dass die API nicht dokumentiert ist.
- Alle HTTP-Aufrufe laufen über `custom_components/syno_extended/api.py`.
  Jede Client-Methode nennt im Docstring die aufgerufene API und Methode
  (z. B. `SYNO.DSM.Info`, `getinfo`). Neue APIs in `API_VERSIONS` eintragen, damit Pfad
  und Version vom NAS abgefragt werden.
- Passwort, Benutzername, Host, Sitzungs-ID, SynoToken, Geräte-ID und Seriennummer nie loggen; in Diagnosedaten
  schwärzen. Fehlermeldungen nennen Felder und Fehlercodes, keine Werte.
- Ein Config Entry je NAS; die Seriennummer ist die Unique ID.
- Entitäten von Geräten unterhalb des NAS (virtuelle Maschine, Container, Projekt) erben
  von `SynoChildEntity`: Die vorgeschlagene Entitäts-ID beginnt mit dem Namen des NAS,
  bereits registrierte Entitäten behalten ihre ID. Sensoren, deren Wert das NAS für ein
  Objekt nicht meldet (`optional=True`), entstehen nicht und werden über `_reported` aus
  der Registry entfernt.
- **API-Gruppen:** Funktionen jenseits der Systeminformationen gehören zu einer Gruppe aus
  `const.API_GROUPS` (Container Manager, Download Station, Virtual Machine Manager sowie Auslastung, Speicher und DSM-Aktualisierung von DSM selbst). Der Schritt
  `api_groups` im Config Flow (Ersteinrichtung und Neu konfigurieren) bietet nur Gruppen an,
  deren Erkennungs-API das NAS laut `SYNO.API.Info` hat; die Auswahl steht in
  `entry.data["api_groups"]` und zur Laufzeit in `entry.runtime_data.api_groups`.
  Koordinatoren und Plattformen einer Gruppe nur anlegen, wenn sie dort enthalten ist.
  Umgesetzt ist Virtual Machine Manager nach dem „Virtual Machine Manager API Guide“
  (`docs/synology/text/virtual-machine-manager-api.md`): `SynoVmmCoordinator`, Geräte je
  virtueller Maschine, Hilfsfunktion `async_add_vmm_entities` für Objekte, die kommen und
  gehen (allgemein: `async_add_object_entities`). Zustände und Fehlercodes stehen als
  Tabellen in `api.py` (`VMM_*`).
  Download Station folgt der „Download Station Web API“
  (`docs/synology/text/download-station-web-api.md`): `SynoDownloadCoordinator`, alle
  Entitäten am NAS-Gerät (`SynoDownloadEntity`), Zustände der Aufgaben in `api.py`
  (`DS_*`). Titel, Adressen und Besitzer von Aufgaben weder speichern noch loggen noch in
  Diagnosedaten ausgeben. Download Station verlangt eine eigene Sitzung
  (`session=DownloadStation`); welche API welche Sitzung braucht, steht in
  `api.API_SESSIONS`. Fehlende Berechtigung für ein Paket ist `SynoPermissionDenied` und
  löst keine erneute Anmeldung aus. Aktionen (bisher `syno_extended.add_download`) stehen in
  `services.py` und werden in `async_setup` registriert; Name und Felder in `services.yaml`,
  `strings.json` (`services`) und beiden Übersetzungen, Symbol in `icons.json`.
  Container Manager (`SYNO.Docker.*`) ist nicht offiziell dokumentiert; Grundlage ist
  `docs/synology/container-manager-api.md`, dort neue Erkenntnisse vom echten NAS
  nachtragen. `SynoContainerCoordinator`, Geräte je Container (Kennung ist der Name,
  `SynoContainerEntity`), Zustände in `api.py` (`DOCKER_*`). Compose-Projekte
  (`SYNO.Docker.Project`, nur wenn das NAS die API meldet) sind Geräte mit der Projekt-ID
  als Kennung (`SynoProjectEntity`); der Koordinator legt sie selbst an, weil die Container
  eines Projekts darunter hängen. Umgebungsvariablen, Befehle,
  Labels und Compose-Inhalte von Containern weder speichern noch loggen noch in
  Diagnosedaten ausgeben; Diagnosedaten nennen auch keine Namen und Images.
  Die Gruppen Auslastung (`SYNO.Core.System.Utilization`), Speicher
  (`SYNO.Storage.CGI.Storage`) und DSM-Aktualisierung (`SYNO.Core.Upgrade.Server`) gehören
  zu DSM selbst, nicht zu einem Paket, und sind nicht offiziell dokumentiert. Jede besteht
  aus einer Anfrage: `SynoPollCoordinator`, Entitäten am NAS-Gerät (`SynoPollEntity`),
  die Update-Entität in `update.py`, Binärsensoren in `binary_sensor.py`; Volumes,
  Laufwerke und Netzwerkschnittstellen kommen und gehen über `async_add_object_entities`
  (`SynoStorageEntity`). Namen und Seriennummern von Volumes und Laufwerken
  weder loggen noch in Diagnosedaten ausgeben.
  Neue Gruppe: Schlüssel und Erkennungs-API in `const.py`, Name unter `selector.api_groups`
  in `strings.json` und beiden Übersetzungen, Tabelle im README (beide Sprachen).
- Tests: `pytest` (siehe `requirements_test.txt`). Die CI (`.github/workflows/tests.yml`)
  testet die Mindestversion aus `hacs.json` (2025.8.0), 2026.2.3 (letzte Version für
  Python 3.13) und die aktuelle Version; die Mindestversion in `hacs.json`, README und
  Workflow gemeinsam ändern. Die CI verlangt mindestens 97 % Testabdeckung.
- Jede Änderung (Code, Doku, Workflows) bekommt einen Eintrag unter `## Unreleased` in
  `CHANGELOG.md`, auf Deutsch und in der passenden Unterrubrik. Gibt es den Abschnitt nicht,
  wird er direkt unter der Einleitung angelegt.
- README und Changelog gibt es auf Deutsch (`README.md`, `CHANGELOG.md`) und Englisch
  (`README.en.md`, `CHANGELOG.en.md`). **Beide Fassungen werden immer gemeinsam gepflegt:**
  Jede Änderung an einer Datei kommt im selben Commit inhaltsgleich in die andere, mit
  demselben Aufbau (gleiche Überschriften-Struktur, gleiche Anzahl Einträge je
  Changelog-Rubrik). Der Changelog-Eintrag aus der vorigen Regel wird also in beiden Dateien
  angelegt, beim Release werden beide Abschnitte `## Unreleased` umbenannt.
  `tests/test_docs.py` prüft die Übereinstimmung; neue Changelog-Rubriken dort eintragen.
- Releases: Ablauf und wiederverwendbare Vorlage in `.claude/skills/release/SKILL.md`
  (Version in `manifest.json` + Abschnitt in `CHANGELOG.md`, dann Workflow `release.yml` manuell auf `main` starten).

# Synology-Dokumentation

Unter `docs/synology/` liegt der Index der offiziellen Synology-Entwicklerdoku (DSM und
Pakete). Bei Fragen zu Synology-APIs zuerst dort nachschlagen statt aus dem Gedächtnis zu
antworten:

- Überblick und Dokumentliste: `docs/synology/README.md`
- `SYNO.*`-API → Dokument und Seite: `docs/synology/API_INDEX.md`
- Volltext: `docs/synology/text/<id>.md`, Seiten über `<!-- page N -->` ansteuern. Die großen
  Dateien (Surveillance Station: 30.000 Zeilen) nie ganz lesen, sondern per Grep und Offset.
- Paketentwicklung (SPK, INFO, scripts, Resource Worker): `docs/synology/developer-guide/SUMMARY.md`
- Die PDFs in `docs/synology/pdf/` nur öffnen, wenn eine Tabelle im Text unklar ist.

`pdf/`, `text/` und `developer-guide/` sind urheberrechtlich geschütztes Material von Synology
und stehen in `.gitignore`: **nie committen**, das Repository ist öffentlich. Fehlen sie lokal,
`python3 tools/fetch_synology_docs.py` ausführen (braucht `curl`, `poppler-utils`,
`beautifulsoup4`, `markdownify` und die Hosts `global.download.synology.com` und
`help.synology.com`). `API_INDEX.md` und `manifest.json` erzeugt dasselbe Skript: nicht von
Hand ändern.

# Aktualisierungs-Issues

- Der Workflow `.github/workflows/update-check.yml` (Logik: `.github/scripts/check_updates.py`)
  legt täglich (nachts) für jede veraltete externe Komponente ein Issue mit dem Label
  `aktualisierung` an und schließt es, sobald die Komponente aktuell ist.
- Zu Beginn jeder Sitzung, vor der ersten Aufgabe, die offenen Issues mit dem Label
  `aktualisierung` über die GitHub-Tools abrufen und jedes prüfen:
  - Ist es noch zutreffend (Version im Repository mit dem Issue vergleichen)?
  - Gibt es dafür schon einen offenen Pull Request (z. B. von Dependabot)?
  - Was ist zu tun und wie riskant ist es (Release Notes bzw. Changelog der Komponente
    auf Breaking Changes und neue Anforderungen lesen)?
- Das Ergebnis kurz zusammenfassen und den Nutzer fragen, ob und welche Issues abgearbeitet
  werden sollen. **Ohne Zustimmung nichts ändern.** Gibt es keine offenen Issues, das nur
  in einem Satz erwähnen.
- Beim Abarbeiten gelten die übrigen Regeln (CHANGELOG-Eintrag, Tests, CI-Matrix); im Pull
  Request das Issue mit `Closes #<Nummer>` verknüpfen.

# Quellen zu Home Assistant

- Fragen zu Home Assistant (Verhalten, Menüs, Funktionen, Integrationen wie der
  Marketplace) werden mit der **offiziellen Home-Assistant-Dokumentation** beantwortet,
  nicht aus dem Gedächtnis und nicht aus Blogs oder Foren.
- Die gesamte Doku liegt als Markdown im Repo `home-assistant/home-assistant.io`.
  Diese Markdown-Dateien statt der HTML-Seiten lesen, z. B. per `curl`:
  - Integrationen: `source/_integrations/<domain>.markdown`
    (z. B. `.../current/source/_integrations/marketplace.markdown`)
  - Allgemeine Doku: `source/_docs/`
  - Basis-URL: `https://raw.githubusercontent.com/home-assistant/home-assistant.io/current/`
    (`current` = veröffentlichte Version, `next` = kommende Version)
- Ergänzend für die Entwicklung der Integration: Entwickler-Doku im Repo
  `home-assistant/developers.home-assistant` (`docs/`, `blog/`) und der Quellcode von
  `home-assistant/core` zum passenden Release-Tag (z. B. `.../core/2026.11.2/homeassistant/...`).
- Gelesene Doku in Antworten, README und Pull Requests als Quelle nennen (Link zur
  Seite auf home-assistant.io bzw. zur Datei im Repo).
