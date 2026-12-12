# Hinweise für Claude

## Arbeitsweise
- Keine Aussagen über konkreten Code (Fehler, Schwächen, Verhalten), ohne die Stelle vorher gelesen zu haben. Ungeprüftes ausdrücklich als Vermutung kennzeichnen.
- IDs, Commit-SHAs, Versionen, Pfade und Namen nie raten oder ergänzen – nachschlagen.

## Projekt
- Kana Trainer: Web-App (PWA) in `Kana-Trainer-Web/`, ohne Build-Schritt. GitHub Pages veröffentlicht den Ordner bei jedem Push auf `main`.
- Es gibt eine native iOS/iPadOS-App im separaten Repo `esolca/kana-trainer-ios` (SwiftUI, Logik in `KanaKit/Sources/KanaCore`). Logik, Konstanten und Speicherformat laufen parallel, z. B. `MAXW`/`MAXCOUNT` in `app.js` ↔ `maxWeight`/`Stats.maxCount` in `TrainerState.swift`. Bei Änderungen an der Trainingslogik sagen, ob die iOS-App nachgezogen werden muss.

## Regeln für Änderungen
- Version: einzige Quelle ist `#appVersion` in `Kana-Trainer.html` (SemVer). Bei jeder Änderung an der App erhöhen und im Commit-Titel nennen, z. B. `… (v1.3.5)`.
- Die CSP erlaubt nur eigene Dateien: kein Inline-JS, kein Inline-CSS, keine externen Ressourcen.
- Neue Dateien in `FILES` in `sw.js` eintragen, sonst fehlen sie offline.
- Der gespeicherte Lernstand (`kana-trainer-v3` in localStorage, gleiches Format wie in der iOS-App) darf nicht verloren gehen. Formatänderungen nur mit Migration und in beiden Apps.
- Oberfläche englisch; Code-Kommentare und Commit-Messages deutsch.

## Testen
- Keine Test-Suite. Prüfen im Browser mit Playwright über einen lokalen HTTP-Server (`python3 -m http.server` in `Kana-Trainer-Web/`). Der Service Worker läuft dort nicht, er wird nur unter https registriert.
