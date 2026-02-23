# Rail Cable UI – Bedienung

## Grundprinzip
- Jede Entität (Hersteller, Decoder, Gleise, Blöcke, Weichen, Weichenstraßen, LEDs, Signale, Kabel) hat:
  - Liste/Übersicht (Suche/Filter)
  - „Neu“ / „Bearbeiten“-Maske
  - Import-Funktion (SQL und/oder CSV – je nach Entität)

## Navigation
Oben in der WebUI:
- Hersteller
- Decoder
- Gleise
- Blöcke
- Weichen
- Weichenstrassen
- LEDs
- Signale
- Kabel

## Neue Einträge anlegen
Auf jeder Eingabeseite gibt es:
- **„Neuen Eintrag hinzufügen“** (öffnet sofort eine leere Maske)
- (je nach Seite) **„Import …“** zum schnellen Vorbefüllen

## Kabel erfassen (wichtig)
Seite **Kabel → Kabel neu**:
- Kabelnummer (CableNo)
- Farbe (optional)
- Decoderzuordnung (SX Adresse + Pin)
- Endpoint (Block/Weiche/LED/Signal-Terminal)

Die Kabelübersicht zeigt:
- ob ein Kabel „vollständig“ ist (Decoder+Endpoint gesetzt)
- Filter „Offen / Vollständig“

## Import (Buttons „Import XXX“)
- Import kann je Entität als **SQL** oder **CSV** erfolgen (je nach Button-Auswahl).
- SQL-Import führt eine `.sql` Datei aus, CSV-Import liest CSV und erzeugt/aktualisiert Datensätze.

## Druckansichten
Auf jeder Übersicht gibt es **„Druckansicht“**.
Zusätzlich:
- **Kabelübersicht**: Button **„Druck Kabel-Report“** (kabelzentrierte Gesamtübersicht)

Drucken:
- In der Druckansicht auf **„Drucken“** klicken (oder Browser: Strg+P).

## Typische Reihenfolge für Aufbau
1. Hersteller
2. Decoder (+ Pins werden automatisch erzeugt)
3. Gleise
4. Blöcke (auf Gleis positionieren)
5. TrackSections/Terminals werden automatisch erzeugt (Block/Brems links/rechts)
6. Weichen, Weichenstrassen
7. LEDs, Signale
8. Kabel (Decoderpin + Endpoint)

