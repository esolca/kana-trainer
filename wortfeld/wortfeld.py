#!/usr/bin/env python3
"""
Wortfeld-Löser: liest ein Buchstabenfeld aus einem Bild und sucht alle
deutschen Wörter darin.

Zwei Spielarten:
  boggle   – Wörter entstehen aus benachbarten Feldern (8 Richtungen,
             jedes Feld höchstens einmal pro Wort). Standard.
  suchsel  – Wörter stehen gerade in einer Linie (waagrecht, senkrecht,
             diagonal, vorwärts und rückwärts).

Beispiele:
  python3 wortfeld.py bild.png
  python3 wortfeld.py bild.png --modus suchsel --min 4
  python3 wortfeld.py --raster "TEST/HAUS/ENDE/BROT"      # ohne Bild
  python3 wortfeld.py bild.png --nur-erkennen              # nur OCR prüfen
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from pathlib import Path

WOERTERBUCH_URL = "https://raw.githubusercontent.com/davidak/wortliste/master/wortliste.txt"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "wortfeld" / "wortliste.txt"

ERLAUBT = "ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ"
NACHBARN = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


# ---------------------------------------------------------------------------
# Bildanalyse
# ---------------------------------------------------------------------------

def _gruppieren(werte: list[float], toleranz: float) -> list[float]:
    """Fasst nahe beieinanderliegende Koordinaten zu Zeilen/Spalten zusammen."""
    gruppen: list[list[float]] = []
    for w in sorted(werte):
        if gruppen and w - gruppen[-1][-1] <= toleranz:
            gruppen[-1].append(w)
        else:
            gruppen.append([w])
    return [sum(g) / len(g) for g in gruppen]


def bild_zu_raster(pfad: str, debug: bool = False) -> list[list[str]]:
    try:
        import cv2
        import numpy as np
        import pytesseract
    except ImportError as e:
        sys.exit(f"Fehlendes Paket ({e.name}). Installieren mit:\n"
                 "  pip install opencv-python-headless pytesseract\n"
                 "  sowie Tesseract mit deutschem Sprachpaket (z. B. apt install tesseract-ocr tesseract-ocr-deu)")

    bild = cv2.imread(pfad)
    if bild is None:
        sys.exit(f"Bild nicht lesbar: {pfad}")

    # Kleine Bilder hochskalieren – Tesseract mag Buchstaben ab ca. 30 px Höhe.
    if max(bild.shape[:2]) < 800:
        f = 800 / max(bild.shape[:2])
        bild = cv2.resize(bild, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)

    grau = cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY)
    grau = cv2.GaussianBlur(grau, (3, 3), 0)

    # Adaptive Schwelle: funktioniert für helle Plättchen auf dunklem Grund
    # ebenso wie für schwarze Schrift auf weissem Papier.
    block = max(15, (min(grau.shape) // 20) | 1)
    binaer = cv2.adaptiveThreshold(grau, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY_INV, block, 10)
    # Feines Rauschen (Bildkörnung, JPEG-Artefakte) entfernen.
    binaer = cv2.morphologyEx(binaer, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    # Umlaut-Punkte mit dem Grundbuchstaben verschmelzen (vertikal dilatieren).
    kern = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(3, grau.shape[0] // 120)))
    verbunden = cv2.dilate(binaer, kern)

    n, _, stats, _ = cv2.connectedComponentsWithStats(verbunden, 8)
    h_img, w_img = grau.shape
    kandidaten = []
    for i in range(1, n):
        x, y, w, h, flaeche = stats[i]
        if h < h_img * 0.02 or h > h_img * 0.5:
            continue                      # Rauschen bzw. Rahmen/Plättchen
        if w > h * 2.5 or h > w * 8 and h > h_img * 0.15:
            continue                      # Linien
        dichte = flaeche / (w * h)
        if dichte > 0.9:
            continue                      # gefüllte Flächen
        kandidaten.append((x, y, w, h))

    if len(kandidaten) < 4:
        sys.exit("Konnte keine Buchstaben im Bild finden. Tipp: --raster verwenden.")

    # Typische Buchstabenhöhe bestimmen. Achtung: Spiele wie Wordfeud/Scrabble
    # haben gleich viele kleine Punktzahlen wie Buchstaben – deshalb nach Höhe
    # gruppieren und die grösste Gruppe nehmen, die ähnlich häufig vorkommt.
    gruppen: list[list[int]] = []
    for h in sorted((k[3] for k in kandidaten), reverse=True):
        if gruppen and h >= gruppen[-1][0] * 0.75:
            gruppen[-1].append(h)
        else:
            gruppen.append([h])
    # Bewertung: Anzahl × Höhe – bevorzugt viele grosse Zeichen gegenüber
    # vielen kleinen (Punktzahlen, Bildrauschen).
    gewaehlt = max((g for g in gruppen if len(g) >= 4), key=lambda g: len(g) * g[len(g) // 2],
                   default=max(gruppen, key=len))
    median_h = gewaehlt[len(gewaehlt) // 2]
    kandidaten = [k for k in kandidaten if 0.7 * median_h <= k[3] <= 1.5 * median_h]

    mitten_x = [x + w / 2 for x, y, w, h in kandidaten]
    mitten_y = [y + h / 2 for x, y, w, h in kandidaten]
    zeilen = _gruppieren(mitten_y, median_h * 0.6)
    spalten = _gruppieren(mitten_x, median_h * 0.6)

    # Zeilen/Spalten mit wenigen Treffern sind meist Überschriften o. ä.
    def belegt(zentren, werte):
        zaehler = [0] * len(zentren)
        for w in werte:
            zaehler[min(range(len(zentren)), key=lambda j: abs(zentren[j] - w))] += 1
        return zaehler

    zz, sz = belegt(zeilen, mitten_y), belegt(spalten, mitten_x)
    zeilen = [z for z, c in zip(zeilen, zz) if c >= max(2, len(spalten) * 0.4)]
    spalten = [s for s, c in zip(spalten, sz) if c >= max(2, len(zeilen) * 0.4)]
    if not zeilen or not spalten:
        sys.exit("Rasterstruktur nicht erkennbar. Tipp: --raster verwenden.")

    abst_y = (zeilen[-1] - zeilen[0]) / max(1, len(zeilen) - 1) if len(zeilen) > 1 else median_h * 2
    abst_x = (spalten[-1] - spalten[0]) / max(1, len(spalten) - 1) if len(spalten) > 1 else median_h * 2
    halb_y, halb_x = int(abst_y * 0.45), int(abst_x * 0.45)

    if debug:
        print(f"[debug] {len(kandidaten)} Zeichen, {len(zeilen)} Zeilen × {len(spalten)} Spalten, "
              f"Buchstabenhöhe ≈ {median_h}px", file=sys.stderr)

    # Pro Zelle: Hauptzeichen ausschneiden und Umlautpunkte separat erkennen.
    zellen = []
    for cy in zeilen:
        reihe = []
        for cx in spalten:
            y0, y1 = max(0, int(cy - halb_y)), min(h_img, int(cy + halb_y))
            x0, x1 = max(0, int(cx - halb_x)), min(w_img, int(cx + halb_x))
            reihe.append(_zelle_zerlegen(binaer[y0:y1, x0:x1], cv2, np))
        zellen.append(reihe)

    # Tesseract erkennt einzelne Zeichen schlecht, ganze Zeilen aber gut.
    # Deshalb jede Rasterzeile als normierte Textzeile zusammensetzen.
    raster: list[list[str]] = []
    for reihe in zellen:
        basis = _zeile_ocr([z[0] for z in reihe], cv2, np, pytesseract)
        ergebnis = []
        for (koerper, umlaut), b in zip(reihe, basis):
            if not b and koerper is not None:
                b = _einzel_ocr(koerper, cv2, np, pytesseract)
            if not b:
                ergebnis.append("?")
                continue
            if umlaut and b in "AOU":
                b = {"A": "Ä", "O": "Ö", "U": "Ü"}[b]
            ergebnis.append(b)
        raster.append(ergebnis)
    return raster


ZEICHEN_H = 40   # Normhöhe eines Buchstabens für Tesseract
SLOT = 90        # Breite eines Buchstabenplatzes in der zusammengesetzten Zeile


def _normieren(koerper, cv2):
    f = ZEICHEN_H / koerper.shape[0]
    b = max(1, min(int(koerper.shape[1] * f), SLOT - 10))
    return cv2.resize(koerper, (b, ZEICHEN_H), interpolation=cv2.INTER_AREA)


def _zeile_ocr(koerper_liste, cv2, np, pytesseract) -> list[str]:
    n = len(koerper_liste)
    zeile = np.full((ZEICHEN_H + 40, SLOT * n + 40), 255, np.uint8)
    for k, koerper in enumerate(koerper_liste):
        if koerper is None:
            continue
        z = _normieren(koerper, cv2)
        x = 20 + k * SLOT + (SLOT - z.shape[1]) // 2
        zeile[20:20 + ZEICHEN_H, x:x + z.shape[1]] = z
    ergebnis = [""] * n
    konfig = "--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    boxen = pytesseract.image_to_boxes(zeile, lang="deu", config=konfig)
    for eintrag in boxen.splitlines():
        teile = eintrag.split()
        if len(teile) < 5:
            continue
        zeichen, links, rechts = teile[0], int(teile[1]), int(teile[3])
        slot = int(((links + rechts) / 2 - 20) // SLOT)
        if 0 <= slot < n:
            if not ergebnis[slot]:
                ergebnis[slot] = zeichen
            elif ergebnis[slot] == "Q" and zeichen == "U":
                ergebnis[slot] = "QU"         # Boggle-Würfel «Qu»
            else:
                ergebnis[slot] = ""           # zwei Treffer im selben Platz → später einzeln prüfen
    return ergebnis


def _einzel_ocr(koerper, cv2, np, pytesseract) -> str:
    """Rückfallebene: mehrere Tesseract-Modi abstimmen lassen."""
    stimmen: dict[str, int] = {}
    for hoehe in (32, 48):
        f = hoehe / koerper.shape[0]
        z = cv2.resize(koerper, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        z = cv2.copyMakeBorder(z, 15, 15, 15, 15, cv2.BORDER_CONSTANT, value=255)
        for psm in (10, 13, 8):
            t = pytesseract.image_to_string(
                z, lang="deu", config=f"--psm {psm} -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ")
            t = t.strip().upper()
            if len(t) == 1:
                stimmen[t] = stimmen.get(t, 0) + 1
    return max(stimmen, key=stimmen.get) if stimmen else ""


def _zelle_zerlegen(zelle, cv2, np):
    """Liefert (Buchstabenkörper als schwarz-auf-weiss-Bild, hat_umlautpunkte)."""
    n, labels, stats, zentren = cv2.connectedComponentsWithStats(zelle, 8)
    if n <= 1:
        return None, False
    h, w = zelle.shape

    def wert(i):
        x, y, bw, bh, fl = stats[i]
        if bw > w * 0.9 or bh > h * 0.9:
            return -1                     # Plättchenrahmen
        cx, cy = zentren[i]
        abstand = ((cx - w / 2) ** 2 + (cy - h / 2) ** 2) ** 0.5
        return fl / (1 + abstand / (min(h, w) * 0.25))

    haupt = max(range(1, n), key=wert)
    if wert(haupt) <= 0:
        return None, False
    hx, hy, hw, hh, hfl = stats[haupt]
    maske = (labels == haupt)
    punkte = 0
    for i in range(1, n):
        if i == haupt:
            continue
        x, y, bw, bh, fl = stats[i]
        ueber_x = x < hx + hw and x + bw > hx
        if ueber_x and y + bh <= hy + hh * 0.15 and y >= hy - hh * 0.6 and bh < hh * 0.35:
            # Fleck direkt über dem Buchstaben – nur zählen, wenn er gross genug
            # ist, um ein Punkt zu sein (sonst Rauschen). Ein breiter Fleck
            # entspricht zwei verschmolzenen Punkten.
            if fl >= hfl * 0.02 and bh >= hh * 0.08:
                punkte += 2 if bw >= hw * 0.45 else 1
        elif ueber_x and y >= hy - hh * 0.1 and y + bh <= hy + hh * 1.1 and fl > hfl * 0.1:
            maske |= (labels == i)        # zweiteilige Zeichen (z. B. Serifen-i, Bruchstücke)
    ys, xs = np.where(maske)
    koerper = np.where(maske[ys.min():ys.max() + 1, xs.min():xs.max() + 1], 0, 255).astype(np.uint8)
    return koerper, punkte >= 2


# ---------------------------------------------------------------------------
# Wörterbuch
# ---------------------------------------------------------------------------

def normalisieren(wort: str, umlaute_ersetzen: bool) -> str:
    w = wort.upper().replace("ß", "SS").replace("ẞ", "SS")
    if umlaute_ersetzen:
        w = w.replace("Ä", "AE").replace("Ö", "OE").replace("Ü", "UE")
    return w


def woerterbuch_laden(pfad: str | None, umlaute_ersetzen: bool, min_len: int) -> set[str]:
    if pfad is None:
        if not CACHE.exists():
            print(f"Lade Wörterbuch herunter nach {CACHE} …", file=sys.stderr)
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = CACHE.with_suffix(".tmp")
            urllib.request.urlretrieve(WOERTERBUCH_URL, tmp)
            tmp.rename(CACHE)
        pfad = str(CACHE)
    woerter = set()
    with open(pfad, encoding="utf-8") as f:
        for zeile in f:
            w = normalisieren(zeile.strip(), umlaute_ersetzen)
            if len(w) >= min_len and all(c in ERLAUBT for c in w):
                woerter.add(w)
    return woerter


def trie_bauen(woerter: set[str]) -> dict:
    wurzel: dict = {}
    for w in woerter:
        knoten = wurzel
        for c in w:
            knoten = knoten.setdefault(c, {})
        knoten["$"] = w
    return wurzel


# ---------------------------------------------------------------------------
# Löser
# ---------------------------------------------------------------------------

def loese_boggle(raster, trie, min_len):
    zeilen, spalten = len(raster), len(raster[0])
    gefunden: dict[str, list[tuple[int, int]]] = {}

    def suche(r, c, knoten, pfad, besucht):
        for ch in raster[r][c]:                     # "QU" = zwei Schritte im Trie
            knoten = knoten.get(ch)
            if knoten is None:
                return
        pfad.append((r, c))
        besucht.add((r, c))
        wort = knoten.get("$")
        if wort and len(wort) >= min_len and wort not in gefunden:
            gefunden[wort] = list(pfad)
        for dr, dc in NACHBARN:
            nr, nc = r + dr, c + dc
            if 0 <= nr < zeilen and 0 <= nc < spalten and (nr, nc) not in besucht:
                suche(nr, nc, knoten, pfad, besucht)
        pfad.pop()
        besucht.discard((r, c))

    for r in range(zeilen):
        for c in range(spalten):
            suche(r, c, trie, [], set())
    return gefunden


def loese_suchsel(raster, woerter, min_len):
    zeilen, spalten = len(raster), len(raster[0])
    gefunden: dict[str, list[tuple[int, int]]] = {}
    for r in range(zeilen):
        for c in range(spalten):
            for dr, dc in NACHBARN:
                wort, pfad = "", []
                nr, nc = r, c
                while 0 <= nr < zeilen and 0 <= nc < spalten:
                    wort += raster[nr][nc]
                    pfad.append((nr, nc))
                    if len(wort) >= min_len and wort in woerter and wort not in gefunden:
                        gefunden[wort] = list(pfad)
                    nr += dr
                    nc += dc
    return gefunden


# ---------------------------------------------------------------------------
# Ein-/Ausgabe
# ---------------------------------------------------------------------------

def raster_parsen(text: str) -> list[list[str]]:
    reihen = [r.strip().upper() for r in text.replace(",", "/").replace("\n", "/").split("/") if r.strip()]
    raster = []
    for r in reihen:
        # Mit Leerzeichen getrennt → jedes Token ist ein Feld (erlaubt "QU A L E"),
        # sonst ist jedes Zeichen ein Feld.
        raster.append(r.split() if " " in r else list(r))
    if len({len(r) for r in raster}) != 1:
        sys.exit("Alle Zeilen des Rasters müssen gleich lang sein.")
    return raster


def raster_zeigen(raster) -> str:
    return "\n".join("  " + " ".join(f"{z:<2}" for z in reihe) for reihe in raster)


def interaktiv_korrigieren(raster):
    print("\nErkanntes Feld:")
    print(raster_zeigen(raster))
    print("\nStimmt das? [Enter] = ja, sonst korrigiertes Feld eingeben "
          "(Zeilen mit / trennen, z. B. ABCD/EFGH/…; für Mehrbuchstaben-Felder\n"
          "Leerzeichen verwenden, z. B. QU A L E/…):")
    eingabe = input("> ").strip()
    return raster_parsen(eingabe) if eingabe else raster


def main():
    ap = argparse.ArgumentParser(description="Buchstabenfeld aus Bild lesen und deutsche Wörter finden.")
    ap.add_argument("bild", nargs="?", help="Bilddatei (PNG/JPG)")
    ap.add_argument("--raster", help="Feld direkt angeben statt Bild, z. B. 'ABCD/EFGH/IJKL/MNOP'")
    ap.add_argument("--modus", choices=["boggle", "suchsel"], default="boggle",
                    help="boggle = benachbarte Felder (Standard), suchsel = gerade Linien")
    ap.add_argument("--min", type=int, default=3, help="minimale Wortlänge (Standard 3)")
    ap.add_argument("--woerterbuch", help="eigene Wortliste (ein Wort pro Zeile, UTF-8)")
    ap.add_argument("--umlaute-ersetzen", action="store_true",
                    help="Ä/Ö/Ü im Wörterbuch als AE/OE/UE behandeln (für Felder ohne Umlaute)")
    ap.add_argument("--pfade", action="store_true", help="Koordinaten (Zeile,Spalte) jedes Wortes zeigen")
    ap.add_argument("--nur-erkennen", action="store_true", help="nur das erkannte Feld ausgeben")
    ap.add_argument("--ohne-rueckfrage", action="store_true", help="erkanntes Feld nicht bestätigen lassen")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    if args.raster:
        raster = raster_parsen(args.raster)
    elif args.bild:
        raster = bild_zu_raster(args.bild, args.debug)
        if args.nur_erkennen:
            print(raster_zeigen(raster))
            return
        if not args.ohne_rueckfrage and sys.stdin.isatty():
            raster = interaktiv_korrigieren(raster)
        else:
            print("Erkanntes Feld:\n" + raster_zeigen(raster) + "\n")
    else:
        ap.error("Bild oder --raster angeben.")

    if any("?" in z for reihe in raster for z in reihe):
        print("Warnung: unlesbare Felder (?) – diese werden nie Teil eines Wortes.", file=sys.stderr)

    woerter = woerterbuch_laden(args.woerterbuch, args.umlaute_ersetzen, args.min)
    if args.modus == "boggle":
        gefunden = loese_boggle(raster, trie_bauen(woerter), args.min)
    else:
        gefunden = loese_suchsel(raster, woerter, args.min)

    if not gefunden:
        print("Keine Wörter gefunden.")
        return

    sortiert = sorted(gefunden.items(), key=lambda kv: (-len(kv[0]), kv[0]))
    print(f"{len(sortiert)} Wörter gefunden ({args.modus}, ab {args.min} Buchstaben):")
    aktuelle_laenge = None
    for wort, pfad in sortiert:
        if len(wort) != aktuelle_laenge:
            aktuelle_laenge = len(wort)
            print(f"\n— {aktuelle_laenge} Buchstaben —")
        if args.pfade:
            print(f"  {wort:<20} " + " → ".join(f"({r + 1},{c + 1})" for r, c in pfad))
        else:
            print(f"  {wort}")


if __name__ == "__main__":
    main()
