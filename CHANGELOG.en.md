# Changelog

**Language:** [Deutsch](CHANGELOG.md) · English

All notable changes to this integration. New entries first go under
"Unreleased"; with the next release this section becomes the version number.

## Unreleased

Skeleton of the integration, taken over from the structure of UniFi Network Extended.
**So far only checked with automated tests, not on a real Synology NAS.**

### New

- Skeleton of the integration `syno_extended`: connects a Synology NAS through the
  DSM Web API (HTTPS, login with username and password, the session is
  reused and renewed when it expires).

### Entities

- The NAS as a device with model, serial number and DSM version, and the sensors
  **Temperature**, **Installed memory** and **DSM version**.

### Setup

- Setup in the user interface (host, port, username, password, SSL verification), plus
  *Reconfigure*, re-authentication when the password is invalid and the option
  *Update interval*. Accounts with 2-factor authentication are not supported.

### Development

- Workflows for tests (`pytest`, `ruff`), validation (`hassfest`, HACS), releases,
  pre-releases and the weekly check of external components; Dependabot.
- Tests for the API client, config flow, setup, sensors, diagnostics, icons and
  the consistency of the German and English documentation.

### Documentation

- README and changelog in German and English, development rules in `CLAUDE.md`.
- Index of the official Synology developer documentation in `docs/synology/` (list of
  documents, `SYNO.*` APIs with document and page, source URLs) and the script
  `tools/fetch_synology_docs.py`, which downloads the documents locally. The documents
  themselves are copyrighted and are not added to the repository.
