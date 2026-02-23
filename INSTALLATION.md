# Rail Cable UI – Installation (SQLite)

## Variante A: Lokal (Python)

Voraussetzungen:
- Python 3.12
- (Optional) `make` / build-tools sind i. d. R. nicht nötig

### 1) Projekt entpacken
ZIP entpacken, dann in den Projektordner wechseln:

```bash
cd rail_cable_ui_sqlite
```

### 2) Virtuelle Umgebung + Abhängigkeiten
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3) Datenbank initialisieren
Dadurch wird `rail.db` (SQLite) angelegt und mit Schema + Basistabellen befüllt:

```bash
rm -f rail.db
python init_db.py
```

### 4) Web-UI starten
```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Öffnen: http://127.0.0.1:8000


## Variante B: Docker (empfohlen für „läuft einfach“)

Voraussetzungen:
- Docker + Docker Compose

### 1) Projektordner
```bash
cd rail_cable_ui_sqlite
```

### 2) Starten
```bash
docker compose up --build
```

Öffnen: http://127.0.0.1:8000

### Daten-Persistenz
Im Projektordner wird `./data` gemountet:
- `./data/rail.db` (Datenbank)
- `./data/imports/*.sql` (Import-SQL-Dateien)

Wenn `./data/rail.db` fehlt, wird sie beim Containerstart automatisch erzeugt.


## Import-Dateien (SQL)
Die Import-Dateien liegen im Ordner:
- lokal: `./imports`
- docker: `./data/imports` (wird beim Start mit Default-Dateien befüllt)

Beispiele:
- `manufacturers.sql`
- `decoders.sql`
- `tracks.sql`
- …

