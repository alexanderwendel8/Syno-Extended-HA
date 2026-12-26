# Changelog

**Sprache:** Deutsch · [English](CHANGELOG.en.md)

Alle nennenswerten Änderungen an dieser Integration. Neue Einträge kommen zuerst unter
„Unreleased“; beim nächsten Release wird dieser Abschnitt zur Versionsnummer.

## Unreleased

### Entwicklung

- Validierung und Prüfung externer Komponenten sind auf 19:30 und 19:45 UTC vorgezogen,
  weil GitHub die geplanten Läufe fünf bis sechs Stunden verspätet startet; so beginnen
  sie wieder zwischen 0 und 4 Uhr mitteleuropäischer Zeit.
- GitHub Action `softprops/action-gh-release` v3.1.1 in den Workflows für Releases und
  Vorabversionen (bisher v3.1.0).
- Dependabot schlägt für `habluetooth` keine Aktualisierung mehr vor; die Grenze in
  `requirements_test.txt` ist Absicht.
- Die geplanten Läufe (Validierung, Prüfung externer Komponenten, Dependabot) laufen
  täglich zwischen 0 und 4 Uhr mitteleuropäischer Zeit statt wöchentlich.

## 0.3.3

Ein Hinweis unter „Reparaturen“, wenn dem Konto die Berechtigung für Download Station
fehlt, Entitäts-IDs mit dem Namen des NAS für virtuelle Maschinen, Container und Projekte
und kein leerer Beschreibungs-Sensor mehr. **Hinweis und Beschreibungs-Sensor an einer
DS1825+, DS916+ und DS718+ geprüft; die neuen Entitäts-IDs nur mit automatischen Tests.**

### Neu

- Download Station: Fehlt dem Konto die Berechtigung, zeigt Home Assistant einen Hinweis
  unter „Reparaturen“; er verschwindet, sobald die Abfrage wieder gelingt oder der
  Eintrag entladen wird.

### Geändert

- Neue Entitäten von virtuellen Maschinen, Containern und Projekten bekommen eine
  Entitäts-ID, die mit dem Namen des NAS beginnt (z. B. `sensor.ds920_windows_11_status`).
  Bereits angelegte Entitäten behalten ihre ID.
- Der Sensor Beschreibung einer virtuellen Maschine entsteht nur noch, wenn die Maschine
  eine Beschreibung hat; ein vorhandener Sensor ohne Wert wird entfernt.

### Entwicklung

- GitHub Action `softprops/action-gh-release` v3.1.0 in den Workflows für Releases und
  Vorabversionen (bisher v3.0.6).

## 0.3.2

Korrekturen aus dem Test an zwei weiteren Geräten: Der Projektstatus kennt
„Erstellung fehlgeschlagen“, und SSDs bekommen keinen Sensor für fehlerhafte Sektoren mehr.
**An einer DS1825+ und einer DS916+ geprüft.**

### Behoben

- Der Sensor Projektstatus kennt den Zustand „Erstellung fehlgeschlagen“ (`build_failed`);
  bisher zeigte er dafür „unbekannt“. An einer DS1825+ gesehen.
- Der Sensor fehlerhafte Sektoren zeigt bei SSDs nicht mehr −1: Meldet ein Laufwerk keinen
  Wert, entsteht der Sensor nicht, ein vorhandener wird entfernt.

### Dokumentation

- README: DS1825+ und DS916+ als getestete Geräte (nur Abfragen), darunter Anmeldung mit
  2-Faktor-Authentifizierung, mehrere und verschlüsselte Volumes, SSDs und eine
  Erweiterungseinheit.

### Entwicklung

- `ruff` 0.17.8 für die Lint-Prüfung in der CI (bisher 0.17.6).
- GitHub Action `softprops/action-gh-release` v3.0.6 in den Workflows für Releases und
  Vorabversionen (bisher v3.0.5; Wartungsrelease mit aktualisierten Abhängigkeiten).
- Tests: `habluetooth` auf Versionen vor 10 begrenzt, weil das Test-Plugin mit
  `habluetooth` 10 in jedem Test scheitert.

## 0.3.1

Weitere Werte aus Antworten, die die Integration schon abruft: freier Speicher,
Laufwerks- und Volume-Details, Netzwerkschnittstellen, Lastdurchschnitt und
Temperaturwarnung. **An einer DS718+ mit einem Volume und einer Festplatte geprüft.**

### Neu

- Speicher: Sensor **Volume *Nummer* frei** je Volume (freier Speicher, berechnet aus Größe
  und belegt; an einer DS718+ geprüft).
- Binärsensor **Temperaturwarnung** am NAS-Gerät (aus `SYNO.DSM.Info`).
- Auslastung: Sensoren je Netzwerkschnittstelle (Download, Upload), Lastdurchschnitt
  (1, 5 und 15 Minuten), Swap-Auslastung, verfügbarer Arbeitsspeicher und Arbeitsspeicher
  im Cache (an einer DS718+ geprüft).
- Speicher: je Volume Dateisystem und Typ, je Laufwerk Modell, Typ und Größe sowie die
  Binärsensoren „defekte Sektoren über Schwellwert“ und „Restlebensdauer unter
  Schwellwert“ (an einer DS718+ geprüft; DSM 7.4.1 meldet das Feld für die defekten
  Sektoren nicht).
- Speicher: je Laufwerk Sensoren fehlerhafte Sektoren, Firmware und Kompatibilität und der
  Binärsensor SSD; je Volume der Sensor RAID-Typ und die Binärsensoren schreibgeschützt
  und verschlüsselt (an einer DS718+ geprüft; die Bedeutung des Felds hinter „fehlerhafte
  Sektoren“ ist nicht bestätigt). Binärsensoren entstehen nur noch, wenn
  das NAS das zugehörige Feld meldet; ein zuvor angelegter ohne Feld wird entfernt.
- DSM-Aktualisierung: Attribut `reboot` an der Update-Entität, wenn ein Update gefunden
  wurde (noch an keinem NAS geprüft).
- Diagnosedaten: Für die Gruppe Speicher stehen dort die Namen der Felder, die das NAS je
  Volume und Laufwerk meldet, mit dem Datentyp ihrer Werte (keine Werte). Die API ist nicht
  dokumentiert; so lässt sich klären, was ein NAS tatsächlich liefert.

Alle neuen Werte stammen aus Antworten, die die Integration schon abruft; es gibt keine
zusätzlichen Anfragen an das NAS.

## 0.3.0

Neue API-Gruppen von DSM selbst: Auslastung, Speicher (Volumes und Laufwerke) und
DSM-Aktualisierung, dazu der Sensor Letzter Start. **An einer DS718+ mit einem Volume und
einem Laufwerk geprüft; für die drei APIs gibt es keine offizielle Dokumentation von
Synology.**

### Neu

- API-Gruppe **Auslastung** (wählbar, **an einer DS718+ geprüft**): Sensoren
  CPU-Auslastung, Arbeitsspeicherauslastung, Netzwerk-Download und Netzwerk-Upload am
  NAS-Gerät (`SYNO.Core.System.Utilization`).
- API-Gruppe **Speicher** (wählbar, **an einer DS718+ geprüft**): je Volume Status,
  belegt, Größe und Belegung, je Laufwerk Status, SMART-Status und Temperatur
  (`SYNO.Storage.CGI.Storage`, Abruf höchstens alle fünf Minuten). Die Diagnosedaten
  enthalten nur Zustände.
- API-Gruppe **DSM-Aktualisierung** (wählbar, **an einer DS718+ geprüft**): eine
  Update-Entität zeigt, ob DSM eine neue Version gefunden hat (`SYNO.Core.Upgrade.Server`,
  Suche höchstens einmal je Stunde). Installiert wird weiterhin in DSM.
- Sensor **Letzter Start** (Diagnose) am NAS-Gerät, berechnet aus der Laufzeit, die
  `SYNO.DSM.Info` schon liefert.

Für die drei neuen APIs gibt es keine offizielle Dokumentation von Synology; das
DSM-Konto muss voraussichtlich Administrator sein. Eine abgelehnte Gruppe blockiert weder
die Einrichtung noch die anderen Gruppen.

### Dokumentation

- README: Als getestete Version steht jetzt 0.2.0.
- README: Auslastung, Speicher und DSM-Aktualisierung sind an einer DS718+ geprüft (ein
  Volume, ein Laufwerk, kein Update vorhanden); getestete Version ist 0.3.0b1. Ungeprüft
  bleiben ein Konto ohne Administratorrechte, ein gefundenes Update und andere Zustände
  als `normal`.

## 0.2.0

Neue API-Gruppe Container Manager: Container und Compose-Projekte als Geräte mit Status,
Auslastung und Schaltern. **An einer DS718+ mit einem Projekt und einem Container geprüft;
für Container Manager gibt es keine offizielle API-Dokumentation von Synology.**

### Neu

- API-Gruppe **Container Manager** (wählbar, **an einer DS718+ mit einem Container
  geprüft**): jeder Container ist ein Gerät unterhalb des NAS mit den Sensoren Status, CPU-Auslastung,
  Belegter Arbeitsspeicher, Arbeitsspeicherauslastung und Image, dem Schalter *Gestartet*
  (Starten und Stoppen) und dem Knopf *Neu starten*. Für Container Manager gibt es keine
  offizielle API-Dokumentation; die Integration nutzt `SYNO.Docker.Container` und
  `SYNO.Docker.Container.Resource` wie die Oberfläche von DSM. Das DSM-Konto muss
  voraussichtlich Administrator sein. Umgebungsvariablen, Befehle und Labels der Container
  werden nicht ausgelesen; die Diagnosedaten enthalten nur Zustände und Anzahlen.
- Container Manager: **Compose-Projekte** (an einer DS718+ mit einem Projekt geprüft).
  Meldet das NAS `SYNO.Docker.Project`, ist jedes Projekt ein Gerät mit den Sensoren
  Projektstatus und Projekt-Container und dem Schalter *Projekt gestartet*; die Container
  eines Projekts hängen unter dem Projekt. Die Compose-Datei wird nicht abgerufen.

### Dokumentation

- Container Manager: README und `docs/synology/container-manager-api.md` nennen, was am
  echten NAS geprüft ist (Abfragen, Stoppen, Starten, Neustarten); die Auslastung eines
  gestoppten Containers ist 0, nicht unbekannt.
- README: Als getestete Version steht jetzt 0.1.0; Schalter, Knöpfe und Aktion wurden mit
  der im Code gleichen Vorabversion 0.0.1b9 geprüft.

## 0.1.0

Erstes Release: Systemdaten des NAS sowie die API-Gruppen Virtual Machine Manager und
Download Station. Das Grundgerüst ist aus dem Aufbau von UniFi Network Extended übernommen.
**Bisher an einem einzigen Synology NAS getestet (DS718+ mit DSM 7.4.1); nicht geprüft sind
unter anderem die 2-Faktor-Authentifizierung und das Herunterfahren einer virtuellen
Maschine bis zum Ende (siehe „Getestete Geräte“ im README).** Die Abschnitte unten nennen
auch, was während der Vorabversionen (0.0.1b…) behoben wurde.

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
- API-Gruppe **Virtual Machine Manager**: jede virtuelle Maschine als Gerät unterhalb des NAS
  mit den Sensoren **Status**, **Virtuelle CPUs** und **Arbeitsspeicher**, dem
  Schalter **Eingeschaltet** (einschalten bzw. herunterfahren) und dem Knopf **Ausschalten
  erzwingen**. Das ist der erste Schreibzugriff der Integration auf das NAS. **Einschalten und
  „Ausschalten erzwingen“ sind an einer DS718+ getestet; das Herunterfahren nahm das NAS an,
  das Gastsystem lief im Test aber weiter.** Zuerst an einer unkritischen virtuellen Maschine
  ausprobieren.
- Virtual Machine Manager: je Host die Sensoren **Status**, **freier Arbeitsspeicher** und
  **freie CPU-Threads**, je Speicher **Status**, **belegt** und **Größe**, jeweils am NAS-Gerät.
- Virtual Machine Manager: Auswahl **Autostart** je virtueller Maschine (Aus, Letzter Zustand,
  Ein); sie ändert die Einstellung in Virtual Machine Manager.
- Virtual Machine Manager: weitere Diagnosesensoren je virtueller Maschine (**Laufwerksgröße**,
  **Speicherort**, **MAC-Adresse**, **Netzwerk**, **Beschreibung**), je Host (**Arbeitsspeicher
  gesamt**, **CPU-Threads gesamt**) und je Speicher (**Host**, **Volume**).
- Virtual Machine Manager: Auslastung in Prozent je Host (**Arbeitsspeicher-Auslastung**,
  **CPU-Threads-Auslastung**) und je Speicher (**Belegung**).
- API-Gruppe **Download Station** nach der offiziellen „Download Station Web API“: am
  NAS-Gerät die Sensoren **Download-Geschwindigkeit**, **Upload-Geschwindigkeit**,
  **Aufgaben** (gesamt, aktiv, pausiert, abgeschlossen, im Seeding, mit Fehler) und
  **Version**, die Knöpfe **alle pausieren** und **alle fortsetzen** sowie der Schalter
  **Zeitplan** (nur mit einem Konto, das Download Station verwalten darf). Titel, Adressen
  und Besitzer der Aufgaben werden nicht ausgelesen. **Abfragen, Schalter,
  beide Knöpfe und die Zählung sind an einer DS718+ mit zwei Aufgaben geprüft.**
- Download Station: Aktion `syno_extended.add_download` legt neue Aufgaben aus einer
  Adresse an (HTTP, FTP, Magnet, ED2K oder Dateipfad), optional mit Zielordner. Die
  Adresse wird nur an das NAS weitergereicht und weder gespeichert noch protokolliert.
  Dafür fragt die Integration `SYNO.DownloadStation.Task` jetzt in Version 3 ab, sofern
  das NAS sie anbietet. **An einer DS718+ mit einer HTTPS-Adresse und Zielordner
  geprüft.**

### Einrichtung

- Einrichtung über die Oberfläche (Host, Port, Benutzername, Passwort, SSL-Prüfung), dazu
  *Neu konfigurieren*, erneute Authentifizierung bei ungültigem Passwort und die Option
  *Abrufintervall*.
- Neuer Schritt **API-Gruppen** nach erfolgreicher Anmeldung, bei der Ersteinrichtung und
  bei *Neu konfigurieren*: Die Gruppen **Download Station** und **Virtual Machine Manager**
  lassen sich an- oder abwählen. Angeboten werden nur Gruppen, deren Paket auf dem NAS
  installiert ist.

### Behoben

- Die Einrichtung scheiterte an einem echten NAS mit „Verbindung fehlgeschlagen“: Nach der
  erfolgreichen Anmeldung lehnte DSM die erste Abfrage mit Fehlercode 119 (ungültige
  Sitzung) ab. Sitzungs-ID und CSRF-Token (`SynoToken`) stehen jetzt wie in den Beispielen
  des Guides in der URL statt im Request-Body. Abgelehnte Anmeldungen stehen außerdem mit
  ihrem Grund im Debug-Protokoll.
- Virtual Machine Manager: Lehnt das NAS eine der drei Listen ab (virtuelle Maschinen,
  Hosts, Speicher), werden die anderen trotzdem gelesen. Bisher blockierte ein Fehler bei
  den virtuellen Maschinen (an einem echten NAS: Fehlercode 402) auch Hosts und Speicher.
  Die Listen werden jetzt nacheinander statt gleichzeitig abgerufen; welche Liste mit
  welchem Fehlercode scheitert, steht einmalig als Warnung im Protokoll und in den
  Diagnosedaten.
- Virtual Machine Manager: Lehnt das NAS alle drei Listen ab, stand die Warnung dazu bei
  jedem Abruf erneut im Protokoll (dreimal je Minute). Sie erscheint jetzt einmal, bis die
  Liste wieder funktioniert.
- Warnung von Home Assistant 2026.12 zum veralteten Entpacken von `DeviceInfo` beim
  Anlegen des NAS-Geräts behoben.
- Virtual Machine Manager: Nach dem Einschalten meldet das NAS zunächst den Zustand
  „wird vorbereitet“; der Schalter zeigte die Maschine dabei noch als ausgeschaltet. Der
  Zustand zählt jetzt wie „bootet“ als eingeschaltet.
- Virtual Machine Manager: Nach Schalter, Knopf oder Autostart-Auswahl wird der Zustand
  nach 10 Sekunden noch einmal abgerufen. Bisher erschien der neue Zustand oft erst beim
  nächsten regulären Abruf, weil das NAS direkt nach dem Befehl noch den alten meldet.
- Virtual Machine Manager: Das Einschalten meldete den Fehler „ist bereits eingeschaltet“
  (Fehlercode 904), obwohl die Maschine dadurch gestartet wurde. Am echten NAS antwortet
  der Startbefehl erst nach vielen Sekunden; gibt der Aufrufer vorher auf und wiederholt
  ihn, trifft der zweite Befehl die schon startende Maschine. Ist die Maschine bereits im
  gewünschten Zustand, gilt das jetzt als Erfolg (auch beim Ausschalten, Fehlercode 907).
- Download Station: Am echten NAS lehnte Download Station alle Abfragen mit „keine
  Berechtigung“ (Fehlercode 105) ab. Die Integration meldet sich für Download Station
  jetzt zusätzlich mit dem Sitzungsnamen `DownloadStation` an, wie es die „Download Station
  Web API“ verlangt; alle anderen APIs nutzen weiter die allgemeine Sitzung.
- Fehlt dem Konto nur die Berechtigung für Download Station oder Virtual Machine Manager,
  fragt Home Assistant nicht mehr nach einer erneuten Anmeldung. Die Entitäten der Gruppe
  werden nicht verfügbar, und der Grund steht im Protokoll.
- Download Station: Die Abfragen gehen jetzt als GET mit allen Parametern in der Adresse
  an das NAS, so wie es die „Download Station Web API“ zeigt. Bisher standen die Parameter
  im Body einer POST-Anfrage; ein echtes NAS lehnte Download Station auch mit eigener
  Sitzung weiter mit Fehlercode 105 ab. Die Anmeldung bleibt eine POST-Anfrage, damit das
  Passwort nicht in der Adresse steht.
- Die Meldung zu einer fehlenden Berechtigung für Download Station nennt jetzt, was das
  NAS abgelehnt hat (Anmeldung der Sitzung oder API und Methode) und mit welchem
  Fehlercode.

### Entwicklung

- Workflows für Tests (`pytest`, `ruff`), Validierung (`hassfest`, HACS), Releases,
  Vorabversionen und die wöchentliche Prüfung externer Komponenten; Dependabot.
- Tests für API-Client, Config Flow, Einrichtung, Sensoren, Diagnosedaten, Symbole und
  die Übereinstimmung der deutschen und englischen Dokumentation.

### Dokumentation

- README: erstes getestetes Gerät (DS718+ mit DSM 7.4.1) und die Voraussetzung, dass
  Virtual Machine Manager auf dem NAS eingerichtet sein muss (sonst Fehlercode 402), dazu
  der Hinweis, dass das Herunterfahren über den Schalter vom Gastsystem abhängt.
- README und Changelog auf Deutsch und Englisch, Entwicklungsregeln in `CLAUDE.md`.
- Eigene Zusammenstellung zur API von Container Manager (`SYNO.Docker.*`) unter
  `docs/synology/container-manager-api.md`: APIs, Methoden, Felder, Zustände, Fehlercodes
  und offene Fragen. Synology dokumentiert diese API nicht; die Angaben stammen aus
  Open-Source-Clients und Blogbeiträgen, gegengeprüft mit dem Developer Center und den
  Versionshinweisen von Synology, und sind an keinem NAS geprüft. Noch keine Umsetzung in
  der Integration.
- Index der offiziellen Synology-Entwicklerdokumentation unter `docs/synology/` (Dokumentliste,
  `SYNO.*`-APIs mit Dokument und Seite, Quell-URLs) und das Skript
  `tools/fetch_synology_docs.py`, das die Dokumente lokal lädt. Die Dokumente selbst sind
  urheberrechtlich geschützt und werden nicht ins Repository aufgenommen.
