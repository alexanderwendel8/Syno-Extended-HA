# Container Manager (Docker) über die DSM Web API

Stand der Recherche: 2026-12-05. **Inoffizielle Zusammenstellung, an keinem NAS geprüft.**

Synology veröffentlicht für die API-Familie `SYNO.Docker.*` keine Dokumentation. Dieses
Dokument fasst zusammen, was Open-Source-Clients über die API verraten. Es ist eigener
Text, keine Kopie von Synology-Material, und darf deshalb im Repository liegen.

Vor einer Umsetzung in der Integration gilt die Regel aus `CLAUDE.md` für undokumentierte
APIs: Verhalten am echten NAS prüfen und im Docstring vermerken, dass die API nicht
dokumentiert ist. Die offenen Fragen stehen in [Abschnitt 10](#10-offene-fragen).

## 1. Einordnung

- **Name:** Das Paket heißt bei Synology **Container Manager** (ab DSM 7.2), davor
  **Docker**. „Container Station“ ist das entsprechende Produkt von QNAP mit eigener API
  und hat mit Synology nichts zu tun.
- **Keine offizielle Doku:** Der Index der Synology-Entwicklerdoku in diesem Repository
  (`README.md`, `API_INDEX.md`, erzeugt aus dem Developer Center) enthält kein Dokument zu
  Docker oder Container Manager. Die Seite „Docker“ im DSM Developer Guide beschreibt den
  Docker-Worker für Paketentwickler, keine Web API.
- **Quellenlage:** Alle Angaben stammen aus dem Quellcode der Clients in
  [Abschnitt 9](#9-quellen). Die Seiten von Synology und mehrere Blogs waren bei der
  Recherche nicht erreichbar; was nur aus Suchergebnissen bekannt ist, ist so
  gekennzeichnet.

Belegstufen in den Tabellen:

| Stufe | Bedeutung |
|---|---|
| A | von mindestens zwei unabhängigen Clients oder durch eine echte Antwort belegt |
| B | ein Client, mit Beispiel einer echten Antwort |
| C | ein Client, ohne Antwortbeispiel; als ungeprüft behandeln |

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
  JSON-kodiert, also `name="\"mein-container\""`. Mehrere Clients senden den Namen roh und
  haben damit Erfolg; ein roher Name, der selbst gültiges JSON ist (`123`, `true`), würde
  aber falsch gelesen. Der Client der Integration kodiert bei `requestFormat` `JSON`
  ohnehin alle Werte.
- **Zahlen und Wahrheitswerte** stehen ohne Anführungszeichen (`limit=-1`, `force=false`),
  Listen und Objekte als JSON.
- **Sitzung:** Kein eigener Sitzungsname nötig. Ein Client sendet nur `_sid`, ein anderer
  zusätzlich den SynoToken als Header `X-SYNO-TOKEN`. Ob die Konvention der Integration
  (`_sid` und `SynoToken` in der URL, Parameter im Body) hier funktioniert, ist ungeprüft.
- **2FA:** nichts Besonderes, der übliche Weg über die Geräte-ID.
- **Berechtigung:** Das DSM-Konto muss in der Gruppe der Administratoren sein; Container
  Manager kennt keine feineren Rechte (README von `terraform-provider-synology`). Was ein
  Konto ohne diese Rechte als Antwort bekommt, ist nicht belegt.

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
belegt (vermutlich Prozent). Gestoppte Container erscheinen mit Nullwerten. Für Sensoren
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
| `start`, `stop`, `build` | `id` | unbekannt | C |
| `start_stream`, `stop_stream`, `restart_stream`, `build_stream`, `clean_stream` | `id` | Textstrom statt der üblichen JSON-Antwort | A |

Felder eines Projekts: `id` (UUID), `name`, `status`, `state`, `containerIds`, `path`,
`share_path`, `created_at`, `updated_at`, `version`, `is_package`, `services` und die
Angaben zum Dienstportal.

- **Zustände:** `RUNNING`, `STOPPED` und `ERROR` sind belegt (Großbuchstaben). Weitere,
  etwa während des Bauens, sind wahrscheinlich, aber nicht belegt. `state` war in allen
  Beispielen leer.
- **Widerspruch:** `N4S4` nennt einfache Methoden `start`, `stop` und `build`. Die
  Clients, die Projekte wirklich steuern (`go-synology`, `terraform-provider-synology`),
  nutzen nur die `*_stream`-Varianten; `build_stream` entspricht dort „up“. Ob es die
  einfachen Methoden gibt, muss ein Test zeigen.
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

Nur aus Suchergebnissen bekannt, Seite nicht gelesen:

- Versionshinweise zu Container Manager und Developer Center auf synology.com
- Seite „Docker“ im DSM Developer Guide (help.synology.com)
- Blogbeiträge zu `synowebapi` und Container Manager (mariushosting.com,
  blog.differentpla.net)
- Dokumentation von QNAP zu Container Station

## 10. Offene Fragen

Nur ein Test an einem NAS mit Container Manager kann sie beantworten:

1. Welche `SYNO.Docker.*`-APIs meldet `SYNO.API.Info` genau, mit welchen Versionen und
   welchem `requestFormat`?
2. Verschwinden die APIs auch, wenn das Paket nur gestoppt ist?
3. Was bekommt ein Konto ohne Administratorrechte: 105 oder etwas anderes? Darf es
   wenigstens lesen?
4. Funktionieren `_sid` und `SynoToken` in der URL mit Parametern im Body?
5. Gibt es die einfachen Projekt-Methoden `start`, `stop` und `build`, oder nur die
   `*_stream`-Varianten? Wie sieht ein Textstrom aus, und woran erkennt man einen Fehler?
6. Welche Projekt-Zustände gibt es außer `RUNNING`, `STOPPED` und `ERROR`?
7. Welche Einheit hat `cpu` in `Container.Resource`?
8. Enthält die Container-Liste auf aktuellen Versionen Umgebungsvariablen?
9. Welche Fehlercodes gibt es außer 102, 1301 und 2102, etwa für unbekannte Namen?
10. Wie lange blockieren Start und Stopp, und bricht ein Zeitlimit des Clients die Aktion
    ab?
11. Welche APIs hat das Paket „Docker“ unter DSM 7.0 und 7.1?
