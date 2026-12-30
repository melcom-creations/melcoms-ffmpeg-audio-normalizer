melcom's FFmpeg Audio Normalizer v4.2.1 - Frostklang Edition

Dateien umbenennen
------------------

Wähle einen Track in der Dateiliste aus und drücke F2, oder klicke mit der rechten Maustaste darauf und wähle Umbenennen. Der Dialog zeigt zunächst den Namen ohne Dateiendung. Mit Erweiterung anzeigen kannst du den vollständigen Dateinamen bearbeiten. OK übernimmt die Änderung; Abbrechen oder Escape lässt den bisherigen Namen bestehen.

Die Datei wird im bisherigen Ordner umbenannt. Audiodaten und Titel-Tags bleiben unverändert, vorhandene Dateien werden nicht überschrieben. Die Liste und geöffnete Audioeigenschaften folgen dem neuen Pfad; ungespeicherte Metadaten bleiben erhalten. Eine Änderung der Endung muss bestätigt werden und konvertiert die Audiodatei nicht. Warte vor dem Umbenennen, bis eine laufende Verarbeitung, Metadatenspeicherung oder Analyse in den Audioeigenschaften abgeschlossen ist.

Verarbeitungsprofile
--------------------

Beim Speichern werden Namen wie "Normalisierung - MP3.json" und "Konvertierung - MP3.json" vorgeschlagen. Du kannst einen eigenen Namen wählen. Normalisierungsprofile speichern Lautheit, Mastering, Ausgabeprüfung, Encoder-Headroom und Ausgabeeinstellungen. Konvertierungsprofile speichern nur Ausgabeformat, Abtastrate und Qualität; beim Laden bleiben deine Normalisierungseinstellungen erhalten. Das Profil wählt unabhängig vom Dateinamen und der Oberflächensprache automatisch Normalisieren oder Konvertieren aus. Ältere Profile ohne Angabe der Verarbeitungsart werden als Normalisierungsprofile geladen.

Frostklang-Theme
----------------

Das Theme frostklang verbindet tiefblaue Hintergründe mit frostweißer Schrift und eisblauen Akzenten. Beim ersten Start der Frostklang Edition wird es einmalig aktiviert, auch bei übernommenen Einstellungen einer früheren Edition. Anschließend lässt sich in den Optionen ein anderes Theme auswählen; diese Auswahl bleibt bei weiteren Starts erhalten.

Metadaten bearbeiten und kopieren
---------------------------------

In den Audioeigenschaften macht Strg+Z Änderungen rückgängig; Strg+Y (oder Strg+Umschalt+Z) wiederholt sie. Kopieren im Reiter Details übernimmt alle Detailfelder. Wähle einen anderen Track und drücke in dessen Eigenschaften Strg+V, um die vom Dateiformat unterstützten Felder einzufügen. Der Reiter Details öffnet sich automatisch. Erst Speichern schreibt die Änderungen in die Datei. Das Einfügen aller Felder lässt sich als ein Schritt rückgängig machen. Normal kopierter Text landet nur im ausgewählten Feld; Strg+C kopiert nur den markierten Text. Dateiname und Cover werden nicht übertragen.

Datei - Optionen enthält die standardmäßig aktivierte Einstellung Programmnamen unter Codiert von eintragen. Bei Normalisierung und Konvertierung wird damit melcom's FFmpeg Audio Normalizer in die Ausgabedateien geschrieben. Das gilt für WAV, MP3, FLAC, M4A und OGG. Ist die Option aus, wird ein vorhandener Eintrag aus der Quelle übernommen. Ohne vorhandenen Eintrag bleibt das Feld leer. Die Auswahl wird dauerhaft gespeichert und ist unabhängig von Audioprofilen.

Markiere mehrere Tracks mit Strg oder Umschalt und öffne die Audioeigenschaften über den Info-Button oder wähle Gemeinsame Albumdaten bearbeiten im Kontextmenü. Gemeinsame Werte werden angezeigt, unterschiedliche Werte sind gekennzeichnet. Nur angehakte Felder werden auf die bearbeitbaren Tracks geschrieben. Beim Ändern eines Werts wird dessen Feld automatisch angehakt. Ein leeres angehaktes Feld entfernt den Tag. Titel, Tracknummern, Disc-Angaben und BPM bleiben individuell. Verfügbar sind nur Felder, die alle bearbeitbaren Dateien unterstützen. Strg+V übernimmt gemeinsame Felder aus einem kopierten Details-Bericht; Strg+Z macht das gesamte Einfügen rückgängig. Die Dateiliste zeigt gespeicherte, fehlgeschlagene, nicht verfügbare und abgebrochene Dateien. Abbrechen stoppt nach der aktuellen Datei.

Audio konvertieren
------------------

Wähle unter Verarbeitung die Option Konvertieren, stelle Ausgabeformat, Abtastrate und Qualität ein und klicke auf Konvertierung starten. So lässt sich beispielsweise eine M4A-Datei nach MP3 konvertieren. Alle Dateien der Liste werden verarbeitet. Ausgabedateien erhalten den Zusatz -Converted, zum Beispiel Track-Converted.mp3. Vorhandene Ausgabedateien werden erst nach Bestätigung ersetzt. Deine Eingabedateien bleiben unverändert.

Bei Konvertieren sind Lautheitsziele, Mastering, Normalisierungsmodus, Encoder-Headroom und Ausgabeprüfung ausgegraut. Ihre Werte bleiben erhalten und werden bei Normalisieren wieder verfügbar. Profile speichern die gewählte Verarbeitung; ältere Profile werden mit Normalisieren geöffnet.

Beim Konvertieren werden keine Lautheitsnormalisierung, kein Mastering und kein Encoder-Headroom angewendet. LUFS- und True Peak-Ziele, Normalisierungsmodus und Ausgabedateien prüfen gelten nur für die Normalisierung. Metadaten und Cover werden übernommen, soweit das Ausgabeformat sie unterstützt. MP3 unterstützt Mono oder Stereo; Mehrkanalquellen werden dafür auf Stereo heruntergemischt. Die Konvertierung codiert das Audio neu. Beim Wechsel zwischen verlustbehafteten Formaten kann die Audioqualität abnehmen.

Fortschritt, Abbruch und Abschluss erscheinen im Hauptfenster. Die Konvertierung nutzt eine eigene conversion.log, unabhängig von Analyse- und Normalisierungsprotokollen.

Analyse-Ergebnisse
------------------

Mit Analysieren werden die Dateien in der Liste gemessen, ohne das Audio zu verändern oder zu codieren. Nach Abschluss öffnet sich die Ansicht automatisch; sie lässt sich über "Analyse-Ergebnisse..." erneut öffnen. Die Übersicht zeigt Lautheit, True Peak, Lautheitsbereich (LRA) und PLR sowie weitere Signalwerte je Datei. Die beim Analysestart gewählten Ziele dienen nur zum Vergleich; Differenzen sind keine Vorhersage einer normalisierten Ausgabe. Ein Ergebnis oder alle Ergebnisse lassen sich kopieren; der vollständige Bericht kann als CSV exportiert werden. Analyse- und Normalisierungsberichte bleiben für die Sitzung getrennt erhalten. Ein neuer Lauf ersetzt nur den Bericht derselben Art. Nicht messbare, fehlerhafte und abgebrochene Dateien werden ausdrücklich markiert. Bei einem Dateifehler läuft die Analyse mit den übrigen Dateien weiter. Beim Abbrechen bleiben bereits gesammelte Ergebnisse erhalten.

Lautheit in den Ergebnistabellen bezeichnet die über die Datei integrierte Lautheit in LUFS. Relative Gating-Schwelle ist die von FFmpeg gemeldete relative Schwelle der Lautheitsmessung, keine Kompressorschwelle und kein Noise Gate im Audiosignal. Min. / Max. Samplewert zeigt vorzeichenbehaftete Samplewerte, keine Pegel in dBFS. Der Crest-Faktor vergleicht Sample Peak mit RMS; PLR vergleicht True Peak mit integrierter Lautheit. LRA beschreibt Lautheitsschwankungen und ist mit keinem dieser Verhältnisse gleichzusetzen. Die gemessene Bittiefe beschreibt die decodierten Samples, nicht die Bittiefe des Dateiformats.

Ausgabeprüfung und Ergebnisse
-----------------------------

Die Normalisierungsergebnisse bieten ebenfalls das Kopieren einzelner oder aller Ergebnisse und CSV-Export mit Original, Ziel, gemessener Ausgabe, Status, Verarbeitungsmodus und Codierungsdetails.

Nach einem abgeschlossenen Analyse- oder Normalisierungslauf öffnet sich das passende Ergebnisfenster automatisch. Beim Überfahren der Ergebnis-Schaltflächen mit der Maus erscheint eine Erklärung, auch im deaktivierten Zustand. Nach einem Abbruch bleiben gesammelte Ergebnisse über die jeweilige Schaltfläche erreichbar.

Lautheitsbereich (LRA) beschreibt die Schwankungen der Lautheit im Zeitverlauf. Sample Peak ist der höchste digitale Sample-Pegel; True Peak berücksichtigt auch geschätzte Spitzen zwischen den Samples. DC-Offset ist der Gleichspannungsanteil des Signals.

PLR (Peak-to-Loudness Ratio)
PLR ist die Differenz zwischen maximalem True Peak und integrierter Lautheit derselben Datei. Der Wert wird in LU angezeigt und ergänzt LRA und Crest-Faktor. Er wird ohne weiteren Messdurchlauf aus der vorhandenen Analyse berechnet. Fehlende oder nicht endliche Messwerte erscheinen als N/A; PLR allein bewertet keine Klangqualität.

Fensteraufteilung
Das Hauptfenster ist standardmäßig 1800 x 1100 Pixel groß, einschließlich Titelleiste und Rahmen. Gespeicherte Breite und Höhe beziehen sich auf das gesamte Fenster. Fensteraufteilung zurücksetzen fragt vor dem Wiederherstellen der Standardgröße und der Trennlinienpositionen nach einer Bestätigung. Mit Nein bleibt die aktuelle Aufteilung erhalten.

Die waagerechte Trennlinie über dem Prozessprotokoll verändert dessen Höhe. Die senkrechte Trennlinie zwischen Dateien und Einstellungen verändert deren Breite. Bei wenig Platz lassen sich die Einstellungen scrollen. Die Schaltflächen zur Verarbeitung bleiben unter den Arbeitsbereichen sichtbar.

Fenstergröße, Positionen der Trennlinien und maximierter Zustand werden automatisch im Abschnitt Layout der options.ini gespeichert und beim nächsten Start wiederhergestellt. Datei - Fensteraufteilung zurücksetzen stellt die eingebaute Standardaufteilung wieder her. Die Aufteilung ist unabhängig von Audioprofilen und bleibt beim Wechsel von Ausgabeformat, Sprache oder Theme erhalten.

Nach einer Änderung der Programmoberfläche wird ein älteres gespeichertes Fensterlayout beim ersten Start einmalig geprüft. Bei Bedarf werden Fenstergröße und Trennlinien innerhalb der Bildschirmgrenzen angepasst, damit die aktuellen Einstellungen sichtbar sind. Danach bleiben persönliche Layoutänderungen wieder gespeichert. Auf kleinen Bildschirmen lassen sich die Einstellungen weiterhin scrollen.

MP3 und M4A starten jetzt ausdrücklich mit 320 kbps CBR, unabhängig von der Quellbitrate. MP3 verwendet LAME-Algorithmusqualität 0. VBR wird nur durch Auswahl einer VBR-Qualitätsstufe aktiviert; M4A bietet q2 und q1. OGG/Vorbis startet mit 320 kbps ABR, einer durchschnittlichen Zielbitrate und keinem strikten CBR. Seine VBR-Qualitätsstufen bleiben ausdrücklich wählbare Alternativen. Ältere verlustbehaftete Profile mit Original / Standard laden den neuen Formatstandard; die frühere Vorbis-Option 320 kbps (CBR) wird als 320 kbps (ABR) geladen. Profile speichern die ausdrückliche Qualitätsauswahl. Die Formathilfe unter Spezifikationen erklärt den Encoder-Headroom und passt ihren Zeilenumbruch an die Feldbreite an. Ergebnisse und Zwischenablage enthalten die gewählte Codierung.

"Encoder-Headroom (dB)" reserviert vor der MP3-, M4A- oder OGG-Codierung 0 bis 3 dB für Signalspitzen, die bei verlustbehafteter Codierung entstehen können. Die interne True Peak-Grenze wird um den eingestellten Wert abgesenkt, höchstens bis zu FFmpegs Untergrenze von -9 dBTP. Lautheitsziel und endgültiger True Peak-Zielwert bleiben unverändert. 0 deaktiviert die zusätzliche Reserve. Die Einstellung steht unter Ausgabeformat und wird in Profilen gespeichert. Ältere Profile verwenden den Standardwert 0. WAV und FLAC ignorieren die Einstellung. Ergebnisse und Zwischenablage zeigen angeforderte und angewendete Reserve. Die Ausgabeprüfung misst die fertig codierte Datei gegen die gewählten Zielwerte, ohne sie zu verändern.

Aktiviere "Ausgabedateien prüfen" vor der Normalisierung, um die fertig codierten Dateien zu messen. Die Option ist standardmäßig ausgeschaltet und benötigt zusätzliche Analysezeit. Datei - Optionen speichert die Voreinstellung; Profile können die Auswahl übernehmen. Ältere Profile werden ohne Ausgabeprüfung geladen.

Öffne nach der Verarbeitung "Ergebnisse...", um Original, Ziel und gemessene Ausgabe zu vergleichen. Die Ergebnisse gehören zum letzten Normalisierungslauf und bleiben bis zum nächsten Normalisierungslauf oder Programmende im Arbeitsspeicher. Das ausgewählte Ergebnis lässt sich kopieren.

Dateierstellung und Prüfung haben getrennte Zustände. Eine fehlgeschlagene oder abgebrochene Prüfung verwirft keine erfolgreich erstellte Datei. Die Lautheit wird mit +/- 0,2 LU geprüft; True Peak darf für eine bestandene Prüfung höchstens 0,1 dB über der gewählten Grenze liegen. LRA wird ohne Zielprüfung angezeigt. Dies sind Anwendungstoleranzen und keine Zertifizierung.

Misst zuerst und fordert eine feste Pegeländerung an. FFmpeg kann dynamisch arbeiten, wenn die Grenzen für True Peak oder den Lautheitsbereich (LRA) die lineare Verarbeitung verhindern. Das Mastering-Preset bearbeitet das Audio vor der Normalisierung und kann die Dynamik auch dann verändern, wenn FFmpeg Linear meldet. Ist die Lautheit nicht messbar, entfällt im Verfahren mit zwei Durchgängen die Lautheitsanpassung; eine erfolgreiche Zielprüfung ist dann nicht möglich. Beispiele sind Stille und sehr kurze Dateien.

Die Zahl der Durchgänge bezieht sich auf die Normalisierung. Die Ausgabeprüfung ergänzt eine Messung der codierten Datei; bei Mastering kann zusätzlich eine separate Messung des Originals nötig sein.

Gültige Ziele liegen zwischen -70 und -5 LUFS sowie -9 und 0 dBTP. Original / Standard erhält unterstützte WAV-Bittiefen einschließlich 64-Bit-Float. Ist die Quellbitrate für den Ausgabecodec ungeeignet, werden dessen Standardwerte verwendet. Widersprüchliche Ausgabepfade werden vor der Verarbeitung abgelehnt.

Open-Source Audio-Normalisierung mit FFmpeg sowie LUFS- und True Peak-Unterstützung.

Mit diesem Programm kannst Du die Lautstärke Deiner Audiodateien - einzeln oder stapelweise - komfortabel mit FFmpeg normalisieren. Die fertigen Dateien werden automatisch im gleichen Ordner wie die Originaldateien gespeichert.


========================================
SCHNELLSTART
========================================

1. FFmpeg-Suite installieren

Für dieses Programm benötigst Du die kostenlosen Kommandozeilen-Tools:

- ffmpeg.exe
- ffplay.exe
- ffprobe.exe

Empfohlene Downloadquelle:
https://github.com/BtbN/FFmpeg-Builds/releases

Für Windows empfehlen sich die "essentials" oder "full" Builds.
Halte Ausschau nach einer Datei wie:

ffmpeg-master-latest-win64-gpl.zip

Entpacke das Archiv anschließend an einen beliebigen Ort auf Deinem Computer.


2. Programm starten und FFmpeg-Pfad festlegen

- Starte AudioNormalizer.exe
- Öffne im Menü: Datei -> Optionen
- Wähle den Ordner aus, der ffmpeg.exe, ffplay.exe und ffprobe.exe enthält

Wichtig:
Ohne korrekt gesetzten FFmpeg-Pfad kann das Programm nicht arbeiten.


3. Audiodateien normalisieren

- Nutze "Dateien hinzufügen" oder "Ordner hinzufügen"
- Stelle rechts Dein gewünschtes LUFS-Preset ein
- Wähle das Ausgabeformat
- Klicke auf "Normalisierung starten"

Der Fortschritt der Stapelverarbeitung wird live angezeigt.
Die fertigen Dateien werden automatisch erstellt.


4. Audio-Vorschau

- Datei in der Liste markieren
- Den "Play"-Button drücken

Mit den Buttons "Zurück" und "Weiter" kannst Du wie in einer Playlist durch Deine Dateiliste springen.


5. Optionen und Einstellungen

Unter:
Datei -> Optionen

kannst Du:

- den FFmpeg-Pfad ändern
- die Programmsprache wechseln
- das App-Theme wechseln
- Logdatei-Einstellungen anpassen
- die automatische Update-Prüfung ein- oder ausschalten
- optional Vorabversionen einbeziehen

Die Update-Prüfung zeigt nur einen Hinweis und einen Link zur passenden GitHub-Veröffentlichung an. Updates werden niemals automatisch heruntergeladen oder installiert. Eine manuelle Prüfung findest Du unter Info -> Nach Updates suchen.


========================================
MASTERING-CHARAKTER-PRESETS
========================================

Diese Namen beschreiben den angestrebten Klangcharakter, keine genormten Messgrößen. Das hörbare Ergebnis hängt vom Ausgangsmaterial ab. Kompression und Soft Clipping erfolgen vor der Lautheitsnormalisierung und können neben Attack und Dichte auch die Pegelspitzen verändern.

Transparent
Lautheitsnormalisierung ohne zusätzliche Mastering-Filter. Dynamische Normalisierung kann die Dynamik dennoch verändern.

Cohesive
Sanfte Kompression und Soft Clipping für einen kompakteren Mix. Kann auch im linearen Modus die Dynamik verringern.

Punchy
Kompression und Soft Clipping mit Fokus auf Punch. Kann auch im linearen Modus Transienten und Dynamik verändern.

Aggressiv
Stärkere Kompression und Soft Clipping für einen dichteren Klang. Kann auch im linearen Modus die Dynamik verringern.


========================================
WICHTIGE HINWEISE
========================================

FFmpeg-Pfad
Der Pfad zu ffmpeg.exe, ffplay.exe und ffprobe.exe muss korrekt gesetzt sein.

ffprobe.exe
Diese Datei wird für die Zeitanzeige im Audio-Player verwendet.
Fehlt sie, funktioniert die Wiedergabe trotzdem - jedoch ohne Zeitdarstellung.

LUFS-Presets
Die Presets helfen Dir bei der Auswahl geeigneter Lautheitswerte für verschiedene Plattformen.
Eigene Werte können selbstverständlich ebenfalls verwendet werden.

Ausgabeformat
Die Info-Box unter der Formatauswahl zeigt technische Details zum aktuell gewählten Ausgabeformat.


========================================
LIZENZ
========================================

Diese Software ist Open-Source und steht unter der MIT-Lizenz.
Weitere Informationen findest Du in der Datei:

LICENSE


Viel Spaß mit melcom's FFmpeg Audio Normalizer!

Mit freundlichen Grüßen
melcom
