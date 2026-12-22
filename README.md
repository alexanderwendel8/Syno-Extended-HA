# Syno Extended für Home Assistant

**Sprache:** Deutsch · [English](README.en.md)

[![Tests](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/tests.yml/badge.svg)](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/tests.yml) [![Validate](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/validate.yml/badge.svg)](https://github.com/alexanderwendel8/Syno-Extended-HA/actions/workflows/validate.yml)

Custom Integration für Home Assistant, die ein Synology NAS über die
**DSM Web API** anbindet. Einrichtung und Konfiguration erfolgen vollständig
über die Oberfläche von Home Assistant.

> **Status:** frühe Version. Die Integration ist bisher **an einem
> einzigen Synology NAS getestet** (siehe [Getestete Geräte](#getestete-geräte)).

**Was die Integration bisher bietet:**
- Das **NAS als Gerät** mit Modell, Seriennummer und DSM-Version
- Die Sensoren **Temperatur**, **Installierter Arbeitsspeicher** und **DSM-Version**
- **Virtual Machine Manager** (wählbar): jede virtuelle Maschine als Gerät mit Status,
  Schalter zum Ein- und Ausschalten, Knopf *Ausschalten erzwingen* und Auswahl
  *Autostart*, dazu Hosts und Speicher des Clusters mit Auslastung
- **Container Manager** (wählbar): jeder Container als
  Gerät mit Status, CPU- und Arbeitsspeicherauslastung, Schalter zum Starten und Stoppen
  und Knopf *Neu starten*; Compose-Projekte als Gerät mit Status und Schalter

## Getestete Geräte

Getestet an drei Geräten:

| Umgebung | Version |
|---|---|
| Home Assistant | 2026.12.0 (Home Assistant OS 18.4) |
| Syno Extended | 0.3.1b3 (Abfragen, DS718+) sowie 0.3.1, 0.3.2b1 und 0.3.3b1 (Abfragen, DS1825+ und DS916+); Schalter, Knöpfe und Aktion mit den Vorabversionen 0.0.1b9 (Virtual Machine Manager, Download Station), 0.2.0b1 (Container) und 0.2.0b2 (Projekte) |
| Synology DS718+ | DSM 7.4.1-90080 Update 2, Virtual Machine Manager mit einem Host und einer virtuellen Maschine, Download Station 4.1-5012 mit zwei Aufgaben, Container Manager mit einem Projekt und einem Container, ein Volume und ein Laufwerk |
| Synology DS1825+ | DSM 7.4.1-90080 Update 2, drei verschlüsselte Volumes, acht Laufwerke (davon drei SSDs, eine unbenutzt), Virtual Machine Manager mit sechs virtuellen Maschinen, Container Manager mit 13 Projekten und 27 Containern; nur Abfragen |
| Synology DS916+ | DSM 7.4.1-90080 Update 2, Anmeldung mit 2-Faktor-Authentifizierung, zwei Volumes, acht Laufwerke (vier davon in einer Erweiterungseinheit DX513, zwei SSDs), Virtual Machine Manager mit sechs virtuellen Maschinen, Download Station 4.1-5012 mit 16 Aufgaben, Container Manager mit einem Container; nur Abfragen |

Geprüft sind Einrichtung, Systemsensoren, die Entitäten für Virtual Machine Manager,
Einschalten, *Ausschalten erzwingen* und die Auswahl *Autostart* (Aus, Letzter Zustand),
dazu von Download Station die Abfragen, der Schalter *Zeitplan*, die Aktion
*Download hinzufügen* mit einer HTTPS-Adresse, die Knöpfe *alle pausieren* und
*alle fortsetzen* sowie die Zählung von bis zu zwei Aufgaben (wartend, pausiert, lädt,
abgeschlossen), und von Container Manager die Abfragen eines Containers, der Schalter
*Gestartet* (Stoppen und Starten), der Knopf *Neu starten* sowie ein Projekt mit einem
Container (Abfragen, Stoppen und Starten). Schalter, Knöpfe und die Aktion sind nur an
der DS718+ geprüft; an der DS1825+ und der DS916+ wurden nur Einrichtung und Abfragen
angesehen.
Nicht geprüft sind von Download Station die Zustände
„Seeding“ und „Fehler“ und andere Adressarten als HTTPS, von Container Manager andere
Zustände als „Läuft“ und „Beendet“, mehrere Container, abgelehnte Aktionen, ein Konto
ohne Administratorrechte und der Projektzustand „Fehler“.

## Voraussetzungen

- Home Assistant 2025.8.0 oder neuer
- Synology NAS mit DSM 7, über **HTTPS** erreichbar (Standard-Port 5001).
  HTTP wird nicht unterstützt, weil das Passwort übertragen wird.
- Ein DSM-Konto; empfohlen ist ein eigenes Konto für Home Assistant. Konten mit
  2-Faktor-Authentifizierung werden unterstützt.

## Installation

1. Im Marketplace bzw. in HACS dieses Repository als benutzerdefiniertes Repository
   vom Typ *Integration* hinzufügen: `https://github.com/alexanderwendel8/Syno-Extended-HA`
2. **Syno Extended** installieren und Home Assistant neu starten.

Alternativ den Ordner `custom_components/syno_extended` von Hand nach
`<config>/custom_components/` kopieren und Home Assistant neu starten.

## Einrichtung

*Einstellungen → Geräte & Dienste → Integration hinzufügen → Syno Extended*

| Feld | Hinweis |
|---|---|
| Host | Hostname, IPv4- oder IPv6-Adresse des NAS, ohne `https://` |
| Port | Standard 5001 (HTTPS-Port von DSM) |
| Benutzername | DSM-Konto |
| Passwort | wird verdeckt angezeigt und nie vorausgefüllt |
| SSL-Zertifikat prüfen | nur bei selbstsigniertem Zertifikat ausschalten |

Verwendet das Konto 2-Faktor-Authentifizierung, fragt ein zweiter Schritt einmalig
nach dem Bestätigungscode. DSM merkt sich Home Assistant danach als
vertrauenswürdiges Gerät („Home Assistant“), sodass spätere Anmeldungen keinen
Code brauchen. Entfernt man das Gerät in DSM, fragt Home Assistant erneut nach
Passwort und Code.

Nach erfolgreicher Anmeldung folgt der Schritt **API-Gruppen**: Dort wählt man, welche
Gruppen der DSM Web API Home Assistant nutzen soll. Angeboten werden nur Gruppen, deren
API das NAS meldet (bei Paketen: deren Paket installiert ist); gibt es keine, entfällt der Schritt. Derselbe Dialog
erscheint bei *Neu konfigurieren*, vorbelegt mit der bisherigen Auswahl.

| API-Gruppe | Paket | Stand |
|---|---|---|
| Container Manager | Container Manager (früher Docker) | Entitäten siehe [Container Manager](#container-manager) |
| Download Station | Download Station | Entitäten siehe [Download Station](#download-station) |
| Virtual Machine Manager | Virtual Machine Manager | Entitäten siehe [Virtual Machine Manager](#virtual-machine-manager) |
| Auslastung (CPU, Arbeitsspeicher, Netzwerk) | keins, DSM selbst | Entitäten siehe [Auslastung](#auslastung); an einer DS718+ geprüft |
| Speicher (Volumes und Laufwerke) | keins, DSM selbst | Entitäten siehe [Speicher](#speicher); an einer DS718+ geprüft |
| DSM-Aktualisierung | keins, DSM selbst | Entität siehe [DSM-Aktualisierung](#dsm-aktualisierung); an einer DS718+ geprüft |

Die allgemeinen Systeminformationen (Modell, Seriennummer, DSM-Version, Temperatur)
werden immer gelesen und sind keine Gruppe.

Je NAS entsteht ein Eintrag; die Seriennummer verhindert, dass dasselbe NAS
doppelt eingerichtet wird. Host, Port, Zugangsdaten und SSL-Prüfung lassen sich
später über *⋮ → Neu konfigurieren* ändern. Wird das Passwort ungültig, fragt
Home Assistant nach dem neuen.

## Entitäten

| Entität | Typ | Hinweis |
|---|---|---|
| Temperatur | Sensor | Systemtemperatur in °C |
| Installierter Arbeitsspeicher | Sensor (Diagnose) | in MiB |
| DSM-Version | Sensor (Diagnose) | z. B. `DSM 7.2.2-72806 Update 4` |
| Temperaturwarnung | Binärsensor | an, wenn DSM vor der Systemtemperatur warnt; noch nicht im Zustand „an“ geprüft |
| Letzter Start | Sensor (Diagnose) | Zeitpunkt, berechnet aus der Laufzeit des NAS; ändert sich erst bei mehr als zwei Minuten Abweichung |

Die Entitäts-IDs beginnen mit dem Namen des NAS, auch bei virtuellen Maschinen, Containern
und Projekten (z. B. `sensor.ds920_windows_11_status`). So bleiben gleichnamige Objekte auf
mehreren NAS unterscheidbar. Entitäten, die eine Version bis 0.3.2 angelegt hat, behalten
ihre bisherige ID ohne den Namen des NAS.

### Auslastung

Mit der API-Gruppe **Auslastung** zeigt das NAS-Gerät, was auch der Ressourcen-Monitor
von DSM zeigt. **An einer DS718+ geprüft (ein Volume, ein Laufwerk, kein Update vorhanden).** Für `SYNO.Core.System.Utilization` gibt es
keine offizielle API-Dokumentation von Synology; das DSM-Konto muss voraussichtlich
Administrator sein. Fehlt die Berechtigung, sind die Entitäten nicht verfügbar, alles
andere läuft weiter.

| Entität | Typ | Hinweis |
|---|---|---|
| CPU-Auslastung | Sensor | in %, Summe aus Benutzer-, System- und sonstiger Last |
| Arbeitsspeicherauslastung | Sensor | in % |
| Netzwerk-Download | Sensor | alle Netzwerkschnittstellen zusammen; Anzeige in MB/s |
| Netzwerk-Upload | Sensor | alle Netzwerkschnittstellen zusammen; Anzeige in MB/s |
| Netzwerk *Schnittstelle* Download | Sensor | je Netzwerkschnittstelle, z. B. `eth0`; Anzeige in MB/s |
| Netzwerk *Schnittstelle* Upload | Sensor | je Netzwerkschnittstelle; Anzeige in MB/s |
| Lastdurchschnitt (1 min), (5 min), (15 min) | Sensor | Lastdurchschnitt des Systems |
| Swap-Auslastung | Sensor | in % |
| Verfügbarer Arbeitsspeicher | Sensor | Anzeige in MiB |
| Arbeitsspeicher im Cache | Sensor | Anzeige in MiB |

Die Sensoren je Schnittstelle, Lastdurchschnitt, Swap und die beiden Arbeitsspeicher-Werte
sind an einer DS718+ geprüft.

### Speicher

Mit der API-Gruppe **Speicher** bekommt das NAS-Gerät Sensoren je Volume und je Laufwerk.
**An einer DS718+ geprüft (ein Volume, ein Laufwerk, kein Update vorhanden).** Für `SYNO.Storage.CGI.Storage` gibt es keine offizielle
API-Dokumentation von Synology; das DSM-Konto muss voraussichtlich Administrator sein.
Abgerufen wird höchstens alle fünf Minuten. Die Zustände erscheinen so, wie DSM sie
meldet (z. B. `normal`), weil es keine dokumentierte Liste gibt. Seriennummern der
Laufwerke werden nicht ausgelesen; die Diagnosedaten enthalten nur Zustände.

| Entität | Typ | Hinweis |
|---|---|---|
| Volume *Nummer* Status | Sensor | z. B. `normal` |
| Volume *Nummer* belegt | Sensor | Anzeige in GiB |
| Volume *Nummer* frei | Sensor | Anzeige in GiB, berechnet aus Größe und belegt |
| Volume *Nummer* Größe | Sensor (Diagnose) | Anzeige in GiB |
| Volume *Nummer* Belegung | Sensor | in %, berechnet aus belegt und Größe |
| *Laufwerk* Status | Sensor | z. B. `normal`; *Laufwerk* ist der Name aus DSM, z. B. `Drive 1` |
| *Laufwerk* SMART-Status | Sensor (Diagnose) | z. B. `normal` |
| *Laufwerk* Temperatur | Sensor | in °C |
| Volume *Nummer* Dateisystem | Sensor (Diagnose) | z. B. `btrfs` |
| Volume *Nummer* Typ | Sensor (Diagnose) | Art des Volumes, wie DSM sie meldet |
| *Laufwerk* Modell | Sensor (Diagnose) | Modellbezeichnung |
| *Laufwerk* Typ | Sensor (Diagnose) | z. B. `SATA` |
| *Laufwerk* Größe | Sensor (Diagnose) | Anzeige in TB |
| *Laufwerk* Firmware | Sensor (Diagnose) | Firmware-Version |
| *Laufwerk* Kompatibilität | Sensor (Diagnose) | Kompatibilitätsstatus, wie DSM ihn meldet |
| *Laufwerk* fehlerhafte Sektoren | Sensor | Anzahl (Feld `unc`; die Bedeutung ist nicht dokumentiert); entsteht nicht für Laufwerke, die keinen Wert melden (SSDs melden −1) |
| Volume *Nummer* RAID-Typ | Sensor (Diagnose) | wie DSM ihn meldet |
| Volume *Nummer* schreibgeschützt | Binärsensor | an, wenn das Volume nicht beschreibbar ist |
| Volume *Nummer* verschlüsselt | Binärsensor (Diagnose) | an bei einem verschlüsselten Volume |
| *Laufwerk* SSD | Binärsensor (Diagnose) | an bei einer SSD |
| *Laufwerk* defekte Sektoren über Schwellwert | Binärsensor | an, wenn DSM mehr defekte Sektoren zählt als der in DSM eingestellte Schwellwert; DSM 7.4.1 auf einer DS718+ meldet das Feld nicht |
| *Laufwerk* Restlebensdauer unter Schwellwert | Binärsensor | an, wenn die Restlebensdauer (SSD) unter dem in DSM eingestellten Schwellwert liegt |

Binärsensoren entstehen nur, wenn das NAS das zugehörige Feld meldet; das hängt von der
DSM-Version ab. Volume frei, Dateisystem und Typ, Modell, Typ und Größe der Laufwerke und
der Binärsensor Restlebensdauer sowie Firmware, Kompatibilität, RAID-Typ,
schreibgeschützt, verschlüsselt und SSD sind an einer DS718+ geprüft (ein Volume, eine
Festplatte ohne Fehler). Der Sensor fehlerhafte Sektoren zeigt dort 0; ob das Feld `unc`
wirklich die fehlerhaften Sektoren zählt, ist **nicht bestätigt**, weil ein Laufwerk mit
Fehlern zum Vergleich fehlt. An einer DS1825+ und einer DS916+ (mehrere Volumes,
verschlüsselte Volumes, SSDs, Erweiterungseinheit) liefern die Abfragen plausible Werte;
dort melden Festplatten 0 und SSDs −1 fehlerhafte Sektoren.

### DSM-Aktualisierung

Mit der API-Gruppe **DSM-Aktualisierung** zeigt eine Update-Entität, ob DSM eine neue
Version für sich gefunden hat. **An einer DS718+ geprüft (ein Volume, ein Laufwerk, kein Update vorhanden).** Für
`SYNO.Core.Upgrade.Server` gibt es keine offizielle API-Dokumentation von Synology; das
DSM-Konto muss voraussichtlich Administrator sein. Gesucht wird höchstens einmal je
Stunde. Installiert wird die Aktualisierung in DSM, nicht aus Home Assistant.

| Entität | Typ | Hinweis |
|---|---|---|
| DSM-Aktualisierung | Update | installierte und gefundene DSM-Version; bei einem gefundenen Update nennt das Attribut `reboot`, was DSM zum nötigen Neustart meldet (noch nicht geprüft) |

### Virtual Machine Manager

Nur mit eingeschalteter API-Gruppe *Virtual Machine Manager*. Grundlage ist der offizielle
„Virtual Machine Manager API Guide“ von Synology. Den Schalter zuerst an einer
unkritischen virtuellen Maschine ausprobieren.

**Voraussetzung:** Virtual Machine Manager muss auf dem NAS nicht nur installiert, sondern
auch eingerichtet sein (Assistent beim ersten Öffnen des Pakets in DSM, der den Cluster mit
Host und Speicher anlegt). Ohne Einrichtung lehnt das NAS alle Abfragen mit Fehlercode 402
ab; die Integration schreibt das als Warnung ins Protokoll und legt keine Entitäten an.
Nach der Einrichtung erscheinen sie beim nächsten Abruf von selbst.

Das Ausschalten über den Schalter ist ein geordnetes Herunterfahren und wirkt nur, wenn das
Gastsystem darauf reagiert (z. B. mit installiertem Synology Guest Tool). Im Test lief die
Maschine danach weiter; *Ausschalten erzwingen* schaltet sie in jedem Fall aus.

Jede virtuelle Maschine ist ein eigenes Gerät unterhalb des NAS:

| Entität | Typ | Hinweis |
|---|---|---|
| Status | Sensor | z. B. Läuft, Ausgeschaltet, Startet, Fährt herunter, Abgestürzt |
| Eingeschaltet | Schalter | Ein: einschalten. Aus: herunterfahren (das Gastsystem fährt geordnet herunter) |
| Ausschalten erzwingen | Knopf | schaltet sofort aus, wie Stecker ziehen; ungespeicherte Daten gehen verloren |
| Virtuelle CPUs | Sensor (Diagnose) | Anzahl |
| Arbeitsspeicher | Sensor (Diagnose) | in MiB |
| Autostart | Auswahl (Konfiguration) | Aus, Letzter Zustand oder Ein; ändert die Einstellung in Virtual Machine Manager |
| Laufwerksgröße | Sensor (Diagnose) | alle virtuellen Laufwerke zusammen, Anzeige in GiB |
| Speicherort | Sensor (Diagnose) | Name des VMM-Speichers |
| MAC-Adresse | Sensor (Diagnose) | bei mehreren Netzwerkkarten durch Komma getrennt |
| Netzwerk | Sensor (Diagnose) | Netzwerkgruppe(n) der Netzwerkkarten |
| Beschreibung | Sensor (Diagnose) | Beschreibung aus Virtual Machine Manager; entsteht nur für Maschinen mit Beschreibung (eine später ergänzte erscheint nach dem Neuladen der Integration) |

Hosts und Speicher des Clusters sind Sensoren am NAS-Gerät; der Name des Hosts bzw.
Speichers steht im Entitätsnamen:

| Entität | Typ | Hinweis |
|---|---|---|
| VMM-Host *Name* Status | Sensor | Läuft, Nicht erreichbar, Netzwerkwarnung, Steuerung nicht verfügbar |
| VMM-Host *Name* freier Arbeitsspeicher | Sensor | in MiB |
| VMM-Host *Name* freie CPU-Threads | Sensor | Anzahl |
| VMM-Host *Name* Arbeitsspeicher-Auslastung | Sensor | in %, berechnet aus frei und gesamt |
| VMM-Host *Name* CPU-Threads-Auslastung | Sensor | in %, Anteil der von virtuellen Maschinen belegten Threads |
| VMM-Host *Name* Arbeitsspeicher gesamt | Sensor (Diagnose) | in MiB |
| VMM-Host *Name* CPU-Threads gesamt | Sensor (Diagnose) | Anzahl |
| VMM-Speicher *Name* Status | Sensor | z. B. Online, Beeinträchtigt, Voll |
| VMM-Speicher *Name* belegt | Sensor | Anzeige in GiB |
| VMM-Speicher *Name* Größe | Sensor (Diagnose) | Anzeige in GiB |
| VMM-Speicher *Name* Belegung | Sensor | in %, berechnet aus belegt und Größe |
| VMM-Speicher *Name* Host | Sensor (Diagnose) | Host, auf dem der Speicher liegt |
| VMM-Speicher *Name* Volume | Sensor (Diagnose) | z. B. `/volume1` |

Neue virtuelle Maschinen, Hosts und Speicher erscheinen beim nächsten Abruf von selbst.
Wird eine virtuelle Maschine in Virtual Machine Manager gelöscht, verschwindet ihr Gerät
mit allen Entitäten; wird sie umbenannt, ändert sich der Gerätename (ein selbst vergebener
Name bleibt). Lehnt Virtual Machine Manager eine Aktion ab, zeigt Home Assistant den Grund
mit dem Fehlercode an, zum Beispiel zu wenig Arbeitsspeicher auf dem Host.

### Container Manager

Nur mit eingeschalteter API-Gruppe *Container Manager*. **Abfragen, Schalter und Knopf sind an
einer DS718+ mit einem Container geprüft (siehe „Getestete Geräte“).** Für Container Manager hat Synology keine API-Dokumentation veröffentlicht;
die Integration nutzt die Schnittstelle, die auch die Oberfläche von DSM verwendet
(`SYNO.Docker.Container`, siehe
[`docs/synology/container-manager-api.md`](docs/synology/container-manager-api.md)). Sie
kann sich mit einer neuen Version von Container Manager ändern.

**Voraussetzung:** Das DSM-Konto muss voraussichtlich zur Gruppe der Administratoren
gehören. Reicht die Berechtigung nicht, sind die Entitäten nicht verfügbar und der Grund
steht im Protokoll.

Jeder Container ist ein eigenes Gerät unterhalb des NAS, benannt nach dem Container.
Umgebungsvariablen, Befehle und Labels der Container liest die Integration nicht aus.

| Entität | Typ | Hinweis |
|---|---|---|
| Status | Sensor | Läuft, Beendet, Startet neu, Pausiert, Erstellt, Defekt oder Gestoppt |
| CPU-Auslastung | Sensor | in %; 0, solange der Container nicht läuft |
| Belegter Arbeitsspeicher | Sensor | Anzeige in MiB; 0, solange der Container nicht läuft |
| Arbeitsspeicherauslastung | Sensor | in %; 0, solange der Container nicht läuft |
| Image | Sensor (Diagnose) | z. B. `pihole/pihole:latest` |
| Gestartet | Schalter | startet und stoppt den Container |
| Neu starten | Knopf | startet den Container neu |

#### Projekte

**An einer DS718+ mit einem Projekt geprüft.** Meldet das NAS die Schnittstelle für Compose-Projekte
(`SYNO.Docker.Project`; das ältere Paket „Docker“ hat sie nicht), ist jedes Projekt ein
eigenes Gerät unterhalb des NAS. Die Container eines Projekts hängen dann unter dem
Projekt statt direkt unter dem NAS. Die Compose-Datei ruft die Integration nicht ab.

| Entität | Typ | Hinweis |
|---|---|---|
| Projektstatus | Sensor | Läuft, Gestoppt, Fehler oder Erstellung fehlgeschlagen; andere Zustände erscheinen als unbekannt |
| Projekt-Container | Sensor (Diagnose) | Anzahl der Container des Projekts |
| Projekt gestartet | Schalter | startet und stoppt das Projekt; bei „Fehler“ ist er aus |

Die Namen beginnen mit „Projekt“, weil ein Projekt oft wie sein Container heißt. Nach dem
Stoppen oder Starten eines Projekts folgt der Zustand seiner Container einige Sekunden
später.

Neue Container und Projekte erscheinen beim nächsten Abruf von selbst. Ein gelöschtes
Projekt verliert sein Gerät; seine Container hängen danach wieder unter dem NAS. Wird ein Container gelöscht
oder umbenannt, verschwindet sein Gerät mit allen Entitäten; unter dem neuen Namen
entsteht ein neues Gerät. Starten, Stoppen und Neustarten dauern so lange, wie der
Container dafür braucht (bis zu zwei Minuten). Lehnt Container Manager eine Aktion ab,
zeigt Home Assistant den Fehlercode an.

### Download Station

Nur mit eingeschalteter API-Gruppe *Download Station*. Grundlage ist die offizielle
„Download Station Web API“ von Synology. **Abfragen, der Schalter
*Zeitplan*, beide Knöpfe und die Zählung sind an einer DS718+ mit zwei Aufgaben geprüft
(siehe „Getestete Geräte“).**

**Voraussetzung:** Das DSM-Konto braucht die Anwendungsberechtigung für Download Station
(DSM: *Systemsteuerung → Benutzer und Gruppe → Konto bearbeiten → Anwendungen*). Fehlt
sie, sind die Entitäten nicht verfügbar, der Grund steht im Protokoll und Home Assistant
zeigt unter *Einstellungen → Reparaturen* einen Hinweis, bis die Berechtigung erteilt oder
die Gruppe abgewählt ist.

Alle Entitäten gehören zum NAS-Gerät. Gezählt werden die Aufgaben, die das DSM-Konto in
Download Station sieht. Titel, Adressen und Besitzer der Aufgaben liest die Integration
nicht aus.

| Entität | Typ | Hinweis |
|---|---|---|
| Download Station Download-Geschwindigkeit | Sensor | alle Aufgaben zusammen, ohne eMule; Anzeige in MB/s |
| Download Station Upload-Geschwindigkeit | Sensor | alle Aufgaben zusammen, ohne eMule; Anzeige in MB/s |
| Download Station Aufgaben | Sensor | Anzahl aller Aufgaben |
| Download Station aktive Aufgaben | Sensor | wartend, ladend, wird abgeschlossen, Hash-Prüfung, wird entpackt |
| Download Station pausierte Aufgaben | Sensor | Anzahl |
| Download Station abgeschlossene Aufgaben | Sensor | Anzahl |
| Download Station Aufgaben im Seeding | Sensor | Anzahl |
| Download Station Aufgaben mit Fehler | Sensor | Anzahl, z. B. defekter Link oder volles Laufwerk |
| Download Station Version | Sensor (Diagnose) | z. B. `3.2-2269` |
| Download Station alle pausieren | Knopf | pausiert alle wartenden, ladenden und seedenden Aufgaben |
| Download Station alle fortsetzen | Knopf | setzt alle pausierten Aufgaben fort |
| Download Station Zeitplan | Schalter (Konfiguration) | schaltet den Download-Zeitplan ein oder aus; nur mit einem Konto, das Download Station verwalten darf |

Lehnt Download Station eine Aktion für einzelne Aufgaben ab, zeigt Home Assistant die
Anzahl und den Fehlercode an.

#### Aktion „Download hinzufügen“

Die Aktion `syno_extended.add_download` legt in Download Station neue Aufgaben an.
**An einer DS718+ mit einer HTTPS-Adresse und Zielordner geprüft.** Download Station sollte
in DSM einmal geöffnet und eingerichtet sein; im Test blieb die erste Aufgabe vorher auf
„wartend“ stehen. Ohne Feld `destination` braucht Download Station ein Standardziel in
seinen Einstellungen, sonst lehnt es mit Fehlercode 406 ab.

| Feld | Pflicht | Hinweis |
|---|---|---|
| `url` | ja | HTTP-, FTP-, Magnet- oder ED2K-Link oder der Pfad einer Datei in einem freigegebenen Ordner; mehrere Adressen durch Kommas getrennt |
| `destination` | nein | Zielordner, beginnend mit dem Namen eines freigegebenen Ordners, ohne Volume, z. B. `downloads/filme` (nicht `/volume1/downloads/filme`); leer: der Standardordner von Download Station |
| `config_entry_id` | nein | das NAS; nur nötig bei mehr als einem NAS mit Download Station |

```yaml
action: syno_extended.add_download
data:
  url: https://example.com/datei.iso
  destination: downloads/iso
```

Die Adresse wird nur an das NAS weitergereicht; die Integration speichert und
protokolliert sie nicht. Sie steht aber wie jede Aktion mit ihren Daten in Automationen,
Skripten und deren Ablaufprotokollen von Home Assistant. Zugangsdaten für die Quelle und
das Hochladen von Dateien (z. B. Torrent-Dateien) unterstützt die Aktion nicht.

Nimmt Download Station den Download nicht an, zeigt Home Assistant den Fehlercode, zum
Beispiel 401 (Höchstzahl an Aufgaben erreicht), 402 (Ziel verweigert), 403 (Ziel existiert
nicht) oder 406 (kein Standardziel). Die Aktion braucht Download Station mit Version 3 der
API `SYNO.DownloadStation.Task`.

## Symbole

Das Integrationslogo liegt unter `custom_components/syno_extended/brand/` und
wird ab Home Assistant 2026.3 für die Integration und ihre Geräte angezeigt
(ältere Versionen zeigen einen Platzhalter). Es ist ein eigenes Motiv und nicht
das Logo von Synology. Die Entitäts-Icons sind in `icons.json` hinterlegt.

## Aktualisierung und Optionen

Die DSM Web API bietet keine Push-Benachrichtigungen. Die Integration fragt die
Daten daher regelmäßig ab. Unter *⋮ → Optionen* einstellbar:

| Option | Standard | Hinweis |
|---|---|---|
| Abrufintervall | 60 s | min. 30 s; gilt auch für Virtual Machine Manager (drei Anfragen je Abruf) und Container Manager (zwei bis drei Anfragen je Abruf) und Auslastung (eine Anfrage). Speicher wird höchstens alle fünf Minuten abgerufen, die DSM-Aktualisierung höchstens einmal je Stunde |

Der Verbindungsaufbau folgt dem „DSM Login Web API Guide“ von Synology: Die
Integration fragt zuerst ab, wo die benötigten APIs liegen und welche Versionen
das NAS unterstützt (`SYNO.API.Info`), meldet sich dann an (`SYNO.API.Auth`,
Version 6) und schickt Sitzungs-ID und CSRF-Token (`SynoToken`) mit jeder
Anfrage mit. Die Sitzung wird weiterverwendet; läuft sie ab, meldet sich die
Integration selbst neu an, beim Entladen meldet sie sich ab.

## Speicherung der Zugangsdaten

Die Daten werden – wie bei allen Core-Integrationen – im Config Entry von
Home Assistant gespeichert (`<config>/.storage/core.config_entries`), nicht in
der `configuration.yaml`. Zusätzlich gilt:

- Das Passwort wird im UI als verdecktes Feld angezeigt und nie vorausgefüllt.
- Passwort, Benutzername, Host, Seriennummer und Geräte-ID werden in Diagnosedaten
  geschwärzt und nicht geloggt.
- Passwort und Bestätigungscode werden im Request-Body gesendet, nicht in der URL.
  Sitzungs-ID und CSRF-Token (`SynoToken`) stehen in der URL, weil DSM sie dort erwartet.
- Der Bestätigungscode der 2-Faktor-Authentifizierung wird nicht gespeichert,
  nur die Geräte-ID, die DSM dafür ausstellt. Sie lässt sich in DSM widerrufen.
- SSL-Prüfung ist standardmäßig aktiviert.

Schütze das `.storage`-Verzeichnis und deine Backups entsprechend
(Backups von Home Assistant lassen sich verschlüsseln).

## Entwicklung

Bei jedem Push und Pull Request laufen auf GitHub automatisch:
- **Tests:** `pytest` mit Python 3.13 und 3.14 (ältere und aktuelle
  Home-Assistant-Versionen) sowie `ruff` (Lint und Formatierung)
- **Validate:** `hassfest` (Prüfung durch Home Assistant) und die HACS-Prüfung

Die verwendeten GitHub Actions sind auf einen Commit-SHA mit der Version als Kommentar
festgelegt. [Dependabot](.github/dependabot.yml) prüft täglich in der Nacht auf neue Versionen und
schlägt Updates als Pull Request vor.

Zusätzlich prüft der Workflow [`update-check.yml`](.github/workflows/update-check.yml)
jede Nacht alle externen Komponenten und legt für jede veraltete Komponente ein Issue mit
dem Label `aktualisierung` an:
- **GitHub Actions** in `.github/workflows` (neues Release)
- **Python-Pakete**, die in `requirements_test.txt` oder den Workflows fest gepinnt sind
  (zum Beispiel `ruff`, `pytest-homeassistant-custom-component`)
- **Home Assistant:** neues Monatsrelease gegenüber der im README getesteten Version und
  eine höhere Python-Mindestversion als in der Test-Matrix

Ist die Komponente wieder aktuell, schließt der Workflow das Issue selbst. Die Prüfungen stehen
in [`.github/scripts/check_updates.py`](.github/scripts/check_updates.py); lokal zeigt
`python .github/scripts/check_updates.py --dry-run` das Ergebnis, ohne Issues zu ändern.

Alle HTTP-Aufrufe laufen über `custom_components/syno_extended/api.py`
(siehe `CLAUDE.md`).

Unter [`docs/synology/`](docs/synology/README.md) liegt ein Index der offiziellen
Synology-Entwicklerdokumentation: Dokumentliste, alle `SYNO.*`-APIs mit Dokument und Seite
sowie die Quell-URLs. Die Dokumente selbst sind urheberrechtlich geschützt und nicht Teil des
Repositorys; `python3 tools/fetch_synology_docs.py` lädt sie lokal nach `docs/synology/`
(von Git ignoriert).

```bash
pip install -r requirements_test.txt
pytest
```

README und Changelog gibt es auf Deutsch (`README.md`, `CHANGELOG.md`) und Englisch
(`README.en.md`, `CHANGELOG.en.md`). Beide Fassungen werden gemeinsam gepflegt: Jede Änderung
kommt in beide Dateien, mit demselben Aufbau. Ein Test (`tests/test_docs.py`) prüft, dass
Überschriften und Changelog-Einträge übereinstimmen.

### Testabdeckung

Die Abdeckung (Zeilen und Zweige) misst `pytest-cov`, das mit
`pytest-homeassistant-custom-component` installiert wird. Die Einstellungen stehen in
`pyproject.toml` (`[tool.coverage.*]`), der Aufruf folgt der
[Entwickler-Doku von Home Assistant](https://github.com/home-assistant/developers.home-assistant/blob/master/docs/development_testing.md):

```bash
pytest --cov --cov-report=term-missing
```

`Missing` nennt die nicht ausgeführten Zeilen und Zweige. Mit `--cov-report=html` entsteht
zusätzlich ein Bericht in `htmlcov/`. Die CI zeigt die Abdeckung im Log und in der
Zusammenfassung des Actions-Laufs und schlägt fehl, wenn sie unter 97 % fällt
(`--cov-fail-under=97` in `.github/workflows/tests.yml`).

## Releases

Änderungen stehen in [`CHANGELOG.md`](CHANGELOG.md) (Englisch: [`CHANGELOG.en.md`](CHANGELOG.en.md));
was noch in keinem Release ist, steht dort unter „Unreleased“. Releases erstellt der Workflow
`release.yml` mit den Notizen aus dem deutschen Changelog – entweder per Tag `vX.Y.Z` oder manuell unter
*Actions → Release → Run workflow* (auf `main`, Eingabe z. B. `0.1.0`; der Tag wird dann gesetzt).
Die Version muss zu `manifest.json` passen. Marketplace bzw. HACS zeigen dann die Versionsnummer
statt des Commit-Hashs und bieten neue Releases als Update an.

### Vorabversionen

Zum Testen vor einem Release erstellt der Workflow `prerelease.yml` eine Vorabversion vom
aktuellen Stand von `main`: *Actions → Pre-release → Run workflow*, Eingabe ist die geplante
nächste Version, z. B. `0.1.0`. Daraus entsteht `v0.1.0b1`, beim nächsten Lauf `v0.1.0b2` usw.,
mit den Notizen aus „Unreleased“. Ein Pull Request ist dafür nicht nötig; `main` bleibt
unverändert (die Version `0.1.0b1` steht nur im Commit des Tags).

Der Marketplace bietet Vorabversionen nur an, wenn beim Repository der Schalter **Pre-release**
eingeschaltet ist: *Einstellungen → Geräte & Dienste → Marketplace → Syno Extended*,
dort die standardmäßig deaktivierte Entität **Pre-release** aktivieren und einschalten
([Doku](https://www.home-assistant.io/integrations/marketplace)). Alle anderen bekommen weiter
nur stabile Releases.
