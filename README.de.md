<p align="center">
  <img src="docs/media/banner.png" width="100%" alt="ATV AutoUpdate: die Einstellungen und das Protokoll der letzten Nächte auf einem openATV-Receiver">
</p>

<h1 align="center">ATV AutoUpdate</h1>

<p align="center">
  <b>Einmal einrichten. Aktuell bleiben.</b> Unbeaufsichtigte Online-Updates für openATV-Receiver,<br>
  nur bei grüner Feed-Ampel und nur, wenn der Receiver im Standby ist.
</p>

<p align="center">
  <a href="https://github.com/DigitGram/atv-autoupdate/actions/workflows/test.yml"><img src="https://github.com/DigitGram/atv-autoupdate/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--2.0--or--later-blue" alt="License: GPL-2.0-or-later"></a>
  <a href="https://github.com/DigitGram/atv-autoupdate/releases/latest"><img src="https://img.shields.io/github/v/release/DigitGram/atv-autoupdate" alt="Latest release"></a>
</p>

<p align="center">
  <a href="README.md">English</a> | <b>Deutsch</b>
</p>

<p align="center">
  <a href="#installieren"><b>Installieren</b></a> |
  <a href="#sicherheit">Sicherheit</a> |
  <a href="#von-hand-oder-automatisch">Von Hand oder automatisch</a> |
  <a href="#download-prüfen">Download prüfen</a> |
  <a href="https://digitgram.github.io/atv-autoupdate/">Website</a>
</p>

Manche Receiver bekommen nie ein Update: der bei den Eltern, der in der Ferienwohnung, die zweite Box, an die
niemand denkt. Monate später warten Hunderte Pakete, und openATV rät zu Recht davon ab, so viele online zu
installieren. ATV AutoUpdate installiert sie in kleinen Schritten, nachts, während niemand zuschaut.

Es nutzt openATVs eigene Feeds, die Ampel und dieselben Update-Regeln, und lässt lieber eine Nacht aus, als etwas
zu riskieren.

## Warum

- **Kleine Schritte.** Korrekturen kommen kurz nach ihrer Veröffentlichung an, nicht als riesiges Update ein Jahr später.
- **Niemand muss etwas tun.** Keine Fernbedienung, kein SSH, keine Anrufe.
- **Niemand wird gestört.** Es arbeitet nur im Standby, Fernseher und AV-Receiver bleiben aus.
- **Man sieht, was passiert ist.** Eine kurze Übersicht zeigt jede Nacht auf einen Blick, das volle Protokoll jedes Paket.
- **Probleme fallen auf.** Ein fehlgeschlagenes oder unterbrochenes Update erscheint als Meldung auf dem Fernseher, ebenso alles, was der Selbstcheck danach findet.

## Sicherheit

Bevor von allein etwas installiert wird, muss **alles** davon zutreffen:

| Prüfung | Wenn nicht |
| --- | --- |
| Die openATV-Feed-Ampel steht auf Grün | Warten und erneut fragen |
| Der Receiver ist im Standby | Warten |
| Keine Aufnahme läuft, und kein Aufnahme- oder Umschalttimer steht bald an | Warten |
| Kein Ausschalt- oder Neustarttimer steht bald an | Warten |
| Niemand streamt vom Receiver, und keine Hintergrundaufgabe läuft | Warten |
| Die Paketliste des Haupt-Feeds ließ sich laden | Später erneut versuchen |
| Es warten nicht mehr Updates, als openATVs Grenze für Online-Updates erlaubt | Nichts installieren und melden |
| Genug Flash-Speicher ist frei | Nichts installieren und melden |
| Alle Pakete sind heruntergeladen | Nichts installieren und später erneut versuchen |

„Bald“ heißt 45 Minuten, oder doppelt so lange wie das längste der letzten Updates, wenn das mehr ist. So bekommen langsame
Leitungen mehr Zeit. Gewartet wird bis zum Ende des eingestellten Zeitfensters (1, 2, 3, 4 oder 6 Stunden, Vorgabe 3), danach ist der
nächste Update-Tag dran.

Mit **Mehr > Jetzt aktualisieren** lässt sich ein Lauf auch selbst starten. Er braucht trotzdem die grüne Ampel und
prüft Feed, Umfang, freien Speicher und Download, wartet aber nicht auf Standby, Aufnahmen oder Timer, denn du sitzt ja davor.

### Vorher ein Backup, wenn du willst

Mit **Backup vor jedem Update** legt das Plugin mit openATVs eigener Image-Sicherung ein Backup auf Festplatte oder
USB-Stick an, bevor es etwas installiert, und zwar nur, wenn es etwas zu installieren gibt. **Ohne Backup kein
Update:** Fehlt ein Laufwerk mit genug Platz oder schlägt die Sicherung fehl, wird nichts installiert, und du erfährst
es. Die fertige Zip-Datei muss sich öffnen lassen und darf nicht leer sein. Ob sich das Backup auch zurückspielen
lässt, ist damit aber nicht bewiesen. Aufbewahrt werden die letzten drei (1 bis 5, wie du willst). Gelöscht werden nur Backups, die das Plugin selbst
angelegt hat. Zurückgespielt wird von Hand mit der Softwareverwaltung von openATV.

Die Backups liegen im Ordner `images` des Laufwerks, zum Beispiel `/media/hdd/images`. **Automatisch** nimmt zuerst die
Festplatte, dann einen USB-Stick. Du kannst auch ein Laufwerk fest wählen; fehlt es oder ist es voll, wird nichts
installiert.

Während der Installation:

- opkg wird nie mittendrin abgebrochen, egal wie lange es dauert.
- openATV führt den Lauf als Hintergrundaufgabe und fragt nach, bevor man den Receiver ausschaltet oder neu startet.
- Ein durch Stromausfall abgebrochenes Update wird beim nächsten Start bemerkt und auf dem Fernseher gemeldet.

Danach startet der Receiver neu und geht direkt wieder in den Standby, wenn **Nach Updates im Standby neu starten** an ist (Vorgabe). Ein aus dem Deep-Standby geweckter Receiver wird stattdessen wieder ausgeschaltet. openATV schaltet nach jedem Neustart
normalerweise Fernseher und AV-Receiver über HDMI-CEC ein. Bei seinen eigenen Neustarts und beim Aufwecken
unterlässt das Plugin das.

### Hinterher ein Selbstcheck

Fünf Minuten nach dem nächsten Start, der auf ein Update folgt, vergleicht das Plugin den Receiver mit dem Stand davor:

- Laufen die Dienste noch, die vorher liefen, die Softcam eingeschlossen?
- Sind die Laufwerke noch eingebunden (Netzwerkfreigaben, die openATV bei Bedarf einbindet, bleiben außen vor), und gibt es noch Netzwerk?
- Ist ein Paket nur halb installiert, lässt sich ein Plugin nicht mehr laden, gibt es ein neues Absturzprotokoll?

Fehlt etwas, sieht der Nächste, der den Receiver einschaltet, eine Meldung. Bild und Entschlüsselung lassen sich im
Standby nicht prüfen. Startet Enigma2 gar nicht, greift openATVs eigener Open Recovery Manager (ab 8.0) ein.

Die automatischen Updates sind **aus**, bis du sie einschaltest, und der **Testmodus** führt alle Prüfungen durch,
ohne etwas zu installieren.

## Warum nicht einfach ein Cronjob?

Ein Cronjob mit `opkg update && opkg upgrade` installiert zur eingestellten Zeit alles, was bereitliegt, egal was der Receiver gerade tut. ATV AutoUpdate

- wartet auf eine grüne Feed-Ampel und auf Standby und kommt Aufnahmen, Streams und Abschalt-Timern nicht in die Quere,
- folgt den Regeln von openATVs eigenem Online-Update, etwa dazu, welche Pakete unangetastet bleiben, und ersetzt BusyBox beim Neustart statt im laufenden System,
- startet den Receiver danach neu, ohne Fernseher oder AV-Receiver einzuschalten,
- kann vorher ein Backup machen, prüft den Receiver hinterher und meldet sich, wenn etwas schiefging.

## Was aktualisiert wird

Das, was openATVs Online-Update installieren würde, nach denselben Regeln. Mit den Voreinstellungen von openATV gehören dazu neue Treiber, Softcams, Picons, Bootlogos und Spinner für die Pakete, die du aus einem Feed installiert hast. Einstellungspakete (Senderlisten) bleiben, wie sie sind.

Sicherheitskorrekturen kommen auf demselben Weg, soweit openATV oder ein Fremd-Feed sie veröffentlicht. Dass eine bestimmte Korrektur dabei ist, kann das Plugin nicht versprechen. Eine neue openATV-Version muss man weiterhin selbst flashen.

Ist häufiges Aktualisieren sinnvoll? Jedes Update kann etwas kaputt machen. Die Ampel senkt dieses Risiko, nimmt es aber nicht weg, dafür gibt es das Backup und den Selbstcheck. Wer seltener aktualisieren will, wählt statt jedem Tag einen Tag pro Woche.

## Von Hand oder automatisch

Von Hand zu aktualisieren ist eine gute Gewohnheit, weil man vorher nachsieht und einen ruhigen Moment wählt. Das
Plugin tut dasselbe, jedes Mal, und folgt den Regeln von openATVs **Software-Update**:

| | Von Hand | ATV AutoUpdate |
| --- | --- | --- |
| Feed-Ampel | Du schaust nach | Muss grün sein |
| BusyBox und was deine Softwareverwaltung schützt | Zurückgehalten | Zurückgehalten, aus denselben Einstellungen gelesen |
| BusyBox-Update | Beim nächsten Neustart | Beim nächsten Neustart |
| Sehr großes Update | Warnt und empfiehlt Flashen | Installiert oberhalb derselben Grenze nichts |
| Geänderte Konfigurationsdateien | Fragt oder folgt deiner Einstellung | Folgt deiner Einstellung; steht sie auf „fragen“, bleibt deine Datei |
| Wann | Wenn du Zeit hast | Nachts, im Standby, wenn sonst nichts läuft |
| Was sich geändert hat | Während des Laufs auf dem Bildschirm | Im Protokoll, mit alter und neuer Version |

**Was es nicht kann:** Ankündigungen im Forum lesen. Und eine grüne Ampel ist kein Versprechen, dass ein Update
fehlerfrei ist. Wer jedes Update selbst beurteilen will, aktualisiert weiter von Hand.

## Screenshots

Die Einstellungen sind openATVs eigene Einstellungsseite und folgen damit deinem Skin.

| Einstellungen | Eine Zeile pro Nacht |
| --- | --- |
| ![Die Einstellungen von ATV AutoUpdate](docs/screenshots/de/settings.png) | ![Die Übersicht: Nächte mit Updates, ruhige Nächte und eine Nacht, die gewartet hat](docs/screenshots/de/log.png) |
| **Jedes Paket mit alter und neuer Version** | **Was der Nächste nach einem Problem sieht** |
| ![Das volle Protokoll eines Update-Laufs](docs/screenshots/de/log-details.png) | ![Eine Warnung auf dem Fernseher mit dem, was der Selbstcheck gefunden hat](docs/screenshots/de/notice.png) |

Das Protokoll liegt hinter der blauen Taste, **Mehr > Log anzeigen**. Die gelbe Taste wechselt zwischen
Übersicht und vollem Protokoll.

## Einstellungen

Die gelbe Taste, **Jetzt prüfen**, zeigt Ampel und wartende Updates, ohne etwas zu installieren.

- **Tage und Uhrzeit:** täglich, Montag bis Freitag, am Wochenende oder die angehakten Tage. Vorgabe: täglich um 03:00.
- **Zeitfenster:** wie lange nach der Startzeit noch ein Update beginnen darf, Vorgabe 3 Stunden (1, 2, 3, 4 oder 6).
- **Backup vor jedem Update:** ab Werk aus.
- **Laufwerk für Backups:** ab Werk automatisch.
- **Aufbewahrte Backups:** ab Werk 3, einstellbar von 1 bis 5.
- **Nach Updates im Standby neu starten:** ab Werk an.
- **Für Updates aus Deep-Standby wecken:** ab Werk aus; für Receiver, die nachts ganz ausgeschaltet sind.
- **Probleme auf dem Fernseher anzeigen:** ab Werk an; ein fehlgeschlagenes oder unterbrochenes Update, ein Fund des Selbstchecks oder vier Wochen ohne erfolgreiches Update.
- **Testmodus:** ab Werk aus; prüft alles, installiert aber nichts.

Das Plugin spricht Deutsch, Englisch und Französisch und folgt der Sprache des Receivers.
**Fehlt deine Sprache?** [Diese kurze Anleitung](CONTRIBUTING.md#translate-the-plugin) (englisch) zeigt, wie man sie ergänzt, ganz ohne Programmieren.

## Was es nicht tut

- Es flasht nie ein Image. Für einen Versionssprung, etwa von 7.6 auf 8.0, muss man weiterhin selbst flashen.
- Es kann ein Update nicht von allein zurücknehmen. Mit Backup spielt man es von Hand zurück.
- Es wählt keine Pakete aus. Wie openATVs Online-Update aktualisiert es, was deine eingerichteten Feeds anbieten, auch die von Drittanbietern.
- Es aktualisiert sich nie von allein. Eine neue Version holst du mit **Mehr > Plugin aktualisieren** oder installierst sie wie die erste.

## Datenschutz und Vertrauen

- Es spricht nur mit openATVs Ampel-Server (dieselbe Abfrage wie beim Software-Update, mit deinem Receiver-Modell) und den Feeds, die du schon hast. Keine Telemetrie, keine Konten, keine offenen Ports, keine zusätzlichen Feeds.
  Die einzige Ausnahme ist GitHub, und nur, wenn du **Mehr > Plugin aktualisieren** drückst. Der Download wird mit der
  Prüfsumme des Releases verglichen. Das erkennt einen kaputten Download, aber keinen gekaperten Account: Der Receiver
  hat kein gpg, um die Signatur zu prüfen. Wem das wichtig ist, [prüft den Download von Hand](#download-prüfen).
- Es ist eine überschaubare Menge lesbares Python mit automatischen Tests. Kein kompilierter Code.
- Die Releases sind signiert, siehe [Download prüfen](#download-prüfen).

## Installieren

Es gibt ein Paket für alle Receiver-Modelle. Getestet ist es mit openATV 8.0.1 auf einer Vu+ Uno 4K SE; Rückmeldungen von anderen Receivern sind willkommen.

**Ein Befehl**, per SSH oder Telnet auf dem Receiver:

```sh
wget -qO- https://raw.githubusercontent.com/DigitGram/atv-autoupdate/main/install.sh | sh
```

[Das Skript](install.sh) installiert das neueste Release und startet die Oberfläche neu, damit Enigma2 das Plugin lädt. Der Neustart wartet nicht auf eine laufende Aufnahme, führe es also aus, wenn keine läuft.

**Oder mit einem USB-Stick, ganz ohne Terminal:**

1. Die `.ipk`-Datei vom [neuesten Release](https://github.com/DigitGram/atv-autoupdate/releases/latest) laden, auf einen USB-Stick kopieren und in den Receiver stecken.
2. In der **Plugin-Liste** den **File Commander** öffnen, zum USB-Stick gehen, die `.ipk`-Datei wählen, **OK** drücken und das Paket installieren.
3. Das Plugin läuft sofort und fragt, ob es seine Einstellungen öffnen soll. Ein Neustart ist nicht nötig. Nach einem Update des Plugins fragt es stattdessen nach einem Neustart der Oberfläche.

`atv-autoupdate.ipk` und `enigma2-plugin-extensions-atv-autoupdate_<Version>_all.ipk` sind in einem Release dieselbe Datei. Der erste Name ändert sich nie, deshalb holt das Skript oben immer das neueste Release.

**Einrichten:** **ATV AutoUpdate** in der **Plugin-Liste** öffnen, **Automatische Updates** einschalten und mit der grünen Taste speichern. Die Vorgaben passen für die meisten Receiver. Ist deiner nachts ganz ausgeschaltet (Deep-Standby), zusätzlich **Für Updates aus Deep-Standby wecken** einschalten.

**Aktualisieren** geht mit **Mehr > Plugin aktualisieren** oder indem du den Installationsbefehl noch einmal ausführst.

**Selbst bauen** geht auch: `./build.sh` schreibt das Paket nach `dist/` (braucht `msgfmt` aus gettext).

**Entfernen** in der Plugin-Liste oder mit `opkg remove enigma2-plugin-extensions-atv-autoupdate`. Dabei werden auch Einstellungen, Protokoll und Statusdatei gelöscht, die Backups bleiben. Ein Update des Plugins behält alles.

### Download prüfen

Jedes Release enthält die Datei `SHA256SUMS` mit den Prüfsummen der `.ipk`-Dateien und `SHA256SUMS.asc`, ihre GPG-Signatur. Der
Signaturschlüssel gehört zu `digitgram@proton.me`, Fingerabdruck `E7AA EB31 A4DE CF99 B314 7E1D FAAB 30B5 FD49 0E93`.
Die `.ipk` in einen Ordner laden, dann:

```sh
curl -fsSL https://github.com/DigitGram.gpg | gpg --import
curl -fsSLO https://github.com/DigitGram/atv-autoupdate/releases/latest/download/SHA256SUMS
curl -fsSLO https://github.com/DigitGram/atv-autoupdate/releases/latest/download/SHA256SUMS.asc
gpg --verify SHA256SUMS.asc SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS
```

Vertraue der Datei nur, wenn gpg eine gültige Signatur meldet, der Fingerabdruck übereinstimmt und `sha256sum` `OK` sagt.

## Dateien auf dem Receiver

| Datei | Zweck |
| --- | --- |
| `/etc/enigma2/atv-autoupdate.log` | Protokoll aller Läufe, auf die letzten 1000 Zeilen gekürzt |
| `/etc/enigma2/atv-autoupdate.state` | Letzter Lauf und Ergebnis, eine offene Problemmeldung, die Liste der eigenen Backups, der Stand für den Selbstcheck |
| `/etc/enigma2/atv-autoupdate.reboot` | Nur während des Neustarts nach einem Update vorhanden |
| `/etc/enigma2/atv-autoupdate.installing` | Nur während opkg installiert; bleibt sie liegen, wurde das Update unterbrochen |

## Wie es entstanden ist

ATV AutoUpdate wird von DigitGram entwickelt und gepflegt. Anforderungen, Entwurfsentscheidungen und die laufende Weiterentwicklung bestimmen das Projekt.

Bei der Umsetzung sowie bei Codequalität, Tests, Absicherung und Übersetzungen wurden KI-gestützte Werkzeuge eingesetzt. Alle Änderungen werden vom Autor geprüft und getestet, er ist für das Ergebnis verantwortlich.

Der Code ist offen, die Tests liegen in `tests/`, Issues und Pull Requests sind willkommen.

## Entwicklung, Unterstützung, Lizenz

Wie man mitmacht, testet und übersetzt, steht in [CONTRIBUTING.md](CONTRIBUTING.md) und im [englischen README](README.md#development).

ATV AutoUpdate ist kostenlos und bleibt es. Wer mag, kann die Entwicklung über [GitHub Sponsors](https://github.com/sponsors/DigitGram) oder [Liberapay](https://liberapay.com/DigitGram) unterstützen. Spenden sind freiwillig und schalten nichts frei.

Copyright (C) 2026 DigitGram. Freie Software unter der [GNU General Public License](LICENSE), Version 2 oder neuer, ohne jede Gewährleistung.
ATV AutoUpdate ist ein unabhängiges Projekt, weder vom openATV-Team erstellt noch von ihm unterstützt.
