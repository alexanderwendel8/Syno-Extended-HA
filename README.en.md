# Syno Extended for Home Assistant

**Language:** [Deutsch](README.md) · English

[![Tests](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/tests.yml/badge.svg)](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/tests.yml) [![Validate](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/validate.yml/badge.svg)](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/validate.yml)

Custom integration for Home Assistant that connects a Synology NAS through the
**DSM Web API**. Setup and configuration are done entirely in the Home
Assistant user interface.

> **Status:** early version. The integration has so far **been tested on a
> single Synology NAS** (see [Tested devices](#tested-devices)).

**What the integration offers so far:**
- The **NAS as a device** with model, serial number and DSM version
- The sensors **Temperature**, **Installed memory** and **DSM version**
- **Virtual Machine Manager** (selectable): every virtual machine as a device with status,
  a switch to power it on and off, the button *Force power off* and the select
  *Autostart*, plus hosts and storages of the cluster with their usage
- **Container Manager** (selectable): every container as a
  device with status, CPU and memory usage, a switch to start and stop it and the button
  *Restart*; Compose projects as a device with status and switch

## Tested devices

Tested on three devices:

| Environment | Version |
|---|---|
| Home Assistant | 2026.12.0 (Home Assistant OS 18.4) |
| Syno Extended | 0.3.1b3 (queries, DS718+) as well as 0.3.1, 0.3.2b1 and 0.3.3b1 (queries, DS1825+ and DS916+); switches, buttons and action with the pre-releases 0.0.1b9 (Virtual Machine Manager, Download Station), 0.2.0b1 (containers) and 0.2.0b2 (projects) |
| Synology DS718+ | DSM 7.4.1-90080 Update 2, Virtual Machine Manager with one host and one virtual machine, Download Station 4.1-5012 with two tasks, Container Manager with one project and one container, one volume and one drive |
| Synology DS1825+ | DSM 7.4.1-90080 Update 2, three encrypted volumes, eight drives (three of them SSDs, one unused), Virtual Machine Manager with six virtual machines, Container Manager with 13 projects and 27 containers; queries only |
| Synology DS916+ | DSM 7.4.1-90080 Update 2, login with 2-factor authentication, two volumes, eight drives (four of them in a DX513 expansion unit, two SSDs), Virtual Machine Manager with six virtual machines, Download Station 4.1-5012 with 16 tasks, Container Manager with one container; queries only |

Checked are setup, system sensors, the entities for Virtual Machine Manager, powering on,
*Force power off* and the *Autostart* select (Off, Last state), plus, for Download Station,
the queries, the *schedule* switch, the action *Add download* with an HTTPS address, the
buttons *pause all* and *resume all* and the counting of up to two tasks (waiting, paused,
downloading, finished), and, for Container Manager, the queries of one container, the
*Running* switch (stop and start), the *Restart* button and one project with one
container (queries, stop and start). Switches, buttons and the action are only checked
on the DS718+; on the DS1825+ and the DS916+ only setup and queries were looked at.
Not checked are, for Download Station, the states "seeding"
and "error" and address types other than HTTPS, and, for Container Manager, states
other than "Running" and "Exited", several containers, rejected actions, an account
without administrator rights and the project state "Error".

## Requirements

- Home Assistant 2025.8.0 or newer
- Synology NAS with DSM 7, reachable over **HTTPS** (default port 5001).
  HTTP is not supported, because the password is transmitted.
- A DSM account; a dedicated account for Home Assistant is recommended. Accounts
  with 2-factor authentication are supported.

## Installation

1. In the Marketplace or in HACS, add this repository as a custom repository of
   type *Integration*: `https://github.com/alexanderwendel8/Syno-Extended-HA`
2. Install **Syno Extended** and restart Home Assistant.

Alternatively copy the folder `custom_components/syno_extended` to
`<config>/custom_components/` by hand and restart Home Assistant.

## Setup

*Settings → Devices & services → Add integration → Syno Extended*

| Field | Note |
|---|---|
| Host | Hostname, IPv4 or IPv6 address of the NAS, without `https://` |
| Port | Default 5001 (HTTPS port of DSM) |
| Username | DSM account |
| Password | shown masked and never pre-filled |
| Verify SSL certificate | only turn off for a self-signed certificate |

If the account uses 2-factor authentication, a second step asks for the
verification code once. DSM then remembers Home Assistant as a trusted device
("Home Assistant"), so later logins need no code. If the device is removed in
DSM, Home Assistant asks for password and code again.

After a successful login the step **API groups** follows: there you select which
groups of the DSM Web API Home Assistant should use. Only groups whose API the NAS
reports are offered (for packages: whose package is installed); if there are none, the step is skipped. The same dialog
appears with *Reconfigure*, pre-filled with the previous choice.

| API group | Package | State |
|---|---|---|
| Container Manager | Container Manager (formerly Docker) | entities see [Container Manager](#container-manager) |
| Download Station | Download Station | entities see [Download Station](#download-station) |
| Virtual Machine Manager | Virtual Machine Manager | entities see [Virtual Machine Manager](#virtual-machine-manager) |
| Utilization (CPU, memory, network) | none, DSM itself | entities see [Utilization](#utilization); checked on a DS718+ |
| Storage (volumes and drives) | none, DSM itself | entities see [Storage](#storage); checked on a DS718+ |
| DSM update | none, DSM itself | entity see [DSM update](#dsm-update); checked on a DS718+ |

The general system information (model, serial number, DSM version, temperature)
is always read and is not a group.

One entry is created per NAS; the serial number prevents the same NAS from
being set up twice. Host, port, credentials and SSL verification can be changed
later with *⋮ → Reconfigure*. If the password becomes invalid, Home Assistant
asks for the new one.

## Entities

| Entity | Type | Note |
|---|---|---|
| Temperature | Sensor | System temperature in °C |
| Installed memory | Sensor (diagnostic) | in MiB |
| DSM version | Sensor (diagnostic) | e.g. `DSM 7.2.2-72806 Update 4` |
| Temperature warning | Binary sensor | on if DSM warns about the system temperature; not yet checked in the state "on" |
| Last boot | Sensor (diagnostic) | point in time, calculated from the uptime of the NAS; only changes if it differs by more than two minutes |

The entity IDs start with the name of the NAS, also for virtual machines, containers and
projects (e.g. `sensor.ds920_windows_11_status`). That keeps objects of the same name on
several NAS apart. Entities that a version up to 0.3.2 created keep their previous ID
without the name of the NAS.

### Utilization

With the API group **Utilization** the NAS device shows what the Resource Monitor of DSM
shows. **Checked on a DS718+ (one volume, one drive, no update available).** There is no official API documentation from Synology
for `SYNO.Core.System.Utilization`; the DSM account presumably has to be an
administrator. Without the permission the entities are unavailable, everything else
keeps working.

| Entity | Type | Note |
|---|---|---|
| CPU load | Sensor | in %, sum of user, system and other load |
| Memory usage | Sensor | in % |
| Network download | Sensor | all network interfaces together; shown in MB/s |
| Network upload | Sensor | all network interfaces together; shown in MB/s |
| Network *interface* download | Sensor | per network interface, e.g. `eth0`; shown in MB/s |
| Network *interface* upload | Sensor | per network interface; shown in MB/s |
| Load average (1 min), (5 min), (15 min) | Sensor | load average of the system |
| Swap usage | Sensor | in % |
| Memory available | Sensor | shown in MiB |
| Memory cached | Sensor | shown in MiB |

The sensors per interface, load average, swap and the two memory values are checked on a
DS718+.

### Storage

With the API group **Storage** the NAS device gets sensors per volume and per drive.
**Checked on a DS718+ (one volume, one drive, no update available).** There is no official API documentation from Synology for
`SYNO.Storage.CGI.Storage`; the DSM account presumably has to be an administrator.
Data is fetched every five minutes at most. States appear as DSM reports them (e.g.
`normal`), because there is no documented list. Serial numbers of the drives are not
read; the diagnostics only contain states.

| Entity | Type | Note |
|---|---|---|
| Volume *number* status | Sensor | e.g. `normal` |
| Volume *number* used | Sensor | shown in GiB |
| Volume *number* free | Sensor | shown in GiB, calculated from size and used |
| Volume *number* size | Sensor (diagnostic) | shown in GiB |
| Volume *number* usage | Sensor | in %, calculated from used and size |
| *Drive* status | Sensor | e.g. `normal`; *Drive* is the name from DSM, e.g. `Drive 1` |
| *Drive* SMART status | Sensor (diagnostic) | e.g. `normal` |
| *Drive* temperature | Sensor | in °C |
| Volume *number* file system | Sensor (diagnostic) | e.g. `btrfs` |
| Volume *number* type | Sensor (diagnostic) | kind of the volume as DSM reports it |
| *Drive* model | Sensor (diagnostic) | model name |
| *Drive* type | Sensor (diagnostic) | e.g. `SATA` |
| *Drive* size | Sensor (diagnostic) | shown in TB |
| *Drive* firmware | Sensor (diagnostic) | firmware version |
| *Drive* compatibility | Sensor (diagnostic) | compatibility state as DSM reports it |
| *Drive* bad sectors | Sensor | count (field `unc`; its meaning is not documented); not created for drives that report no value (SSDs report −1) |
| Volume *number* RAID type | Sensor (diagnostic) | as DSM reports it |
| Volume *number* read-only | Binary sensor | on if the volume is not writable |
| Volume *number* encrypted | Binary sensor (diagnostic) | on for an encrypted volume |
| *Drive* SSD | Binary sensor (diagnostic) | on for an SSD |
| *Drive* bad sectors above threshold | Binary sensor | on if DSM counts more bad sectors than the threshold set in DSM; DSM 7.4.1 on a DS718+ does not report the field |
| *Drive* remaining life below threshold | Binary sensor | on if the remaining life (SSD) is below the threshold set in DSM |

Binary sensors only exist if the NAS reports the field they need; that depends on the
DSM version. Volume free, file system and type, model, type and size of the drives and
the binary sensor remaining life as well as firmware, compatibility, RAID type,
read-only, encrypted and SSD are checked on a DS718+ (one volume, one hard disk without
errors). The sensor bad sectors shows 0 there; whether the field `unc` really counts the
bad sectors is **not confirmed**, because a drive with errors to compare is missing.
On a DS1825+ and a DS916+ (several volumes, encrypted volumes, SSDs, expansion unit) the
queries return plausible values; there hard disks report 0 and SSDs −1 bad sectors.

### DSM update

With the API group **DSM update** an update entity shows whether DSM found a new version
for itself. **Checked on a DS718+ (one volume, one drive, no update available).** There is no official API documentation from
Synology for `SYNO.Core.Upgrade.Server`; the DSM account presumably has to be an
administrator. The search runs once an hour at most. The update is installed in DSM, not
from Home Assistant.

| Entity | Type | Note |
|---|---|---|
| DSM update | Update | installed and found DSM version; if an update was found, the attribute `reboot` tells what DSM reports about the required restart (not yet checked) |

### Virtual Machine Manager

Only with the API group *Virtual Machine Manager* turned on. It is based on Synology's
official "Virtual Machine Manager API Guide". Try the switch on a non-critical virtual
machine first.

**Requirement:** Virtual Machine Manager must not only be installed on the NAS but also be
set up (the wizard shown when the package is first opened in DSM, which creates the cluster
with host and storage). Without it the NAS rejects all queries with error code 402; the
integration writes that to the log as a warning and creates no entities. After the setup
they show up by themselves with the next update.

Turning off with the switch is a graceful shutdown and only works if the guest system
reacts to it (e.g. with the Synology Guest Tool installed). In the test the machine kept
running afterwards; *Force power off* turns it off in any case.

Every virtual machine is a device of its own below the NAS:

| Entity | Type | Note |
|---|---|---|
| Status | Sensor | e.g. Running, Powered off, Booting, Shutting down, Crashed |
| Power | Switch | On: power on. Off: shut down (the guest system shuts down cleanly) |
| Force power off | Button | powers off immediately, like pulling the plug; unsaved data is lost |
| Virtual CPUs | Sensor (diagnostic) | count |
| Memory | Sensor (diagnostic) | in MiB |
| Autostart | Select (configuration) | Off, Last state or On; changes the setting in Virtual Machine Manager |
| Disk size | Sensor (diagnostic) | all virtual disks together, shown in GiB |
| Storage | Sensor (diagnostic) | name of the VMM storage |
| MAC address | Sensor (diagnostic) | separated by commas for several network cards |
| Network | Sensor (diagnostic) | network group(s) of the network cards |
| Description | Sensor (diagnostic) | description from Virtual Machine Manager; only created for machines with a description (one added later appears after reloading the integration) |

Hosts and storages of the cluster are sensors of the NAS device; the name of the host or
storage is part of the entity name:

| Entity | Type | Note |
|---|---|---|
| VMM host *name* status | Sensor | Running, Inaccessible, Network warning, Control unavailable |
| VMM host *name* free memory | Sensor | in MiB |
| VMM host *name* free CPU threads | Sensor | count |
| VMM host *name* memory usage | Sensor | in %, calculated from free and total |
| VMM host *name* CPU threads usage | Sensor | in %, share of the threads taken by virtual machines |
| VMM host *name* total memory | Sensor (diagnostic) | in MiB |
| VMM host *name* total CPU threads | Sensor (diagnostic) | count |
| VMM storage *name* status | Sensor | e.g. Online, Degraded, Full |
| VMM storage *name* used | Sensor | shown in GiB |
| VMM storage *name* size | Sensor (diagnostic) | shown in GiB |
| VMM storage *name* usage | Sensor | in %, calculated from used and size |
| VMM storage *name* host | Sensor (diagnostic) | host the storage resides on |
| VMM storage *name* volume | Sensor (diagnostic) | e.g. `/volume1` |

New virtual machines, hosts and storages show up by themselves with the next update.
If a virtual machine is deleted in Virtual Machine Manager, its device disappears
with all entities; if it is renamed, the device name changes (a name you set yourself
is kept). If Virtual Machine Manager rejects an action, Home Assistant shows the reason
with the error code, for example not enough memory on the host.

### Container Manager

Only with the API group *Container Manager* turned on. **Queries, switch and button are
checked on a DS718+ with one container (see "Tested devices").** Synology has published no API documentation for Container Manager; the
integration uses the interface the DSM user interface itself uses
(`SYNO.Docker.Container`, see
[`docs/synology/container-manager-api.md`](docs/synology/container-manager-api.md)). It
can change with a new version of Container Manager.

**Requirement:** The DSM account presumably has to belong to the administrators group.
If the permission is not sufficient, the entities are unavailable and the reason is in
the log.

Every container is a device of its own below the NAS, named after the container. The
integration does not read environment variables, commands or labels of the containers.

| Entity | Type | Note |
|---|---|---|
| Status | Sensor | Running, Exited, Restarting, Paused, Created, Dead or Stopped |
| CPU usage | Sensor | in %; 0 while the container is not running |
| Memory used | Sensor | shown in MiB; 0 while the container is not running |
| Memory usage | Sensor | in %; 0 while the container is not running |
| Image | Sensor (diagnostic) | e.g. `pihole/pihole:latest` |
| Running | Switch | starts and stops the container |
| Restart | Button | restarts the container |

#### Projects

**Checked on a DS718+ with one project.** If the NAS offers the interface for Compose projects
(`SYNO.Docker.Project`; the older package "Docker" does not have it), every project is a
device of its own below the NAS. The containers of a project then hang below the project
instead of directly below the NAS. The integration does not request the Compose file.

| Entity | Type | Note |
|---|---|---|
| Project status | Sensor | Running, Stopped, Error or Build failed; other states show as unknown |
| Project containers | Sensor (diagnostic) | number of containers of the project |
| Project running | Switch | starts and stops the project; off with "Error" |

The names start with "Project" because a project is often named like its container.
After stopping or starting a project, the state of its containers follows a few seconds
later.

New containers and projects show up by themselves with the next update. A deleted
project loses its device; its containers then hang below the NAS again. If a container is deleted or
renamed, its device disappears with all entities; a new device is created under the new
name. Starting, stopping and restarting take as long as the container needs for it (up
to two minutes). If Container Manager rejects an action, Home Assistant shows the error
code.

### Download Station

Only with the API group *Download Station* turned on. It is based on Synology's official
"Download Station Web API". **The queries, the
*schedule* switch, both buttons and the counting are checked on a DS718+ with two tasks
(see "Tested devices").**

**Requirement:** The DSM account needs the application privilege for Download Station
(DSM: *Control Panel → User & Group → edit the account → Applications*). Without it the
entities are unavailable, the reason is in the log and Home Assistant shows a notice under
*Settings → Repairs* until the permission is granted or the group is turned off.

All entities belong to the NAS device. Counted are the tasks the DSM account sees in
Download Station. The integration does not read titles, addresses or owners of the
tasks.

| Entity | Type | Note |
|---|---|---|
| Download Station download speed | Sensor | all tasks together, without eMule; shown in MB/s |
| Download Station upload speed | Sensor | all tasks together, without eMule; shown in MB/s |
| Download Station tasks | Sensor | number of all tasks |
| Download Station active tasks | Sensor | waiting, downloading, finishing, hash checking, extracting |
| Download Station paused tasks | Sensor | count |
| Download Station finished tasks | Sensor | count |
| Download Station seeding tasks | Sensor | count |
| Download Station tasks with error | Sensor | count, e.g. broken link or full disk |
| Download Station version | Sensor (diagnostic) | e.g. `3.2-2269` |
| Download Station pause all | Button | pauses all waiting, downloading and seeding tasks |
| Download Station resume all | Button | resumes all paused tasks |
| Download Station schedule | Switch (configuration) | turns the download schedule on or off; only with an account that may manage Download Station |

If Download Station rejects an action for some tasks, Home Assistant shows their
number and the error code.

#### Action "Add download"

The action `syno_extended.add_download` creates new tasks in Download Station.
**Checked on a DS718+ with an HTTPS address and a destination folder.** Download Station
should be opened and set up once in DSM; in the test the first task stayed "waiting"
before that. Without the field `destination` Download Station needs a default destination
in its settings, otherwise it refuses with error code 406.

| Field | Required | Note |
|---|---|---|
| `url` | yes | HTTP, FTP, magnet or ED2K link, or the path of a file in a shared folder; several addresses separated by commas |
| `destination` | no | destination folder starting with the name of a shared folder, without the volume, e.g. `downloads/movies` (not `/volume1/downloads/movies`); empty: the default folder of Download Station |
| `config_entry_id` | no | the NAS; only needed with more than one NAS with Download Station |

```yaml
action: syno_extended.add_download
data:
  url: https://example.com/file.iso
  destination: downloads/iso
```

The address is only passed on to the NAS; the integration neither stores nor logs it.
Like every action with its data, it is however part of automations, scripts and their
traces in Home Assistant. Credentials for the source and uploading files (e.g. torrent
files) are not supported by the action.

If Download Station does not accept the download, Home Assistant shows the error code,
for example 401 (maximum number of tasks reached), 402 (destination denied), 403
(destination does not exist) or 406 (no default destination). The action needs Download
Station with version 3 of the API `SYNO.DownloadStation.Task`.

## Icons

The integration logo is in `custom_components/syno_extended/brand/` and is
shown for the integration and its devices from Home Assistant 2026.3 on (older
versions show a placeholder). It is an original design and not the Synology
logo. The entity icons are defined in `icons.json`.

## Updates and options

The DSM Web API offers no push notifications. The integration therefore polls
the data regularly. Adjustable under *⋮ → Options*:

| Option | Default | Note |
|---|---|---|
| Update interval | 60 s | min. 30 s; also applies to Virtual Machine Manager (three requests per update) and Container Manager (two to three requests per update) and Utilization (one request). Storage is fetched every five minutes at most, the DSM update once an hour at most |

The connection follows Synology's "DSM Login Web API Guide": the integration
first asks where the required APIs live and which versions the NAS supports
(`SYNO.API.Info`), then logs in (`SYNO.API.Auth`, version 6) and sends session
ID and CSRF token (`SynoToken`) with every request. The session is reused; if
it expires, the integration logs in again by itself, and it logs out when it is
unloaded.

## Storage of the credentials

The data is stored – as with all core integrations – in the config entry of
Home Assistant (`<config>/.storage/core.config_entries`), not in
`configuration.yaml`. In addition:

- The password is shown as a masked field in the UI and never pre-filled.
- Password, username, host, serial number and device ID are redacted in diagnostics
  and not logged.
- Password and verification code are sent in the request body, not in the URL.
  Session ID and CSRF token (`SynoToken`) are in the URL because DSM expects them there.
- The verification code of the 2-factor authentication is not stored, only the
  device ID DSM issues for it. It can be revoked in DSM.
- SSL verification is enabled by default.

Protect the `.storage` directory and your backups accordingly
(Home Assistant backups can be encrypted).

## Development

On every push and pull request, GitHub automatically runs:
- **Tests:** `pytest` with Python 3.13 and 3.14 (older and current
  Home Assistant versions) and `ruff` (lint and formatting)
- **Validate:** `hassfest` (check by Home Assistant) and the HACS check

The GitHub Actions used are pinned to a commit SHA with the version as a comment.
[Dependabot](.github/dependabot.yml) checks weekly for new versions and
proposes updates as pull requests.

In addition, the workflow [`update-check.yml`](.github/workflows/update-check.yml)
checks all external components every Monday and creates an issue with the label
`aktualisierung` for every outdated component:
- **GitHub Actions** in `.github/workflows` (new release)
- **Python packages** pinned in `requirements_test.txt` or the workflows
  (for example `ruff`, `pytest-homeassistant-custom-component`)
- **Home Assistant:** new monthly release compared with the version tested in the README and
  a higher minimum Python version than in the test matrix

Once the component is current again, the workflow closes the issue itself. The checks are
in [`.github/scripts/check_updates.py`](.github/scripts/check_updates.py); locally,
`python .github/scripts/check_updates.py --dry-run` shows the result without changing issues.

All HTTP calls go through `custom_components/syno_extended/api.py`
(see `CLAUDE.md`).

[`docs/synology/`](docs/synology/README.md) contains an index (in German) of the official
Synology developer documentation: list of documents, all `SYNO.*` APIs with document and page,
and the source URLs. The documents themselves are copyrighted and not part of the
repository; `python3 tools/fetch_synology_docs.py` downloads them locally to `docs/synology/`
(ignored by Git).

```bash
pip install -r requirements_test.txt
pytest
```

README and changelog exist in German (`README.md`, `CHANGELOG.md`) and English
(`README.en.md`, `CHANGELOG.en.md`). Both versions are maintained together: every change
goes into both files, with the same structure. A test (`tests/test_docs.py`) checks that
headings and changelog entries match.

### Test coverage

Coverage (lines and branches) is measured by `pytest-cov`, which is installed with
`pytest-homeassistant-custom-component`. The settings are in
`pyproject.toml` (`[tool.coverage.*]`), the call follows the
[Home Assistant developer documentation](https://github.com/home-assistant/developers.home-assistant/blob/master/docs/development_testing.md):

```bash
pytest --cov --cov-report=term-missing
```

`Missing` lists the lines and branches that were not executed. `--cov-report=html` additionally
creates a report in `htmlcov/`. The CI shows the coverage in the log and in the
summary of the Actions run and fails if it drops below 97 %
(`--cov-fail-under=97` in `.github/workflows/tests.yml`).

## Releases

Changes are listed in [`CHANGELOG.en.md`](CHANGELOG.en.md) (German: [`CHANGELOG.md`](CHANGELOG.md));
what is not yet part of a release is listed there under "Unreleased". Releases are created by the workflow
`release.yml` with the notes from the German changelog – either by a tag `vX.Y.Z` or manually under
*Actions → Release → Run workflow* (on `main`, input e.g. `0.1.0`; the tag is then created).
The version must match `manifest.json`. The Marketplace or HACS then show the version number
instead of the commit hash and offer new releases as updates.

### Pre-releases

For testing before a release, the workflow `prerelease.yml` creates a pre-release from the
current state of `main`: *Actions → Pre-release → Run workflow*, the input is the planned
next version, e.g. `0.1.0`. This results in `v0.1.0b1`, on the next run `v0.1.0b2` and so on,
with the notes from "Unreleased". No pull request is needed; `main` stays
unchanged (the version `0.1.0b1` only exists in the commit of the tag).

The Marketplace only offers pre-releases if the switch **Pre-release** of the repository
is turned on: *Settings → Devices & services → Marketplace → Syno Extended*,
enable the entity **Pre-release** there, which is disabled by default, and turn it on
([documentation](https://www.home-assistant.io/integrations/marketplace)). Everyone else keeps
getting stable releases only.
