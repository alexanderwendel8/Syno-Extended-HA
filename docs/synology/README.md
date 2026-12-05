# Synology-Dokumentation (DSM und Pakete)

Index der offiziellen Synology-Entwicklerdokumentation, Stand 2026-11-29.
Quelle der Liste: [Synology Dev Center](https://www.synology.com/en-global/support/developer).

**Im Repository liegen nur diese README, [`API_INDEX.md`](API_INDEX.md) und
[`manifest.json`](manifest.json).** Die Dokumente selbst (`pdf/`, `text/`, `developer-guide/`)
sind urheberrechtlich geschütztes Material von Synology und werden nicht veröffentlicht; sie
stehen in `.gitignore` und werden lokal mit `tools/fetch_synology_docs.py` erzeugt (siehe
[Aktualisieren](#aktualisieren)). `API_INDEX.md` und `manifest.json` schreibt dasselbe Skript –
nicht von Hand bearbeiten.

## Aufbau

| Pfad | Inhalt |
|---|---|
| `pdf/` | Original-PDFs, unverändert (nur lokal) |
| `text/` | Volltext je PDF als Markdown; jede Seite beginnt mit `<!-- page N -->` (nur lokal) |
| `developer-guide/` | Online-Guide „Synology DSM 7.2.2 Developer Guide“ als Markdown, Einstieg: `developer-guide/SUMMARY.md` (nur lokal) |
| [`API_INDEX.md`](API_INDEX.md) | Alle `SYNO.*`-API-Namen → Dokument und Seiten |
| [`manifest.json`](manifest.json) | Quell-URL, SHA-256, Seitenzahl, PDF-Datum je Dokument |

## Dokumente

| ID (Dateiname) | Titel | Seiten | PDF-Stand | Wofür |
|---|---|---|---|---|
| `dsm-login-web-api` | DSM Login Web API Guide | 21 | 2023-04 | Web-API-Grundlagen, `SYNO.API.Info`, `SYNO.API.Auth` v6, 2FA, Fehlercodes |
| `file-station-api` | File Station API Guide | 112 | 2021-03 | Dateien auflisten, hoch-/herunterladen, teilen, suchen |
| `download-station-web-api` | Download Station Web API | 44 | 2014-05 | Download-Tasks, RSS, BT-Suche |
| `surveillance-station-web-api` | Surveillance Station Web API | 563 | 2021-12 | Kameras, Aufnahmen, Events, PTZ, Live-View |
| `virtual-machine-manager-api` | Virtual Machine Manager API Guide | 28 | 2019-01 | VMs, Images, Netzwerke, Storage |
| `calendar-api` | Synology Calendar API Guide | 78 | 2024-07 | Kalender, Termine, Aufgaben |
| `sso-server-api` | SSO Server API Guide | 13 | 2023-06 | Single Sign-on für eigene Web-Apps |
| `dsm-developer-guide-7` | DSM Developer Guide 7 | 223 | 2024-06 | Paketentwicklung (SPK) als PDF |
| `developer-guide/` | Package Developer Guide (online) | 81 HTML-Seiten | DSM 7.2.2 | Paketentwicklung, aktueller als das PDF |
| `dsm-cli-guide` | DiskStation Administration CLI Guide | 22 | 2021-03 | `synouser`, `synogroup`, `synoshare`, `synonet`, `synoservice`, `synowin` |
| `dsm-snmp-mib-guide` | DiskStation SNMP MIB Guide | 68 | 2026-08 | Monitoring per SNMP (OIDs) |
| `download-station-search-module` | Download Station Search Module Guide | 11 | 2011-03 | Eigene BT-Suchmodule (DLM) |
| `download-station-file-hosting-module` | File Hosting Module Guide | 18 | 2012-05 | Eigene File-Hoster-Module |
| `video-station-api` | Video Station API | 18 | 2021-06 | Metadaten-Plugins für Video Station |
| `audio-station-lyrics-module` | Audio Station Lyrics Module Guide | 12 | 2013-01 | Lyrics-Plugins für Audio Station |

## So findet man etwas

1. **API-Name bekannt** (z. B. `SYNO.FileStation.List`): in `API_INDEX.md` suchen → Dokument und Seiten.
2. **Seite lesen:** in `text/<id>.md` nach `<!-- page N -->` springen. Tabellen sind als
   Layout-Text erhalten; bei unklaren Spalten das PDF `pdf/<id>.pdf` auf derselben Seite öffnen.
3. **Thema statt Name:** `grep -rn "<Begriff>" docs/synology/text docs/synology/developer-guide`.
4. **Paketentwicklung:** zuerst `developer-guide/` (7.2.2), das PDF nur als Ergänzung.

## Web-API in Kürze (aus `dsm-login-web-api`)

- Aufrufschema: `GET /webapi/<PATH>?api=<API>&version=<VERSION>&method=<METHOD>[&<PARAMS>]`
- Erst `SYNO.API.Info` (`/webapi/entry.cgi`, `method=query`) abfragen: liefert je API `path`,
  `minVersion`, `maxVersion`. Pfad und Version nie fest verdrahten.
- Login: `SYNO.API.Auth`, Version 6, `method=login` → Session-ID (`sid`), danach `method=logout`.
- Ältere Paket-Guides (Calendar, Download Station, File Station) zeigen noch `query.cgi`/`auth.cgi`
  und niedrigere Auth-Versionen. Für DSM 7 gilt der Login-Guide.

## Nicht enthalten

- **Synology Office Suite API** (Drive, Spreadsheet, MailPlus, Calendar; ab DSM 7.2.2):
  <https://office-suite-api.synology.com> – nur nach Anmeldung mit Synology-Konto abrufbar.
- **Surveillance Station Web API Document Site:** <https://surveillance-api.synology.com/> –
  interaktive, neuere Fassung; das PDF hier ist von 2021.
- Für viele DSM-interne APIs (`SYNO.Core.*`, `SYNO.Storage.*`, `SYNO.Docker.*`, Photos, Drive,
  Active Backup) gibt es **keine offizielle Dokumentation**. Was eine konkrete DSM-Instanz
  anbietet, zeigt `SYNO.API.Info` mit `query=all`.
- **Container Manager (Docker), `SYNO.Docker.*`:** ebenfalls ohne offizielle Dokumentation.
  Was Open-Source-Clients über die API verraten, steht in der eigenen Zusammenstellung
  [`container-manager-api.md`](container-manager-api.md) (inoffiziell, an keinem NAS geprüft).

## Aktualisieren

```sh
pip install beautifulsoup4 markdownify   # plus curl und poppler-utils (pdftotext, pdfinfo)
python3 tools/fetch_synology_docs.py
```

Benötigte Hosts: `global.download.synology.com`, `help.synology.com`.

## Rechtlicher Hinweis

Die Dokumente sind urheberrechtlich geschütztes Material von Synology Inc. Deshalb enthält
dieses öffentliche Repository nur den Index und die Quell-URLs, nicht die Dokumente selbst.
Lokal erzeugte Kopien sind Arbeitskopien und werden nicht committet.
