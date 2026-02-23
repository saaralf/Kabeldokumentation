# Rail Cable UI (SQLite)

## Installation

```bash
cd rail_cable_ui_sqlite
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python init_db.py
```

## Start

```bash
source .venv/bin/activate
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Browser: http://127.0.0.1:8000

## Hinweise

- SQLite DB-Datei: `rail.db` (konfigurierbar via `RAIL_DB_PATH` in `.env`)
- `init_db.py` legt Zentralen/Busse + Adressen (1..112) an.
- Die UI nutzt aktuell Default-Bus **BusNo=1** (typisch Zubehör/Belegt/Funktionsdecoder).


## Neu in v2
- Gleise (Tracks): /tracks
- Weichenstrassen (Routes): /routes
- Block kann einem Gleis zugeordnet werden (optional) + Weichenliste (CSV) im Block.
- Decoder-Adressen: keine Einschränkung mehr nach DecoderKind (nur 1..112 + Bus0 nur LOCO).


## Import (Seed / SQL / CSV)

Auf jeder Eingabeseite gibt es einen Button **Import XXX**. Dieser führt auf eine Import-Seite, auf der du wählen kannst:

- **Seed Import**: Demo-Daten einfügen/aktualisieren
- **SQL Import**: führt `imports/<entity>.sql` aus (z. B. `imports/manufacturers.sql`)
- **CSV Import**: Upload einer CSV-Datei (Spalten siehe Import-Seite)

Die SQL-Dateien liegen im Projektordner `imports/`.
