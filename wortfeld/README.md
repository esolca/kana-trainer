# Wortfeld-Löser

Liest ein Buchstabenfeld aus einem Bild (Screenshot oder Foto) und sucht alle
deutschen Wörter, die sich darin bilden lassen.

## Installation

```bash
# Tesseract mit deutschem Sprachpaket
sudo apt install tesseract-ocr tesseract-ocr-deu     # macOS: brew install tesseract tesseract-lang
pip install -r requirements.txt
```

Beim ersten Start wird die Wortliste von
[davidak/wortliste](https://github.com/davidak/wortliste) (~240 000 Wortformen)
nach `~/.cache/wortfeld/` geladen. Sie ist nicht im Repo enthalten, weil Teile
der Quellen unter CC BY-NC stehen. Mit `--woerterbuch datei.txt` lässt sich
eine eigene Liste (ein Wort pro Zeile) verwenden.

## Verwendung

```bash
python3 wortfeld.py feld.png                         # Boggle-Modus (benachbarte Felder)
python3 wortfeld.py feld.png --modus suchsel         # gerade Linien in 8 Richtungen
python3 wortfeld.py feld.png --min 5 --pfade         # ab 5 Buchstaben, mit Koordinaten
python3 wortfeld.py feld.png --nur-erkennen          # nur prüfen, was erkannt wurde
python3 wortfeld.py --raster "HAUS/ÄRTE/BROT/ENDE"   # ohne Bild
python3 wortfeld.py --raster "QU A L E/E L L E/S T A R/T E I N"   # Mehrbuchstaben-Felder
```

Nach der Erkennung wird das Feld angezeigt und kann vor der Suche korrigiert
werden (abschalten mit `--ohne-rueckfrage`).

Optionen: `--umlaute-ersetzen` behandelt Ä/Ö/Ü im Wörterbuch als AE/OE/UE
(für Spiele ohne Umlaut-Felder). ß wird immer als SS behandelt.

## Wie die Bilderkennung funktioniert

1. Adaptive Binarisierung (funktioniert für Plättchen und für Schrift auf Papier),
   Rauschen wird per Morphologie entfernt.
2. Zeichen-Kandidaten werden nach Höhe gruppiert; die Gruppe mit «Anzahl × Höhe»
   gewinnt – so werden kleine Punktzahlen auf Spielsteinen ignoriert.
3. Die Zeichenmittelpunkte werden zu Zeilen und Spalten geclustert → Rastergrösse.
4. Pro Feld wird der Buchstabenkörper ausgeschnitten, Umlautpunkte werden
   geometrisch erkannt.
5. Jede Rasterzeile wird als normierte Textzeile an Tesseract gegeben (Einzelzeichen-
   OCR ist bei Tesseract notorisch unzuverlässig); Lücken werden mit einer
   Mehrfach-Abstimmung über Einzelzeichen-Modi gefüllt.

## Bekannte Grenzen

- Stark perspektivisch verzerrte oder schräge Fotos (> ca. 3°) werden nicht entzerrt.
- Q wird gelegentlich als O gelesen – Rückfrage nutzen.
- Leere Felder (z. B. Scrabble-Brett mit Lücken) werden nicht unterstützt; das
  Raster muss vollständig gefüllt sein.
- Die Wortliste enthält auch Eigennamen (z. B. NORBERT); eine zuverlässige
  Trennung ist mit dieser Liste nicht möglich.
