# Container Manager (Docker) über die DSM Web API

Stand der Recherche: 2026-12-05. **Inoffizielle Zusammenstellung, an keinem NAS geprüft.**

Synology veröffentlicht für die API-Familie `SYNO.Docker.*` keine Dokumentation. Dieses
Dokument fasst zusammen, was Open-Source-Clients über die API verraten. Es ist eigener
Text, keine Kopie von Synology-Material, und darf deshalb im Repository liegen.

Vor einer Umsetzung in der Integration gilt die Regel aus `CLAUDE.md` für undokumentierte
APIs: Verhalten am echten NAS prüfen und im Docstring vermerken, dass die API nicht
dokumentiert ist. Die offenen Fragen stehen in [Abschnitt 10](#10-offene-fragen).

## 1. Einordnung

- **Name:** Das Paket heißt bei Synology **Container Manager**, davor **Docker**. Laut den
  Versionshinweisen ist Container Manager 20.10.23 (Mai 2023) der Nachfolger von Docker
  und braucht DSM 7.2 oder neuer. „Container Station“ ist das entsprechende Produkt von
  QNAP und hat mit Synology nichts zu tun.
- **Keine offizielle Doku:** Das Developer Center von Synology führt Guides für Login,
  File Station, Download Station, Virtual Machine Manager, Calendar, SSO, Audio Station,
  SNMP und die Kommandozeile, dazu die Seiten für Office Suite und Surveillance Station.
  Zu Docker oder Container Manager gibt es dort nichts (gelesen am 2026-12-05). Die Seite
  „Docker“ im DSM Developer Guide beschreibt den Docker-Worker, mit dem ein Paket seine
  eigenen Container per Compose-Datei mitbringt; sie beschreibt keine Web API.
- **Quellenlage:** Die Angaben zur API stammen aus dem Quellcode der Clients und aus zwei
  Blogbeiträgen, die Anfragen der DSM-Oberfläche mitgeschnitten haben
  ([Abschnitt 9](#9-quellen)).
- **Neu mit Container Manager** laut Versionshinweisen: Projekte (Docker Compose), der
  Gesundheitszustand von Containern und die Erkennung neuerer Images mit dem Tag `latest`.
  Die Felder `State.Health` und `upgradable` sind beim alten Paket also nicht zu erwarten.

Belegstufen in den Tabellen:

| Stufe | Bedeutung |
|---|---|
| A | von mindestens zwei unabhängigen Quellen oder durch eine echte Antwort belegt |
| B | eine Quelle, die die Methode nachweislich benutzt oder eine echte Antwort zeigt |
| C | eine Quelle, ohne Antwortbeispiel; als ungeprüft behandeln |

## 2. Welche APIs es gibt

### Altes Paket „Docker“ (DSM 6)

Aus einer mitgeschnittenen Antwort von `SYNO.API.Info` (Testdaten von
`py-synologydsm-api`). Alle Einträge: `minVersion` 1, `maxVersion` 1, Pfad `entry.cgi`,
`requestFormat` `JSON`.

- `SYNO.Docker.Container`, `.Container.Log`, `.Container.Profile`, `.Container.Resource`
- `SYNO.Docker.Image`, `SYNO.Docker.Log`, `SYNO.Docker.Network`, `SYNO.Docker.Registry`
- `SYNO.Docker.License`
- `SYNO.Docker.DDSM` und sechs Unter-APIs (Docker DSM, nur DSM 6)

### Container Manager (DSM 7.2 und neuer)

Laut `N4S4/synology-api` zwölf APIs. Eine mitgeschnittene Antwort von `SYNO.API.Info`
eines NAS mit Container Manager lag nicht vor; Namen und Versionen sind also ungeprüft.

| API | Zweck | Neu mit Container Manager |
|---|---|---|
| `SYNO.Docker.Container` | Container auflisten, starten, stoppen | nein |
| `SYNO.Docker.Container.Resource` | CPU und Arbeitsspeicher je Container | nein |
| `SYNO.Docker.Container.Log` | Protokoll eines Containers | nein |
| `SYNO.Docker.Container.Profile` | Konfiguration exportieren und importieren | nein |
| `SYNO.Docker.Container.PkgProfile` | Profile von Paket-Containern | ja |
| `SYNO.Docker.Image` | Images auflisten, laden, löschen | nein |
| `SYNO.Docker.Network` | Netzwerke | nein |
| `SYNO.Docker.Registry` | Registries und Suche | nein |
| `SYNO.Docker.Log` | Protokoll des Pakets | nein |
| `SYNO.Docker.Project` | Compose-Projekte | ja |
| `SYNO.Docker.Migrate` | Migration | ja |
| `SYNO.Docker.Utils` | Version, Aufräumen | ja |

Für das Paket „Docker“ unter DSM 7.0 und 7.1 gibt es keinen Beleg, welche APIs vorhanden
sind. `SYNO.Docker.Project` fehlt dort sehr wahrscheinlich.

### Versionen

Alle Clients rufen Version 1 auf. Nur `SYNO.Docker.Registry` hat laut `N4S4` eine
Version 2, die allein die Methode `tags` enthält. Empfehlung: Version 1 in `API_VERSIONS`
eintragen, nicht blind die höchste Version nehmen.

### Erkennung des Pakets

`SYNO.Docker.Container` eignet sich als Erkennungs-API für `const.API_GROUPS`: Es ist im
alten und im neuen Paket vorhanden und fehlt in `SYNO.API.Info`, wenn das Paket nicht
installiert ist. `SYNO.Docker.Project` zeigt zusätzlich an, ob es Compose-Projekte gibt.
Ein direkter Aufruf ohne installiertes Paket liefert Fehlercode 102.

## 3. Anfragen

- **Pfad:** `entry.cgi`, wie von `SYNO.API.Info` gemeldet.
- **HTTP-Methode:** GET und POST funktionieren beide. Für große Parameter (Projekt
  anlegen, Profil importieren) nutzen die Clients POST.
- **Zeichenketten als JSON:** Wegen `requestFormat` `JSON` erwartet DSM Zeichenketten
  JSON-kodiert, also `name="\"mein-container\""`. Die DSM-Oberfläche sendet sie selbst so:
  Ein Mitschnitt zeigt `"id": "\"bddfea05-…\""`. Mehrere Clients senden Namen roh und
  haben damit Erfolg. Verlässlich ist das nicht: Ohne Anführungszeichen meldet
  `synowebapi` „Not a json value“, und eine Projekt-ID wie `8ec29f37-…` schlug zeitweise
  fehl, vermutlich weil sie als Zahl in Exponentialschreibweise gelesen wurde. Der Client
  der Integration kodiert bei `requestFormat` `JSON` ohnehin alle Werte.
- **Zahlen und Wahrheitswerte** stehen ohne Anführungszeichen (`limit=-1`, `force=false`),
  Listen und Objekte als JSON.
- **Sitzung:** Kein eigener Sitzungsname nötig. Ein Client sendet nur `_sid`, ein anderer
  zusätzlich den SynoToken als Header `X-SYNO-TOKEN`. Ob die Konvention der Integration
  (`_sid` und `SynoToken` in der URL, Parameter im Body) funktioniert an einer DS718+
  mit DSM 7.4.1 (geprüft mit `list`, `get`, `start`, `stop` und `restart`).
- **2FA:** nichts Besonderes, der übliche Weg über die Geräte-ID.
- **Berechtigung:** Das DSM-Konto muss in der Gruppe der Administratoren sein; Container
  Manager kennt keine feineren Rechte (README von `terraform-provider-synology`). Ein
  Beitrag im Synology-Forum erklärt den Grund: Die Oberfläche schickt ihre Befehle an
  `SYNO.Docker.Container`, und DSM führt sie als root gegen den Docker-Socket aus. Was ein
  Konto ohne Administratorrechte als Antwort bekommt, ist nicht belegt.
- **Auf dem NAS selbst:** `synowebapi --exec api=SYNO.Docker.Container version=1
  method=stop name="…"` ruft dieselbe API ohne Anmeldung auf, wenn es als root läuft (zum
  Beispiel im Aufgabenplaner). Für die Integration ist das kein Weg, aber die Blogbeiträge
  dazu belegen Methoden und Parameter.

## 4. Container

### `SYNO.Docker.Container` (Version 1)

| Methode | Parameter | Antwort (`data`) | Beleg |
|---|---|---|---|
| `list` | `limit` (`-1` = alle), `offset`, `type` (`all`, `running`) | `containers` (Liste), `limit`, `offset`, `total` | A |
| `get` | `name` | `details` (wie `docker inspect`), `profile` | A |
| `start` | `name` | `name`, `cpu`, `memory`, `memoryPercent`, `start_dependent_container` | A |
| `stop` | `name` | `name`, `cpu`, `memory`, `memoryPercent` | A |
| `restart` | `name` | wie `stop` | A |
| `stats` | keine | Objekt je Container-ID mit rohen Docker-Statistiken | B |
| `delete` | `name`, `force`, `preserve_profile` | unbekannt | B |
| `signal` | `name`, `signal` (Standard 15) | unbekannt | C |
| `create` | `profile` (Objekt), `is_run_instantly` | `services`, `start_dependent_container` | B |
| `export` | `name`, `path` | unbekannt | C |

Verhalten laut `babarot/syno` (DSM 7.2.2):

- `type=running` filtert nicht; gestoppte Container kommen trotzdem mit.
- Start, Stopp und Neustart antworten erst, wenn die Aktion fertig ist. Das dauert
  mehrere Sekunden, also braucht es ein großzügiges Zeitlimit. Bei Virtual Machine Manager
  hat genau dieses Verhalten zu wiederholten Aufrufen geführt.
- Die Aktionen sind idempotent: Einen laufenden Container zu starten ist kein Fehler.

Felder eines Containers in `list`:

| Feld | Inhalt |
|---|---|
| `name`, `id` | Name und Container-ID; Aktionen nehmen den Namen |
| `image` | z. B. `nginx:latest` |
| `status` | grober Zustand von DSM: `running` oder `stopped` |
| `up_status` | Text wie „Up 10 days“ |
| `up_time`, `created`, `finish_time` | Zeitstempel |
| `is_package` | Container gehört zu einem Synology-Paket |
| `is_ddsm` | nur DSM 6 |
| `State` | wie bei Docker, siehe unten |
| `Labels` | Docker-Labels; das Compose-Projekt steht in `com.docker.compose.project` |
| `cmd`, `NetworkSettings`, `services`, `enable_service_portal`, `exporting` | weitere Angaben |

`State` enthält `Status`, `Running`, `Paused`, `Restarting`, `Dead`, `OOMKilled`,
`ExitCode`, `Error`, `StartedAt`, `FinishedAt` und, wenn der Container eine
Zustandsprüfung hat, `Health` mit `Status` und `FailingStreak`.

| Zustand | Werte |
|---|---|
| `status` (DSM) | `running`, `stopped` |
| `State.Status` (Docker) | `running`, `exited`, `restarting`, `paused`, `created`, `dead` |
| `State.Health.Status` | `starting`, `healthy`, `unhealthy` |

**Datenschutz:** Die Antwort kann Umgebungsvariablen eines Containers enthalten, und
darin stehen oft Passwörter und Schlüssel. `Env`, `cmd` und `Labels` dürfen weder
gespeichert noch geloggt noch in Diagnosedaten ausgegeben werden. Container-Namen und
Image-Namen können ebenfalls persönlich sein.

### `SYNO.Docker.Container.Resource` (Version 1)

| Methode | Parameter | Antwort | Beleg |
|---|---|---|---|
| `get` | keine | `resources`: Liste aus `name`, `cpu`, `memory`, `memoryPercent` | B |

`memory` steht in Bytes, `memoryPercent` in Prozent. Die Einheit von `cpu` ist nicht
belegt (vermutlich Prozent; an einer DS718+ kurz nach einem Neustart 0,75, im Leerlauf 0).
Gestoppte Container erscheinen mit Nullwerten (an der DS718+ bestätigt). Für Sensoren
ist das die einfachste Quelle: ein Aufruf für alle Container.

`stats` von `SYNO.Docker.Container` liefert mehr (auch Netzwerkverkehr), aber die
CPU-Auslastung muss dort aus zwei Messungen berechnet werden.

### `SYNO.Docker.Container.Log` (Version 1)

| Methode | Parameter | Antwort | Beleg |
|---|---|---|---|
| `get` | `name`, `from`, `to`, `level`, `keyword`, `sort_by`, `sort_dir` (`ASC`, `DESC`), `offset`, `limit` | `logs`: Liste aus `created`, `docid`, `stream` (`stdout`, `stderr`), `text`; dazu `limit`, `offset`, `total` | A |

## 5. Projekte

### `SYNO.Docker.Project` (Version 1, nur Container Manager)

| Methode | Parameter | Antwort | Beleg |
|---|---|---|---|
| `list` | optional `offset`, `limit` | **Objekt**, Schlüssel ist die Projekt-ID (keine Liste) | A |
| `get` | `id` | Projekt mit `containers` und `content` (Compose-Datei) | A |
| `create` | `name`, `share_path`, `content` und Angaben zum Dienstportal | Projekt | A |
| `update` | `id`, `content` und Angaben zum Dienstportal | Projekt | A |
| `delete` | `id`, eventuell `preserve_content` | leer | B |
| `start`, `stop` | `id` | unbekannt | B |
| `build` | `id` | unbekannt | C |
| `start_stream`, `stop_stream`, `restart_stream`, `build_stream`, `clean_stream` | `id` | Textstrom statt der üblichen JSON-Antwort | A |

Felder eines Projekts: `id` (UUID), `name`, `status`, `state`, `containerIds`, `path`,
`share_path`, `created_at`, `updated_at`, `version`, `is_package`, `services` und die
Angaben zum Dienstportal.

- **Zustände:** `RUNNING`, `STOPPED` und `ERROR` sind belegt (Großbuchstaben). Weitere,
  etwa während des Bauens, sind wahrscheinlich, aber nicht belegt. `state` war in allen
  Beispielen leer.
- **Zwei Arten von Methoden:** Die DSM-Oberfläche selbst startet ein Projekt mit
  `start_stream` (zwei Mitschnitte aus dem Browser). `go-synology` und
  `terraform-provider-synology` nutzen ebenfalls nur die `*_stream`-Varianten;
  `build_stream` entspricht dort „up“. Die einfachen Methoden `start` und `stop` gibt es
  auch: Ein Blogbeitrag von 2025 setzt sie mit `synowebapi` in einer nächtlichen Aufgabe
  ein. Für die Integration sind sie die bessere Wahl, weil sie die übliche JSON-Antwort
  erwarten lassen; das Format ihrer Antwort ist aber nicht belegt. Für `build` gibt es nur
  die Angabe aus `N4S4`.
- **IDs und Namen:** `containerIds` enthält Container-IDs, die Aktionen von
  `SYNO.Docker.Container` nehmen aber Namen. Die Zuordnung läuft über das Feld `id` der
  Container-Liste oder über das Compose-Label.
- **Compose-Datei:** `content` kann Passwörter enthalten und gehört weder in Logs noch in
  Diagnosedaten.

## 6. Images, Netzwerke, Registries

### `SYNO.Docker.Image` (Version 1)

| Methode | Parameter | Antwort | Beleg |
|---|---|---|---|
| `list` | `limit`, `offset`, `show_dsm` | `images`: Liste aus `id`, `repository`, `tags`, `size`, `virtual_size`, `created`, `upgradable` u. a. | A |
| `pull_start` | `repository`, `tag` | `task_id` | A |
| `pull_status` | `task_id` | `finished`, `downloaded`, `repository`, `tag` | B |
| `delete` | `images`: Liste aus `repository` und `tags` | Ergebnis je Image | B |

`upgradable` sagt, ob es für ein Image eine neuere Fassung gibt. `N4S4` nennt abweichend
`pull` und `delete(name, tag)`; die Formen oben sind von zwei Clients belegt.

### `SYNO.Docker.Network` (Version 1)

| Methode | Parameter | Antwort | Beleg |
|---|---|---|---|
| `list` | keine | `network` (Einzahl): Liste aus `id`, `name`, `driver`, `subnet`, `gateway`, `iprange`, `enable_ipv6`, `containers` | A |
| `create` | `name`, `driver`, `subnet`, `gateway`, `iprange`, `enable_ipv6` u. a. | nicht belegt | B |
| `set` | `networkName`, `containers` | hinzugefügte und entfernte Container | B |
| `remove` | `networks` | `failed` | B |

### `SYNO.Docker.Registry` (Version 1)

| Methode | Parameter | Antwort | Beleg |
|---|---|---|---|
| `get` | optional `limit`, `offset` | `registries`, `using`, `total` | A |
| `search` | `q`, `offset`, `limit`, `page_size` | Treffer mit `name`, `description`, `star_count`, `is_official` | B |
| `create`, `set`, `delete`, `using`, `tags` | siehe `N4S4` | unbekannt | C |

Für `SYNO.Docker.Container.Profile`, `.PkgProfile`, `SYNO.Docker.Log`, `.Migrate` und
`.Utils` gibt es nur Methodennamen aus `N4S4` ohne Antwortbeispiele (Stufe C).

## 7. Fehlercodes

Eine vollständige Liste ist nicht bekannt.

| Code | Bedeutung | Quelle |
|---|---|---|
| 100–107, 119 | allgemeine DSM-Codes, wie im „DSM Login Web API Guide“ | offiziell |
| 102 | bei `SYNO.Docker.Container`: Paket nicht installiert | `babarot/syno`, DSM 7.2.2 |
| 105 | keine Berechtigung; vermutlich die Antwort für Konten ohne Administratorrechte | `babarot/syno`, nicht eigens für Docker belegt |
| 1301 | Container konnte nicht starten; der Grund steht in `State.Error` des Containers | `babarot/syno` |
| 2102 | Projekt existiert bereits | `go-synology` |

Die Tabelle der Codes 400–421 und 599 in `go-synology` ist aus der File-Station-API
kopiert und gilt hier nicht.

## 8. Was eine Umsetzung beachten muss

1. Gruppe nur anbieten, wenn `SYNO.API.Info` `SYNO.Docker.Container` meldet. Projekte nur,
   wenn auch `SYNO.Docker.Project` gemeldet wird; nicht nach DSM-Version entscheiden.
2. `Project.list` liefert ein Objekt, die anderen Listen liefern Listen mit `limit`,
   `offset` und `total`.
3. `type=running` nicht vertrauen, selbst filtern.
4. Aktionen blockieren mehrere Sekunden: längeres Zeitlimit als die 15 Sekunden des
   Clients und der Folgeabruf wie bei den anderen Gruppen.
5. Fehlercode 1301 mit dem Text aus `State.Error` erklären, ohne Werte zu loggen.
6. Von Containern und Projekten nur speichern, was eine Entität braucht (Name, ID,
   Zustand, Image, Auslastung). Umgebungsvariablen, Befehle, Labels und Compose-Dateien
   verwerfen.
7. Das Konto braucht Administratorrechte. Das widerspricht der Empfehlung im README, ein
   eigenes, eingeschränktes Konto für Home Assistant zu nehmen, und muss dort stehen.

## 9. Quellen

Quellcode, direkt gelesen:

- [`N4S4/synology-api`, `docker_api.py`](https://github.com/N4S4/synology-api/blob/master/synology_api/docker_api.py):
  breiteste Methodenliste; echte Antwortbeispiele nur für die älteren Methoden
- [`synology-community/go-synology`, `pkg/api/docker`](https://github.com/synology-community/go-synology/tree/main/pkg/api/docker):
  Container, Projekte, Images, Netzwerke, Registries, Fehlercodes
- [`synology-community/terraform-provider-synology`](https://github.com/synology-community/terraform-provider-synology):
  Berechtigungen im README, Aufrufreihenfolge der `*_stream`-Methoden
- [`babarot/syno`, `internal/dsm/docker.go`](https://github.com/babarot/syno/blob/main/internal/dsm/docker.go):
  am besten kommentiert, getestet mit DSM 7.2.2
- [`LukeWinikates/synology-go`, `pkg/docker/containers`](https://pkg.go.dev/github.com/LukeWinikates/synology-go/pkg/docker/containers):
  Feldnamen von Container und `State`
- [`Xboarder56/SynoDockerContainerUpgrade`](https://github.com/Xboarder56/SynoDockerContainerUpgrade):
  POST, JSON-kodierte Namen, `pull_start`
- [`mib1185/py-synologydsm-api`, Testdaten](https://github.com/mib1185/py-synologydsm-api/tree/master/tests/api_data):
  mitgeschnittene Antworten von `SYNO.API.Info` für DSM 6 und DSM 7

Seiten, gelesen am 2026-12-05:

- [Developer Center von Synology](https://www.synology.com/en-global/support/developer):
  Liste der offiziellen Guides, ohne Docker oder Container Manager
- [Versionshinweise zu Container Manager](https://www.synology.com/en-global/releaseNote/ContainerManager):
  Nachfolger von Docker, DSM 7.2 als Voraussetzung, neue Funktionen
- [DSM Developer Guide, „Docker“](https://help.synology.com/developer-guide/resource_acquisition/docker.html):
  Docker-Worker für Paketentwickler
- [Roger's Blog, „synowebapi: Stopping Container Manager projects“](https://blog.differentpla.net/blog/2025/07/12/synowebapi-container-manager-projects/):
  Mitschnitt von `start_stream`, Antwort von `Project.list`, einfache Methoden `start`
  und `stop`, Anführungszeichen um die ID
- [dev.to, „Run a Docker Compose Project on CRON schedule“](https://dev.to/dzhuneyt/synology-container-manager-run-a-docker-compose-project-on-cron-schedule-16n4):
  `start_stream` mit `synowebapi`, als root
- [mariushosting, „Schedule Start & Stop For Docker Containers“](https://mariushosting.com/synology-schedule-start-stop-for-docker-containers/):
  `SYNO.Docker.Container` `stop` und `start` mit `synowebapi`, als root
- [SynoForum, „Permissions for User to run Docker?“](https://www.synoforum.com/threads/permissions-for-user-to-run-docker.3536/):
  Einschätzung eines Forenmitglieds, dass die Oberfläche den Docker-Socket als root
  ansteuert
- [QNAP, „About Container Station“](https://docs.qnap.com/operating-system/qne-network/1.0.x/en-us/about-container-station-75770763.html):
  Container Station ist ein Produkt von QNAP

Nicht lesbar: die Hilfeseite zu Container Manager im Knowledge Center von Synology. Sie
lädt ihren Text erst per Skript nach.

## 10. Offene Fragen

Nur ein Test an einem NAS mit Container Manager kann sie beantworten:

1. Welche `SYNO.Docker.*`-APIs meldet `SYNO.API.Info` genau, mit welchen Versionen und
   welchem `requestFormat`?
2. Verschwinden die APIs auch, wenn das Paket nur gestoppt ist?
3. Was bekommt ein Konto ohne Administratorrechte: 105 oder etwas anderes? Darf es
   wenigstens lesen?
4. Funktionieren `_sid` und `SynoToken` in der URL mit Parametern im Body?
5. Was antworten die einfachen Projekt-Methoden `start` und `stop`, und blockieren sie,
   bis das Projekt läuft? Gibt es auch `build` und `restart` ohne `_stream`? Wie sieht ein
   Textstrom aus, und woran erkennt man darin einen Fehler?
6. Welche Projekt-Zustände gibt es außer `RUNNING`, `STOPPED` und `ERROR`?
7. Welche Einheit hat `cpu` in `Container.Resource`?
8. Enthält die Container-Liste auf aktuellen Versionen Umgebungsvariablen?
9. Welche Fehlercodes gibt es außer 102, 1301 und 2102, etwa für unbekannte Namen?
10. Wie lange blockieren Start und Stopp, und bricht ein Zeitlimit des Clients die Aktion
    ab?
11. Welche APIs hat das Paket „Docker“ unter DSM 7.0 und 7.1?

## 11. Am echten NAS geprüft

DS718+ mit DSM 7.4.1-90080 Update 2 und einem Container, über die Integration
(Vorabversion 0.2.0b1):

- `SYNO.API.Info` meldet `SYNO.Docker.Container` und `SYNO.Docker.Container.Resource`; die
  Konvention der Integration für Anfragen funktioniert (Frage 4).
- `list` liefert Name, Image und den Zustand `running` bzw. nach dem Stoppen `exited`.
- `get` von `Container.Resource` liefert `memory` in Bytes und `memoryPercent` in Prozent,
  beides zueinander passend; ein gestoppter Container hat überall 0.
- `stop`, `start` und `restart` mit dem Parameter `name` funktionieren und antworten
  innerhalb weniger Sekunden.

Mit der Vorabversion 0.2.0b2 und einem Projekt mit einem Container:

- `SYNO.API.Info` meldet `SYNO.Docker.Project`; `list` liefert das Projekt mit UUID als
  `id`, `name`, `status` `RUNNING` bzw. nach dem Stoppen `STOPPED`.
- `containerIds` lässt sich dem Feld `id` der Container-Liste zuordnen (die Integration
  vergleicht den gemeinsamen Anfang).
- Die einfachen Methoden `start` und `stop` mit dem Parameter `id` funktionieren und
  liefern die übliche JSON-Antwort (Frage 5, erster Teil). Nach `stop` meldete `list`
  sofort `STOPPED`, die Container-Liste den Container aber erst beim nächsten Abruf rund
  zehn Sekunden später als `exited`.

Mit Version 0.3.1 an einer DS1825+ mit 13 Projekten: Ein Projekt meldete als `status`
(in Kleinbuchstaben) `build_failed`; die Integration führt den Zustand seitdem in
`DOCKER_PROJECT_STATES`. Bei den Containern trat zusätzlich `created` auf.

Offen bleiben alle übrigen Fragen aus Abschnitt 10, auch die Berechtigung: Ob das
verwendete Konto Administrator ist, wurde nicht festgehalten.
