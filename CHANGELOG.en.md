# Changelog

**Language:** [Deutsch](CHANGELOG.md) · English

All notable changes to this integration. New entries first go under
"Unreleased"; with the next release this section becomes the version number.

## Unreleased

### Development

- Validation and the check of external components are moved forward to 19:30 and 19:45
  UTC, because GitHub starts the scheduled runs five to six hours late; that way they
  begin between 0 and 4 o'clock Central European time again.
- GitHub Action `softprops/action-gh-release` v3.1.1 in the release and pre-release
  workflows (previously v3.1.0).
- Dependabot no longer proposes updates for `habluetooth`; the limit in
  `requirements_test.txt` is intended.
- The scheduled runs (validation, check of external components, Dependabot) run daily
  between 0 and 4 o'clock Central European time instead of weekly.

## 0.3.3

A notice under "Repairs" if the account lacks the permission for Download Station, entity
IDs with the name of the NAS for virtual machines, containers and projects, and no more
empty description sensor. **Notice and description sensor checked on a DS1825+, DS916+ and
DS718+; the new entity IDs only with automated tests.**

### New

- Download Station: if the account lacks the permission, Home Assistant shows a notice
  under "Repairs"; it goes away once the query works again or the entry is unloaded.

### Changed

- New entities of virtual machines, containers and projects get an entity ID that starts
  with the name of the NAS (e.g. `sensor.ds920_windows_11_status`). Entities that already
  exist keep their ID.
- The description sensor of a virtual machine is only created if the machine has a
  description; an existing sensor without a value is removed.

### Development

- GitHub Action `softprops/action-gh-release` v3.1.0 in the release and pre-release
  workflows (previously v3.0.6).

## 0.3.2

Fixes from testing on two more devices: the project status knows "Build failed", and SSDs
no longer get a bad sectors sensor. **Checked on a DS1825+ and a DS916+.**

### Fixed

- The project status sensor knows the state "Build failed" (`build_failed`); so far it
  showed "unknown" for it. Seen on a DS1825+.
- The bad sectors sensor no longer shows −1 for SSDs: if a drive reports no value, the
  sensor is not created and an existing one is removed.

### Documentation

- README: DS1825+ and DS916+ as tested devices (queries only), including login with
  2-factor authentication, several and encrypted volumes, SSDs and an expansion unit.

### Development

- `ruff` 0.17.8 for the lint check in CI (previously 0.17.6).
- GitHub Action `softprops/action-gh-release` v3.0.6 in the release and pre-release
  workflows (previously v3.0.5; maintenance release with updated dependencies).
- Tests: `habluetooth` limited to versions before 10, because the test plugin fails in
  every test with `habluetooth` 10.

## 0.3.1

More values from responses the integration already fetches: free space, details of drives
and volumes, network interfaces, load average and temperature warning. **Checked on a
DS718+ with one volume and one hard disk.**

### New

- Storage: sensor **Volume *number* free** per volume (free space, calculated from size and
  used; checked on a DS718+).
- Binary sensor **Temperature warning** on the NAS device (from `SYNO.DSM.Info`).
- Utilization: sensors per network interface (download, upload), load average (1, 5 and
  15 minutes), swap usage, memory available and memory cached (checked on a DS718+).
- Storage: file system and type per volume, model, type and size per drive, and the
  binary sensors "bad sectors above threshold" and "remaining life below threshold"
  (checked on a DS718+; DSM 7.4.1 does not report the field for the bad sectors).
- Storage: sensors bad sectors, firmware and compatibility and the binary sensor SSD per
  drive; the sensor RAID type and the binary sensors read-only and encrypted per volume
  (checked on a DS718+; the meaning of the field behind "bad sectors" is not confirmed).
  Binary sensors now only exist if the NAS reports the field
  they need; one created earlier without its field is removed.
- DSM update: attribute `reboot` on the update entity if an update was found (not yet
  checked on a NAS).
- Diagnostics: for the group Storage they list the names of the fields the NAS reports per
  volume and drive with the type of their values (no values). The API is not documented;
  this tells what a NAS really delivers.

All new values come from responses the integration already fetches; there are no
additional requests to the NAS.

## 0.3.0

New API groups of DSM itself: utilization, storage (volumes and drives) and DSM update,
plus the sensor Last boot. **Checked on a DS718+ with one volume and one drive; there is
no official documentation from Synology for the three APIs.**

### New

- API group **Utilization** (selectable, **checked on a DS718+**): sensors CPU load,
  memory usage, network download and network upload on the NAS device
  (`SYNO.Core.System.Utilization`).
- API group **Storage** (selectable, **checked on a DS718+**): status, used, size
  and usage per volume, status, SMART status and temperature per drive
  (`SYNO.Storage.CGI.Storage`, fetched every five minutes at most). The diagnostics only
  contain states.
- API group **DSM update** (selectable, **checked on a DS718+**): an update entity
  shows whether DSM found a new version (`SYNO.Core.Upgrade.Server`, searched once an
  hour at most). Installing still happens in DSM.
- Sensor **Last boot** (diagnostic) on the NAS device, calculated from the uptime
  `SYNO.DSM.Info` already delivers.

There is no official documentation from Synology for the three new APIs; the DSM account
presumably has to be an administrator. A refused group blocks neither the setup nor the
other groups.

### Documentation

- README: the tested version is now 0.2.0.
- README: utilization, storage and DSM update are checked on a DS718+ (one volume, one
  drive, no update available); the tested version is 0.3.0b1. Still unchecked: an account
  without administrator rights, an update that was found and states other than `normal`.

## 0.2.0

New API group Container Manager: containers and Compose projects as devices with status,
load and switches. **Checked on a DS718+ with one project and one container; there is no
official API documentation from Synology for Container Manager.**

### New

- API group **Container Manager** (selectable, **checked on a DS718+ with one
  container**): every container is a device below the NAS with the sensors Status, CPU
  usage, Memory used, Memory usage and Image, the switch *Running* (start and stop) and
  the button *Restart*.
  There is no official API documentation for Container Manager; the integration uses
  `SYNO.Docker.Container` and `SYNO.Docker.Container.Resource` like the DSM user interface.
  The DSM account presumably has to be an administrator. Environment variables, commands
  and labels of the containers are not read; the diagnostics only contain states and
  counts.
- Container Manager: **Compose projects** (checked on a DS718+ with one project). If the
  NAS offers `SYNO.Docker.Project`, every project is a device with the sensors Project
  status and Project containers and the switch *Project running*; the containers of a
  project hang below the project. The Compose file is not requested.

### Documentation

- Container Manager: the README and `docs/synology/container-manager-api.md` name what is
  checked on a real NAS (queries, stop, start, restart); the load of a stopped container
  is 0, not unknown.
- README: the tested version is now 0.1.0; switches, buttons and the action were checked
  with the pre-release 0.0.1b9, which has the same code.

## 0.1.0

First release: system data of the NAS and the API groups Virtual Machine Manager and
Download Station. The skeleton is taken over from the structure of UniFi Network Extended.
**So far tested on a single Synology NAS (DS718+ with DSM 7.4.1); not checked are, among
others, 2-factor authentication and shutting down a virtual machine to the end (see
"Tested devices" in the README).** The sections below also name what was fixed during the
pre-releases (0.0.1b…).

### New

- Skeleton of the integration `syno_extended`: connects a Synology NAS through the
  DSM Web API (HTTPS, login with username and password, the session is
  reused and renewed when it expires).
- Connection according to Synology's "DSM Login Web API Guide": path, version and
  request format of every API come from `SYNO.API.Info`, the login uses `SYNO.API.Auth`
  version 6 with session ID and CSRF token (`SynoToken`), and all documented
  error codes are told apart (e.g. blocked IP address, expired password,
  NAS busy).
- Accounts with 2-factor authentication: the verification code is asked for once,
  afterwards the integration logs in with the device ID that DSM issues for the trusted
  device "Home Assistant".

### Entities

- The NAS as a device with model, serial number and DSM version, and the sensors
  **Temperature**, **Installed memory** and **DSM version**.
- API group **Virtual Machine Manager**: every virtual machine as a device below the NAS
  with the sensors **Status**, **Virtual CPUs** and **Memory**, the
  switch **Power** (power on or shut down) and the button **Force power
  off**. This is the first write access of the integration to the NAS. **Powering on and "Force
  power off" are tested on a DS718+; the NAS accepted the shutdown, but the guest kept
  running in the test.** Try it on a non-critical virtual machine first.
- Virtual Machine Manager: per host the sensors **status**, **free memory** and
  **free CPU threads**, per storage **status**, **used** and **size**, each on the NAS device.
- Virtual Machine Manager: select **Autostart** per virtual machine (Off, Last state,
  On); it changes the setting in Virtual Machine Manager.
- Virtual Machine Manager: more diagnostic sensors per virtual machine (**Disk size**,
  **Storage**, **MAC address**, **Network**, **Description**), per host (**total
  memory**, **total CPU threads**) and per storage (**host**, **volume**).
- Virtual Machine Manager: usage in percent per host (**memory usage**,
  **CPU threads usage**) and per storage (**usage**).
- API group **Download Station** based on the official "Download Station Web API": on the
  NAS device the sensors **download speed**, **upload speed**, **tasks** (total, active,
  paused, finished, seeding, with error) and **version**, the buttons **pause all** and
  **resume all** and the switch **schedule** (only with an account that may manage
  Download Station). Titles, addresses and owners of the tasks are not read. **The queries, the switch,
  both buttons and the counting are checked on a DS718+ with two tasks.**
- Download Station: the action `syno_extended.add_download` creates new tasks from an
  address (HTTP, FTP, magnet, ED2K or file path), optionally with a destination folder.
  The address is only passed on to the NAS and neither stored nor logged. For this the
  integration now requests `SYNO.DownloadStation.Task` in version 3 if the NAS offers it.
  **Checked on a DS718+ with an HTTPS address and a destination folder.**

### Setup

- Setup in the user interface (host, port, username, password, SSL verification), plus
  *Reconfigure*, re-authentication when the password is invalid and the option
  *Update interval*.
- New step **API groups** after a successful login, during initial setup and with
  *Reconfigure*: the groups **Download Station** and **Virtual Machine Manager** can be
  turned on or off. Only groups whose package is installed on the NAS are offered.

### Fixed

- Setup failed on a real NAS with "Failed to connect": after the successful login, DSM
  rejected the first query with error code 119 (invalid session). Session ID and CSRF token
  (`SynoToken`) are now in the URL, as in the examples of the guide, instead of in the
  request body. Rejected logins are also written to the debug log with their reason.
- Virtual Machine Manager: if the NAS refuses one of the three lists (virtual machines,
  hosts, storages), the others are still read. Until now an error for the virtual machines
  (on a real NAS: error code 402) also blocked hosts and storages. The lists are now
  fetched one after the other instead of at the same time; which list fails with which
  error code is written once as a warning to the log and to the diagnostics.
- Virtual Machine Manager: if the NAS refuses all three lists, the warning was written to
  the log again at every update (three times per minute). It now appears once, until the
  list works again.
- Fixed the warning of Home Assistant 2026.12 about the deprecated unpacking of
  `DeviceInfo` when the NAS device is created.
- Virtual Machine Manager: after powering on, the NAS first reports the state
  "preparing"; the switch still showed the machine as off. The state now counts as
  switched on, like "booting".
- Virtual Machine Manager: after the switch, the button or the autostart select, the state
  is fetched once more after 10 seconds. Until now the new state often only appeared at the
  next regular update, because the NAS still reports the old one right after the request.
- Virtual Machine Manager: powering on reported the error "is already powered on" (error
  code 904) although the machine was started by it. On a real NAS the power-on request
  only answers after many seconds; if the caller gives up before that and repeats it, the
  second request hits the machine that is already starting. A machine that already is in
  the requested state now counts as success (also when turning off, error code 907).
- Download Station: on a real NAS Download Station rejected all queries with "no
  permission" (error code 105). For Download Station the integration now also logs in
  with the session name `DownloadStation`, as the "Download Station Web API" requires;
  all other APIs keep using the general session.
- If the account only lacks the permission for Download Station or Virtual Machine
  Manager, Home Assistant no longer asks for a new login. The entities of the group
  become unavailable and the reason is in the log.
- Download Station: the queries are now sent to the NAS as GET with all parameters in the
  URL, as the "Download Station Web API" shows. Before, the parameters were in the body of
  a POST request; a real NAS kept rejecting Download Station with error code 105 even
  with a session of its own. The login stays a POST request so that the password is not
  part of the URL.
- The message about a missing permission for Download Station now says what the NAS
  refused (the login of the session or API and method) and with which error code.

### Development

- Workflows for tests (`pytest`, `ruff`), validation (`hassfest`, HACS), releases,
  pre-releases and the weekly check of external components; Dependabot.
- Tests for the API client, config flow, setup, sensors, diagnostics, icons and
  the consistency of the German and English documentation.

### Documentation

- README: first tested device (DS718+ with DSM 7.4.1) and the requirement that Virtual
  Machine Manager must be set up on the NAS (otherwise error code 402), plus the note that
  shutting down with the switch depends on the guest system.
- README and changelog in German and English, development rules in `CLAUDE.md`.
- Own compilation on the API of Container Manager (`SYNO.Docker.*`) in
  `docs/synology/container-manager-api.md` (in German): APIs, methods, fields, states,
  error codes and open questions. Synology does not document this API; the information
  comes from open-source clients and blog posts, cross-checked with Synology's Developer
  Center and release notes, and is not checked on any NAS. Not implemented in the
  integration yet.
- Index of the official Synology developer documentation in `docs/synology/` (list of
  documents, `SYNO.*` APIs with document and page, source URLs) and the script
  `tools/fetch_synology_docs.py`, which downloads the documents locally. The documents
  themselves are copyrighted and are not added to the repository.
