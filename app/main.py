from fastapi import FastAPI, Request, Form, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates
from typing import Optional
from urllib.parse import quote
from pathlib import Path
import os, shutil
import csv, io

from .db import (
    db_conn, fetchall, fetchone,
    list_cables, get_cable_edit, upsert_cable, resolve_decoder_pin_id,
    check_decoder_pin_conflict, list_endpoint_options, check_endpoint_conflict,
    upsert_decoder_mapping, clear_decoder_mapping, insert_endpoint_mapping,
    list_manufacturers, get_manufacturer, upsert_manufacturer, list_manufacturer_choices,
    list_decoders, get_decoder, upsert_decoder, rebuild_decoder_pins, list_decoder_pins,
    list_tracks, get_track, upsert_track, list_track_choices,
    list_blocks, get_block, upsert_block, ensure_block_sections_and_terminals, set_block_turnouts_by_codes,
    list_turnouts, get_turnout, upsert_turnout, ensure_turnout_terminals,
    list_routes, get_route, upsert_route, set_route_turnouts_from_text, list_block_choices,
    list_leds, get_led, upsert_led, ensure_led_terminals,
    list_signals, get_signal, upsert_signal, ensure_signal_terminals
)

app = FastAPI(title="Rail Cable UI (Localhost)")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

@app.get("/", response_class=HTMLResponse)
def root():
    return RedirectResponse(url="/cables", status_code=302)


# -----------------------
# Import helper (Demo/Seed)
# -----------------------
def _add_msg(url: str, msg: str) -> str:
    if not url:
        url = "/"
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}msg={quote(msg)}"

def _seed_manufacturers(cur) -> int:
    rows = [
        ("RAUTENHAUS","rautenhaus digital","RMX7 / Selectrix / Selectrix2 Zentralen & Module","https://www.rautenhaus-digital.de/",""),
        ("DIGIRAIL","DIGIRAIL","SelecTrix® Baugruppen & Software (historisch: MÜT)","https://digirail.de/",""),
        ("MTTM","MTTM","Selectrix‑Komponenten (Kleinserie)","https://www.mttm.de/",""),
        ("DH","Doehler & Haass","Decoder & Komponenten (u. a. SelecTRIX®/DCC)","https://doehler-haass.de/cms/",""),
        ("TRIX","TRIX","Selectrix (Produktlinie/Marke)","https://www.trix.de/",""),
        ("STAERZ","Modellbahn Digital Peter Stärz","Selectrix‑Komponenten (u. a. Vertrieb D&H)","https://www.firma-staerz.de/",""),
        ("UHLENBROCK","Uhlenbrock","Selectrix‑kompatible Multiprotokoll‑Decoder/Zubehör","https://www.uhlenbrock.de/",""),
        ("CT","cT Elektronik (Tran)","Selectrix‑Decoder (historisch)","", "Hinweis: laut Quelle geschlossen (2022)."),
        ("UWEMAGNUS","Uwe Magnus","Selectrix Selbstbauprojekte (Handregler, Interface, Besetztmelder, Funktionsdecoder, u.a.)","https://www.uwe-magnus.de/",""),
        ("MARTSCH","SchnorpsTronik (Norbert Martsch)","SX‑Elektronik & Modelleisenbahn (Selectrix‑Selbstbau/Module)","https://www.schnorpstronik.de/","Alternative Domain: https://www.norbert-martsch.de/"),
        ("OPENSX","OpenSX","OpenSource Hard-/Software rund um Selectrix (Arduino/AVR Projekte)","https://opensx.net/","GitHub: https://github.com/opensx"),
    ]
    cur.executemany(
        """INSERT INTO Manufacturer(ManufacturerCode, ManufacturerName, ProductDesignation, Website, Note)
            VALUES (?,?,?,?,?)
            ON CONFLICT(ManufacturerCode) DO UPDATE SET
              ManufacturerName=excluded.ManufacturerName,
              ProductDesignation=excluded.ProductDesignation,
              Website=excluded.Website,
              Note=excluded.Note
        """, rows
    )
    return len(rows)

def _seed_tracks(cur) -> int:
    rows = [
        ("G1","Hauptgleis",""),
        ("G2","Nebengleis",""),
        ("G3","Bahnhof 1",""),
        ("G4","Bahnhof 2",""),
    ]
    cur.executemany(
        """INSERT INTO Track(TrackCode, TrackName, Note)
            VALUES (?,?,?)
            ON CONFLICT(TrackCode) DO UPDATE SET
              TrackName=excluded.TrackName,
              Note=excluded.Note
        """, rows
    )
    return len(rows)

def _seed_turnouts(cur) -> int:
    rows = [("W1","Weiche 1"),("W2","Weiche 2"),("W3","Weiche 3")]
    for code,name in rows:
        cur.execute(
            """INSERT INTO Turnout(TurnoutCode, TurnoutName)
                VALUES (?,?)
                ON CONFLICT(TurnoutCode) DO UPDATE SET TurnoutName=excluded.TurnoutName
            """, (code, name)
        )
        r = cur.execute("SELECT TurnoutId FROM Turnout WHERE TurnoutCode=?", (code,)).fetchone()
        if r:
            ensure_turnout_terminals(cur, int(r["TurnoutId"]))
    return len(rows)

def _seed_blocks(cur) -> int:
    # ensure tracks exist
    _seed_tracks(cur)
    trow = cur.execute("SELECT TrackId FROM Track WHERE TrackCode='G1'").fetchone()
    track_id = int(trow["TrackId"]) if trow else None
    rows = [
        ("B1","Block 1", track_id, 1, "W1"),
        ("B2","Block 2", track_id, 2, "W1,W2"),
        ("B3","Block 3", track_id, 3, ""),
    ]
    for code,name,tid,pos,turnouts in rows:
        cur.execute(
            """INSERT INTO Block(BlockCode, BlockName, TrackId, TrackPos)
                VALUES (?,?,?,?)
                ON CONFLICT(BlockCode) DO UPDATE SET
                  BlockName=excluded.BlockName,
                  TrackId=excluded.TrackId,
                  TrackPos=excluded.TrackPos
            """, (code,name,tid,pos)
        )
        brow = cur.execute("SELECT BlockId FROM Block WHERE BlockCode=?", (code,)).fetchone()
        if brow:
            bid = int(brow["BlockId"])
            ensure_block_sections_and_terminals(cur, bid)
            if turnouts:
                set_block_turnouts_by_codes(cur, bid, turnouts)
    return len(rows)

def _seed_leds(cur) -> int:
    rows = [("LED1","LED 1","A,K")]
    for code,name,terms in rows:
        cur.execute(
            """INSERT INTO Led(LedCode, LedName)
                VALUES (?,?)
                ON CONFLICT(LedCode) DO UPDATE SET LedName=excluded.LedName
            """, (code,name)
        )
        r = cur.execute("SELECT LedId FROM Led WHERE LedCode=?", (code,)).fetchone()
        if r:
            ensure_led_terminals(cur, int(r["LedId"]), terms)
    return len(rows)

def _seed_signals(cur) -> int:
    rows = [("S1","Signal 1","HP0,HP1,HP2,COM")]
    for code,name,terms in rows:
        cur.execute(
            """INSERT INTO Signal(SignalCode, SignalName)
                VALUES (?,?)
                ON CONFLICT(SignalCode) DO UPDATE SET SignalName=excluded.SignalName
            """, (code,name)
        )
        r = cur.execute("SELECT SignalId FROM Signal WHERE SignalCode=?", (code,)).fetchone()
        if r:
            ensure_signal_terminals(cur, int(r["SignalId"]), terms)
    return len(rows)

def _seed_routes(cur) -> int:
    _seed_blocks(cur)
    fb = cur.execute("SELECT BlockId FROM Block WHERE BlockCode='B1'").fetchone()
    tb = cur.execute("SELECT BlockId FROM Block WHERE BlockCode='B2'").fetchone()
    if not fb or not tb:
        return 0
    cur.execute(
        """INSERT INTO Route(RouteCode, RouteName, FromBlockId, ToBlockId, Note)
            VALUES (?,?,?,?,?)
            ON CONFLICT(RouteCode) DO UPDATE SET
              RouteName=excluded.RouteName,
              FromBlockId=excluded.FromBlockId,
              ToBlockId=excluded.ToBlockId,
              Note=excluded.Note
        """, ("R1","B1 nach B2", int(fb["BlockId"]), int(tb["BlockId"]), "")
    )
    r = cur.execute("SELECT RouteId FROM Route WHERE RouteCode='R1'").fetchone()
    if r:
        set_route_turnouts_from_text(cur, int(r["RouteId"]), "W1=STRAIGHT\nW2=DIVERGING")
    return 1

def _seed_decoders(cur) -> int:
    # Default bus is BusNo=1 (Accessory bus). Uses db.py logic.
    # Create two decoders and rebuild pins.
    did1 = upsert_decoder(cur, None, "FUNCTION", 51, 8, "Funktionsdecoder 51", None)
    rebuild_decoder_pins(cur, did1, "FUNCTION", 8)
    did2 = upsert_decoder(cur, None, "OCCUPANCY", 60, 8, "Besetztmelder 60", None)
    rebuild_decoder_pins(cur, did2, "OCCUPANCY", 8)
    return 2

def _seed_cables(cur) -> int:
    rows = [(i, "RED" if i % 2 else "BLUE", "") for i in range(1, 11)]
    cur.executemany(
        """INSERT INTO Cable(CableNo, Color, Note)
            VALUES (?,?,?)
            ON CONFLICT(CableNo) DO UPDATE SET Color=excluded.Color, Note=excluded.Note
        """, rows
    )
    return len(rows)


@app.get("/import/{entity}", response_class=HTMLResponse)
def import_page(request: Request, entity: str, return_to: str = ""):
    entity = (entity or "").strip().lower()
    labels = {
        "manufacturers": "Hersteller",
        "tracks": "Gleise",
        "blocks": "Blöcke",
        "turnouts": "Weichen",
        "routes": "Weichenstrassen",
        "decoders": "Decoder",
        "cables": "Kabel",
        "leds": "LEDs",
        "signals": "Signale",
    }
    columns = {
        "manufacturers": "ManufacturerCode,ManufacturerName,ProductDesignation,Website,Note",
        "tracks": "TrackCode,TrackName,Note",
        "blocks": "BlockCode,BlockName,TrackCode,TrackPos,TurnoutCodes",
        "turnouts": "TurnoutCode,TurnoutName",
        "routes": "RouteCode,RouteName,FromBlockCode,ToBlockCode,Note,TurnoutsText",
        "decoders": "DecoderKind,Address,ChannelCount,Name,ManufacturerCode",
        "cables": "CableNo,Color,Note",
        "leds": "LedCode,LedName,Terminals",
        "signals": "SignalCode,SignalName,Terminals",
    }
    label = labels.get(entity, entity)
    cols = columns.get(entity, "—")
    if not return_to:
        return_to = request.headers.get("referer") or f"/{entity}"
    if "://" in return_to:
        try:
            return_to = "/" + return_to.split("://", 1)[1].split("/", 1)[1]
        except Exception:
            return_to = f"/{entity}"
    return templates.TemplateResponse("import_entity.html", {
        "request": request, "entity": entity, "label": label, "return_to": return_to, "columns": cols
    })


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _import_dir() -> Path:
    # Allows overriding imports location (useful for Docker volume mounts)
    p = os.environ.get("RAIL_IMPORT_DIR", "").strip()
    if p:
        return Path(p).resolve()
    return (_project_root() / "imports").resolve()


def _default_import_dir() -> Path:
    return (_project_root() / "imports_default").resolve()


def ensure_import_dir() -> None:
    """
    Ensures import dir exists.
    If imports_default exists, copies missing *.sql files into the active import dir.
    """
    idir = _import_dir()
    idir.mkdir(parents=True, exist_ok=True)
    ddef = _default_import_dir()
    if ddef.exists():
        for f in ddef.glob("*.sql"):
            target = idir / f.name
            if not target.exists():
                shutil.copy2(f, target)


def _run_sql_file(conn, entity: str) -> None:
    ensure_import_dir()
    path = _import_dir() / f"{entity}.sql"
    if not path.exists():
        raise FileNotFoundError(f"SQL-Datei fehlt: {path}")
    sql = path.read_text(encoding="utf-8")
    conn.executescript(sql)


def _sniff_csv(text: str):
    sample = text[:4096]
    try:
        return csv.Sniffer().sniff(sample, delimiters=";,")
    except Exception:
        return csv.get_dialect("excel")


def _read_csv(upload: UploadFile) -> list[dict]:
    raw = upload.file.read()
    text = raw.decode("utf-8-sig", errors="replace")
    dialect = _sniff_csv(text)
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    out = []
    for row in reader:
        if not row:
            continue
        norm = { (k or "").strip(): (v or "").strip() for k, v in row.items() }
        if all(v == "" for v in norm.values()):
            continue
        out.append(norm)
    return out


def _get_id_by_code(cur, table: str, id_col: str, code_col: str, code: str) -> Optional[int]:
    if not code:
        return None
    r = cur.execute(f"SELECT {id_col} FROM {table} WHERE {code_col}=?", (code,)).fetchone()
    return int(r[0]) if r else None


def _import_csv(cur, entity: str, rows: list[dict]) -> int:
    entity = (entity or "").strip().lower()
    count = 0

    if entity == "manufacturers":
        for r in rows:
            code = r.get("ManufacturerCode", "").upper()
            name = r.get("ManufacturerName", "")
            if not code or not name:
                continue
            mid = _get_id_by_code(cur, "Manufacturer", "ManufacturerId", "ManufacturerCode", code)
            upsert_manufacturer(cur, mid, code, name, r.get("ProductDesignation",""), r.get("Website",""), r.get("Note",""))
            count += 1
        return count

    if entity == "tracks":
        for r in rows:
            code = r.get("TrackCode","").upper()
            if not code:
                continue
            tid = _get_id_by_code(cur, "Track", "TrackId", "TrackCode", code)
            upsert_track(cur, tid, code, r.get("TrackName",""), r.get("Note",""))
            count += 1
        return count

    if entity == "turnouts":
        for r in rows:
            code = r.get("TurnoutCode","").upper()
            if not code:
                continue
            tid = _get_id_by_code(cur, "Turnout", "TurnoutId", "TurnoutCode", code)
            t_id = upsert_turnout(cur, tid, code, r.get("TurnoutName",""))
            ensure_turnout_terminals(cur, t_id)
            count += 1
        return count

    if entity == "blocks":
        for r in rows:
            code = r.get("BlockCode","").upper()
            if not code:
                continue
            bid = _get_id_by_code(cur, "Block", "BlockId", "BlockCode", code)
            track_code = r.get("TrackCode","").upper()
            track_id = _get_id_by_code(cur, "Track", "TrackId", "TrackCode", track_code) if track_code else None
            track_pos = r.get("TrackPos","")
            track_pos_i = int(track_pos) if track_pos else None
            b_id = upsert_block(cur, bid, code, r.get("BlockName",""), track_id, track_pos_i)
            ensure_block_sections_and_terminals(cur, b_id)
            turnouts = r.get("TurnoutCodes","").strip()
            if turnouts:
                set_block_turnouts_by_codes(cur, b_id, turnouts)
            count += 1
        return count

    if entity == "routes":
        for r in rows:
            code = r.get("RouteCode","").upper()
            if not code:
                continue
            rid = _get_id_by_code(cur, "Route", "RouteId", "RouteCode", code)
            fb = r.get("FromBlockCode","").upper()
            tb = r.get("ToBlockCode","").upper()
            fb_id = _get_id_by_code(cur, "Block", "BlockId", "BlockCode", fb) if fb else None
            tb_id = _get_id_by_code(cur, "Block", "BlockId", "BlockCode", tb) if tb else None
            r_id = upsert_route(cur, rid, code, r.get("RouteName",""), fb_id, tb_id, r.get("Note",""))
            ttxt = r.get("TurnoutsText","").strip()
            if ttxt:
                set_route_turnouts_from_text(cur, r_id, ttxt)
            count += 1
        return count

    if entity == "leds":
        for r in rows:
            code = r.get("LedCode","").upper()
            if not code:
                continue
            lid = _get_id_by_code(cur, "Led", "LedId", "LedCode", code)
            l_id = upsert_led(cur, lid, code, r.get("LedName",""))
            terms = r.get("Terminals","").strip()
            if terms:
                ensure_led_terminals(cur, l_id, terms)
            count += 1
        return count

    if entity == "signals":
        for r in rows:
            code = r.get("SignalCode","").upper()
            if not code:
                continue
            sid = _get_id_by_code(cur, "Signal", "SignalId", "SignalCode", code)
            s_id = upsert_signal(cur, sid, code, r.get("SignalName",""))
            terms = r.get("Terminals","").strip()
            if terms:
                ensure_signal_terminals(cur, s_id, terms)
            count += 1
        return count

    if entity == "decoders":
        for r in rows:
            kind = (r.get("DecoderKind","") or "").strip().upper()
            addr = (r.get("Address","") or "").strip()
            ch = (r.get("ChannelCount","") or "").strip()
            if not kind or not addr or not ch:
                continue
            mcode = (r.get("ManufacturerCode","") or "").strip().upper()
            mid = _get_id_by_code(cur, "Manufacturer", "ManufacturerId", "ManufacturerCode", mcode) if mcode else None
            d_id = upsert_decoder(cur, None, kind, int(addr), int(ch), r.get("Name",""), mid)
            rebuild_decoder_pins(cur, d_id, kind, int(ch))
            count += 1
        return count

    if entity == "cables":
        for r in rows:
            no = (r.get("CableNo","") or "").strip()
            col = (r.get("Color","") or "").strip().upper()
            if not no or not col:
                continue
            upsert_cable(cur, int(no), col, r.get("Note",""))
            count += 1
        return count

    raise ValueError(f"CSV Import nicht definiert für: {entity}")


@app.post("/import/{entity}/seed")
def import_seed(entity: str, return_to: str = Form("/")):
    entity = (entity or "").strip().lower()
    try:
        with db_conn() as conn:
            cur = conn.cursor()
            if entity == "manufacturers":
                n = _seed_manufacturers(cur)
            elif entity == "tracks":
                n = _seed_tracks(cur)
            elif entity == "turnouts":
                n = _seed_turnouts(cur)
            elif entity == "blocks":
                n = _seed_blocks(cur)
            elif entity == "routes":
                n = _seed_routes(cur)
            elif entity == "leds":
                n = _seed_leds(cur)
            elif entity == "signals":
                n = _seed_signals(cur)
            elif entity == "decoders":
                n = _seed_decoders(cur)
            elif entity == "cables":
                n = _seed_cables(cur)
            else:
                return RedirectResponse(url=_add_msg(return_to, f"Kein Seed-Import für: {entity}"), status_code=303)
        return RedirectResponse(url=_add_msg(return_to, f"Seed Import {entity}: OK ({n} Einträge)"), status_code=303)
    except Exception as e:
        return RedirectResponse(url=_add_msg(return_to, f"Seed Import {entity}: Fehler: {e}"), status_code=303)


@app.post("/import/{entity}/sql")
def import_sql(entity: str, return_to: str = Form("/")):
    entity = (entity or "").strip().lower()
    try:
        with db_conn() as conn:
            _run_sql_file(conn, entity)
        return RedirectResponse(url=_add_msg(return_to, f"SQL Import {entity}: OK"), status_code=303)
    except Exception as e:
        return RedirectResponse(url=_add_msg(return_to, f"SQL Import {entity}: Fehler: {e}"), status_code=303)


@app.post("/import/{entity}/csv")
def import_csv(entity: str, file: UploadFile = File(...), return_to: str = Form("/")):
    entity = (entity or "").strip().lower()
    try:
        rows = _read_csv(file)
        if not rows:
            return RedirectResponse(url=_add_msg(return_to, "CSV Import: keine Daten erkannt."), status_code=303)
        with db_conn() as conn:
            cur = conn.cursor()
            n = _import_csv(cur, entity, rows)
        return RedirectResponse(url=_add_msg(return_to, f"CSV Import {entity}: OK ({n} Zeilen)"), status_code=303)
    except Exception as e:
        return RedirectResponse(url=_add_msg(return_to, f"CSV Import {entity}: Fehler: {e}"), status_code=303)


# backward compatibility: old endpoint
@app.post("/import/{entity}")
def import_seed_compat(entity: str, return_to: str = Form("/")):
    return import_seed(entity=entity, return_to=return_to)


@app.get("/cables", response_class=HTMLResponse)
def cables(request: Request, q: str = "", status: str = "all"):
    if status == "open":
        status = "incomplete"
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_cables(cur, q=q, status=status)
    return templates.TemplateResponse("cables.html", {"request": request, "rows": rows, "q": q, "status": status})


@app.get("/cables/new", response_class=HTMLResponse)
def cable_new(request: Request):
    with db_conn() as conn:
        cur = conn.cursor()
        decoders = list_decoders(cur, q="")
        endpoint_kind = "TRACK"
        endpoint_options = list_endpoint_options(cur, endpoint_kind)
    cable = {"exists": False, "CableId": None, "CableNo": None, "Color": "RED", "Note": "",
             "DecoderAddress": None, "DecoderPinNo": None,
             "EndpointKind": None, "EndpointTerminalId": None, "EndpointLabel": None}
    return templates.TemplateResponse("cable_edit.html", {
        "request": request,
        "mode": "new",
        "cable": cable,
        "decoders": decoders,
        "pins": [],
        "endpoint_kind": endpoint_kind,
        "endpoint_options": endpoint_options,
        "errors": []
    })

@app.get("/cables/{cable_no}", response_class=HTMLResponse)
def cable_edit(request: Request, cable_no: int):
    with db_conn() as conn:
        cur = conn.cursor()
        cable = get_cable_edit(cur, cable_no)
        decoders = list_decoders(cur, q="")
        addr = cable.get("DecoderAddress")
        pins = list_decoder_pins(cur, addr) if addr else []
        endpoint_kind = cable.get("EndpointKind") or "TRACK"
        endpoint_options = list_endpoint_options(cur, endpoint_kind)
    return templates.TemplateResponse("cable_edit.html", {
        "request": request,
        "mode": "edit",
        "cable": cable,
        "decoders": decoders,
        "pins": pins,
        "endpoint_kind": endpoint_kind,
        "endpoint_options": endpoint_options,
        "errors": []
    })

@app.post("/cables/save", response_class=HTMLResponse)
def cable_save(
    request: Request,
    cable_no: int = Form(...),
    color: str = Form(...),
    note: str = Form(""),
    decoder_address: str | None = Form(None),
    decoder_pin_no: str | None = Form(None),
    endpoint_kind: str | None = Form(None),
    endpoint_terminal_id: str | None = Form(None),
):
    errors = []
    color = (color or "").upper()
    endpoint_kind_norm = (endpoint_kind or "").upper().strip()

    if cable_no <= 0:
        errors.append("CableNo muss > 0 sein.")
    if color not in ("RED", "BLUE"):
        errors.append("Farbe muss RED oder BLUE sein.")

    # optional ints
    decoder_address_int = int(decoder_address) if (decoder_address and str(decoder_address).strip() != "") else None
    decoder_pin_no_int = int(decoder_pin_no) if (decoder_pin_no and str(decoder_pin_no).strip() != "") else None
    endpoint_terminal_id_int = int(endpoint_terminal_id) if (endpoint_terminal_id and str(endpoint_terminal_id).strip() != "") else None

    # endpoint_kind is optional; normalize to None if empty
    endpoint_kind_final = endpoint_kind_norm if endpoint_kind_norm in ("TRACK", "TURNOUT", "LED", "SIGNAL") else None
    if endpoint_kind_norm and endpoint_kind_final is None:
        errors.append("Endpoint-Typ ungültig.")

    with db_conn() as conn:
        cur = conn.cursor()
        cable_id = upsert_cable(cur, cable_no, color, note)

        decoder_pin_id = None
        if decoder_address_int is not None:
            if decoder_pin_no_int is None:
                errors.append("Wenn Decoder gewählt ist, muss auch ein Pin gewählt werden.")
            else:
                try:
                    decoder_pin_id = resolve_decoder_pin_id(cur, decoder_address_int, decoder_pin_no_int)
                except Exception:
                    errors.append("Decoder/Pin Kombination nicht gefunden.")
                    decoder_pin_id = None

        if decoder_pin_id is not None:
            msg = check_decoder_pin_conflict(cur, decoder_pin_id, cable_id)
            if msg:
                errors.append(msg)

        if endpoint_kind_final is not None and endpoint_terminal_id_int is not None:
            msg2 = check_endpoint_conflict(cur, endpoint_kind_final, endpoint_terminal_id_int, cable_id)
            if msg2:
                errors.append(msg2)

        if errors:
            decoders = list_decoders(cur, q="")
            pins = list_decoder_pins(cur, decoder_address_int) if decoder_address_int else []
            endpoint_options = list_endpoint_options(cur, endpoint_kind_final or "TRACK")
            cable = {
                "exists": True,
                "CableId": cable_id,
                "CableNo": cable_no,
                "Color": color,
                "Note": note,
                "DecoderAddress": decoder_address_int,
                "DecoderPinNo": decoder_pin_no_int,
                "EndpointKind": endpoint_kind_final,
                "EndpointTerminalId": endpoint_terminal_id_int,
                "EndpointLabel": None,
            }
            return templates.TemplateResponse("cable_edit.html", {
                "request": request,
                "mode": "edit",
                "cable": cable,
                "decoders": decoders,
                "pins": pins,
                "endpoint_kind": endpoint_kind,
                "endpoint_options": endpoint_options,
                "errors": errors
            })

        # Decoder-Mapping optional
        if decoder_pin_id is not None:
            upsert_decoder_mapping(cur, cable_id, decoder_pin_id)
        else:
            clear_decoder_mapping(cur, cable_id)

        # Endpoint-Mapping optional
        if endpoint_kind_final is not None and endpoint_terminal_id_int is not None:
            insert_endpoint_mapping(cur, cable_id, endpoint_kind_final, endpoint_terminal_id_int)
        else:
            # wenn nichts gewählt: Endpoint-Zuordnungen löschen (Kabel bleibt bestehen)
            from .db import clear_endpoint_mappings
            clear_endpoint_mappings(cur, cable_id)

    return RedirectResponse(url=f"/cables/{cable_no}", status_code=302)

# Manufacturers
@app.get("/manufacturers", response_class=HTMLResponse)
def manufacturers(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_manufacturers(cur, q=q)
    return templates.TemplateResponse("manufacturers.html", {"request": request, "rows": rows, "q": q})

@app.get("/manufacturers/new", response_class=HTMLResponse)
def manufacturer_new(request: Request):
    return templates.TemplateResponse("manufacturer_edit.html", {
        "request": request,
        "m": {"ManufacturerId": None, "ManufacturerCode": "", "ManufacturerName": "", "Website": "", "Note": ""},
        "errors": []
    })

@app.get("/manufacturers/{manufacturer_id}", response_class=HTMLResponse)
def manufacturer_edit(request: Request, manufacturer_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        m = get_manufacturer(cur, manufacturer_id)
        if not m:
            return RedirectResponse(url="/manufacturers", status_code=302)
    return templates.TemplateResponse("manufacturer_edit.html", {"request": request, "m": m, "errors": []})

@app.post("/manufacturers/save", response_class=HTMLResponse)
def manufacturer_save(
    request: Request,
    manufacturer_id: Optional[str] = Form(None),
    code: str = Form(...),
    name: str = Form(...),
    product: str = Form(""),
    website: str = Form(""),
    note: str = Form(""),
):
    errors = []
    code = (code or "").strip()
    name = (name or "").strip()
    if not code:
        errors.append("Code ist Pflicht.")
    if not name:
        errors.append("Name ist Pflicht.")

    manufacturer_id_int = int(manufacturer_id) if (manufacturer_id and str(manufacturer_id).strip() != "") else None

    with db_conn() as conn:
        cur = conn.cursor()
        if errors:
            m = {"ManufacturerId": manufacturer_id_int, "ManufacturerCode": code, "ManufacturerName": name, "ProductDesignation": product, "Website": website, "Note": note}
            return templates.TemplateResponse("manufacturer_edit.html", {"request": request, "m": m, "errors": errors})
        try:
            mid = upsert_manufacturer(cur, manufacturer_id_int, code, name, product, website, note)
        except Exception as e:
            m = {"ManufacturerId": manufacturer_id_int, "ManufacturerCode": code, "ManufacturerName": name, "ProductDesignation": product, "Website": website, "Note": note}
            return templates.TemplateResponse("manufacturer_edit.html", {"request": request, "m": m, "errors": [str(e)]})
    return RedirectResponse(url=f"/manufacturers/{mid}", status_code=302)

# Decoders
@app.get("/decoders", response_class=HTMLResponse)
def decoders(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_decoders(cur, q=q)
    return templates.TemplateResponse("decoders.html", {"request": request, "rows": rows, "q": q})

@app.get("/decoders/new", response_class=HTMLResponse)
def decoder_new(request: Request):

    with db_conn() as conn:
        cur = conn.cursor()
        manufacturers = list_manufacturer_choices(cur)
    return templates.TemplateResponse("decoder_edit.html", {
        "request": request,
        "d": {"DecoderId": None, "DecoderKind": "FUNCTION", "SelectrixAddress": 10, "ChannelCount": 8, "Name": "", "ManufacturerId": None},
        "manufacturers": manufacturers,
        "errors": []
    })
@app.get("/decoders/{decoder_id}", response_class=HTMLResponse)
def decoder_edit(request: Request, decoder_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        d = get_decoder(cur, decoder_id)
        if not d:
            return RedirectResponse(url="/decoders", status_code=302)
        manufacturers = list_manufacturer_choices(cur)
    return templates.TemplateResponse("decoder_edit.html", {"request": request, "d": d, "manufacturers": manufacturers, "errors": []})

@app.post("/decoders/save", response_class=HTMLResponse)
def decoder_save(
    request: Request,
    decoder_id: Optional[str] = Form(None),
    kind: str = Form(...),
    address: int = Form(...),
    channel_count: int = Form(...),
    name: str = Form(...),
    manufacturer_id: Optional[str] = Form(None),
):
    errors = []
    kind = (kind or "").upper()
    name = (name or "").strip()
    if kind not in ("FUNCTION", "OCCUPANCY"):
        errors.append("DecoderKind ungültig.")
    if not (1 <= address <= 112):
        errors.append("SelectrixAddress muss 1..112 sein.")
    if not (1 <= channel_count <= 64):
        errors.append("ChannelCount muss 1..64 sein.")
    if not name:
        errors.append("Name ist Pflicht.")

    manufacturer_id_int = int(manufacturer_id) if (manufacturer_id and str(manufacturer_id).strip() != "") else None

    decoder_id_int = int(decoder_id) if (decoder_id and str(decoder_id).strip() != "") else None
    manufacturer_id_int = int(manufacturer_id) if (manufacturer_id and str(manufacturer_id).strip() != "") else None

    with db_conn() as conn:
        cur = conn.cursor()
        manufacturers = list_manufacturer_choices(cur)
        if errors:
            d = {"DecoderId": decoder_id_int, "DecoderKind": kind, "SelectrixAddress": address, "ChannelCount": channel_count, "Name": name, "ManufacturerId": manufacturer_id_int}
            return templates.TemplateResponse("decoder_edit.html", {"request": request, "d": d, "manufacturers": manufacturers, "errors": errors})

        try:
            did = upsert_decoder(cur, decoder_id_int, kind, address, channel_count, name, manufacturer_id_int)
            rebuild_decoder_pins(cur, did, kind, channel_count)
        except Exception as e:
            d = {"DecoderId": decoder_id_int, "DecoderKind": kind, "SelectrixAddress": address, "ChannelCount": channel_count, "Name": name, "ManufacturerId": manufacturer_id_int}
            return templates.TemplateResponse("decoder_edit.html", {"request": request, "d": d, "manufacturers": manufacturers, "errors": [str(e)]})

    return RedirectResponse(url=f"/decoders/{did}", status_code=302)



# Tracks (Gleise)
@app.get("/tracks", response_class=HTMLResponse)
def tracks(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_tracks(cur, q=q)
    return templates.TemplateResponse("tracks.html", {"request": request, "rows": rows, "q": q})

@app.get("/tracks/new", response_class=HTMLResponse)
def track_new(request: Request):
    t = {"TrackId": None, "TrackCode": "", "TrackName": "", "Note": ""}
    return templates.TemplateResponse("track_edit.html", {"request": request, "t": t, "errors": []})

@app.get("/tracks/{track_id}", response_class=HTMLResponse)
def track_edit(request: Request, track_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        t = get_track(cur, track_id)
        if not t:
            return RedirectResponse(url="/tracks", status_code=302)
    return templates.TemplateResponse("track_edit.html", {"request": request, "t": t, "errors": []})

@app.post("/tracks/save", response_class=HTMLResponse)
def track_save(
    request: Request,
    track_id: str | None = Form(None),
    track_code: str = Form(...),
    track_name: str = Form(""),
    note: str = Form(""),
):
    errors = []
    track_code = (track_code or "").strip().upper()
    track_name = (track_name or "").strip()
    note = (note or "").strip()
    track_id_int = int(track_id) if (track_id and str(track_id).strip() != "") else None

    if not track_code:
        errors.append("TrackCode ist Pflicht.")

    with db_conn() as conn:
        cur = conn.cursor()
        if errors:
            t = {"TrackId": track_id_int, "TrackCode": track_code, "TrackName": track_name, "Note": note}
            return templates.TemplateResponse("track_edit.html", {"request": request, "t": t, "errors": errors})
        tid = upsert_track(cur, track_id_int, track_code, track_name, note)
    return RedirectResponse(url=f"/tracks/{tid}", status_code=302)

# Blocks (Track)
@app.get("/blocks", response_class=HTMLResponse)
def blocks(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_blocks(cur, q=q)
    return templates.TemplateResponse("blocks.html", {"request": request, "rows": rows, "q": q})

@app.get("/blocks/new", response_class=HTMLResponse)
def block_new(request: Request):
    b = {"BlockId": None, "BlockCode": "", "BlockName": "", "BrakeLeft": True, "BrakeRight": True, "TrackId": None, "TrackPos": "", "TurnoutCodes": ""}
    with db_conn() as conn:
        cur = conn.cursor()
        tracks = list_track_choices(cur)
    return templates.TemplateResponse("block_edit.html", {"request": request, "b": b, "tracks": tracks, "errors": []})

@app.get("/blocks/{block_id}", response_class=HTMLResponse)
def block_edit(request: Request, block_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        b = get_block(cur, block_id)
        if not b:
            return RedirectResponse(url="/blocks", status_code=302)
        tracks = list_track_choices(cur)
    return templates.TemplateResponse("block_edit.html", {"request": request, "b": b, "tracks": tracks, "errors": []})

@app.post("/blocks/save", response_class=HTMLResponse)
def block_save(
    request: Request,
    block_id: str | None = Form(None),
    block_code: str = Form(...),
    block_name: str = Form(""),
    track_id: str | None = Form(None),
    track_pos: str | None = Form(None),
    turnout_codes: str = Form(""),
    brake_left: str | None = Form(None),
    brake_right: str | None = Form(None),
):
    errors = []
    block_code = (block_code or "").strip().upper()
    block_name = (block_name or "").strip()
    block_id_int = int(block_id) if (block_id and str(block_id).strip() != "") else None
    brake_left_bool = brake_left == "on"
    brake_right_bool = brake_right == "on"

    track_id_int = int(track_id) if (track_id and str(track_id).strip() != "") else None
    track_pos_int = int(track_pos) if (track_pos and str(track_pos).strip() != "") else None
    turnout_codes = (turnout_codes or "").strip().upper()

    if not block_code:
        errors.append("BlockCode ist Pflicht.")
    with db_conn() as conn:
        cur = conn.cursor()
        if errors:
            b = {"BlockId": block_id_int, "BlockCode": block_code, "BlockName": block_name, "BrakeLeft": brake_left_bool, "BrakeRight": brake_right_bool, "TrackId": track_id_int, "TrackPos": track_pos_int or "", "TurnoutCodes": turnout_codes}
            tracks = list_track_choices(cur)
            return templates.TemplateResponse("block_edit.html", {"request": request, "b": b, "tracks": tracks, "errors": errors})

        bid = upsert_block(cur, block_id_int, block_code, block_name, track_id_int, track_pos_int)
        ensure_block_sections_and_terminals(cur, bid, brake_left_bool, brake_right_bool)
        try:
            set_block_turnouts_by_codes(cur, bid, turnout_codes)
        except ValueError as ve:
            errors.append(str(ve))
            b = {"BlockId": bid, "BlockCode": block_code, "BlockName": block_name, "BrakeLeft": brake_left_bool, "BrakeRight": brake_right_bool, "TrackId": track_id_int, "TrackPos": track_pos_int or "", "TurnoutCodes": turnout_codes}
            tracks = list_track_choices(cur)
            conn.rollback()
            return templates.TemplateResponse("block_edit.html", {"request": request, "b": b, "tracks": tracks, "errors": errors})
    return RedirectResponse(url=f"/blocks/{bid}", status_code=302)

# Turnouts
@app.get("/turnouts", response_class=HTMLResponse)
def turnouts(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_turnouts(cur, q=q)
    return templates.TemplateResponse("turnouts.html", {"request": request, "rows": rows, "q": q})

@app.get("/turnouts/new", response_class=HTMLResponse)
def turnout_new(request: Request):
    t = {"TurnoutId": None, "TurnoutCode": "", "TurnoutName": "", "Terminals": "A,B,COMMON"}
    return templates.TemplateResponse("turnout_edit.html", {"request": request, "t": t, "errors": []})

@app.get("/turnouts/{turnout_id}", response_class=HTMLResponse)
def turnout_edit(request: Request, turnout_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        t = get_turnout(cur, turnout_id)
        if not t:
            return RedirectResponse(url="/turnouts", status_code=302)
        if not t.get("Terminals"):
            t["Terminals"] = "A,B,COMMON"
    return templates.TemplateResponse("turnout_edit.html", {"request": request, "t": t, "errors": []})

@app.post("/turnouts/save", response_class=HTMLResponse)
def turnout_save(
    request: Request,
    turnout_id: str | None = Form(None),
    turnout_code: str = Form(...),
    turnout_name: str = Form(""),
    terminals: str = Form("A,B,COMMON"),
):
    errors = []
    turnout_code = (turnout_code or "").strip().upper()
    turnout_name = (turnout_name or "").strip()
    turnout_id_int = int(turnout_id) if (turnout_id and str(turnout_id).strip() != "") else None
    roles = [x.strip().upper() for x in (terminals or "").split(",") if x.strip()]

    if not turnout_code:
        errors.append("TurnoutCode ist Pflicht.")
    if len(roles) == 0:
        errors.append("Mindestens ein Terminal ist nötig.")
    with db_conn() as conn:
        cur = conn.cursor()
        if errors:
            t = {"TurnoutId": turnout_id_int, "TurnoutCode": turnout_code, "TurnoutName": turnout_name, "Terminals": terminals}
            return templates.TemplateResponse("turnout_edit.html", {"request": request, "t": t, "errors": errors})

        tid = upsert_turnout(cur, turnout_id_int, turnout_code, turnout_name)
        ensure_turnout_terminals(cur, tid, roles)
    return RedirectResponse(url=f"/turnouts/{tid}", status_code=302)

# Routes (Weichenstrassen)
@app.get("/routes", response_class=HTMLResponse)
def routes(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_routes(cur, q=q)
    return templates.TemplateResponse("routes.html", {"request": request, "rows": rows, "q": q})

@app.get("/routes/new", response_class=HTMLResponse)
def route_new(request: Request):
    r = {"RouteId": None, "RouteCode": "", "RouteName": "", "FromBlockId": None, "ToBlockId": None, "Note": "", "TurnoutsText": ""}
    with db_conn() as conn:
        cur = conn.cursor()
        blocks = list_block_choices(cur)
    return templates.TemplateResponse("route_edit.html", {"request": request, "r": r, "blocks": blocks, "errors": []})

@app.get("/routes/{route_id}", response_class=HTMLResponse)
def route_edit(request: Request, route_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        r = get_route(cur, route_id)
        if not r:
            return RedirectResponse(url="/routes", status_code=302)
        blocks = list_block_choices(cur)
    return templates.TemplateResponse("route_edit.html", {"request": request, "r": r, "blocks": blocks, "errors": []})

@app.post("/routes/save", response_class=HTMLResponse)
def route_save(
    request: Request,
    route_id: str | None = Form(None),
    route_code: str = Form(...),
    route_name: str = Form(""),
    from_block_id: str | None = Form(None),
    to_block_id: str | None = Form(None),
    note: str = Form(""),
    turnouts_text: str = Form(""),
):
    errors = []
    route_code = (route_code or "").strip().upper()
    route_name = (route_name or "").strip()
    note = (note or "").strip()
    route_id_int = int(route_id) if (route_id and str(route_id).strip() != "") else None
    from_bid = int(from_block_id) if (from_block_id and str(from_block_id).strip() != "") else None
    to_bid = int(to_block_id) if (to_block_id and str(to_block_id).strip() != "") else None
    turnouts_text = (turnouts_text or "").strip().upper()

    if not route_code:
        errors.append("RouteCode ist Pflicht.")

    with db_conn() as conn:
        cur = conn.cursor()
        if errors:
            r = {"RouteId": route_id_int, "RouteCode": route_code, "RouteName": route_name, "FromBlockId": from_bid, "ToBlockId": to_bid, "Note": note, "TurnoutsText": turnouts_text}
            blocks = list_block_choices(cur)
            return templates.TemplateResponse("route_edit.html", {"request": request, "r": r, "blocks": blocks, "errors": errors})

        rid = upsert_route(cur, route_id_int, route_code, route_name, from_bid, to_bid, note)
        try:
            set_route_turnouts_from_text(cur, rid, turnouts_text)
        except ValueError as ve:
            errors.append(str(ve))
            r = {"RouteId": rid, "RouteCode": route_code, "RouteName": route_name, "FromBlockId": from_bid, "ToBlockId": to_bid, "Note": note, "TurnoutsText": turnouts_text}
            blocks = list_block_choices(cur)
            conn.rollback()
            return templates.TemplateResponse("route_edit.html", {"request": request, "r": r, "blocks": blocks, "errors": errors})

    return RedirectResponse(url=f"/routes/{rid}", status_code=302)

# LEDs
@app.get("/leds", response_class=HTMLResponse)
def leds(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_leds(cur, q=q)
    return templates.TemplateResponse("leds.html", {"request": request, "rows": rows, "q": q})

@app.get("/leds/new", response_class=HTMLResponse)
def led_new(request: Request):
    l = {"LedId": None, "LedCode": "", "LedName": "", "Terminals": "OUT,COMMON"}
    return templates.TemplateResponse("led_edit.html", {"request": request, "l": l, "errors": []})

@app.get("/leds/{led_id}", response_class=HTMLResponse)
def led_edit(request: Request, led_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        l = get_led(cur, led_id)
        if not l:
            return RedirectResponse(url="/leds", status_code=302)
        if not l.get("Terminals"):
            l["Terminals"] = "OUT,COMMON"
    return templates.TemplateResponse("led_edit.html", {"request": request, "l": l, "errors": []})

@app.post("/leds/save", response_class=HTMLResponse)
def led_save(
    request: Request,
    led_id: str | None = Form(None),
    led_code: str = Form(...),
    led_name: str = Form(""),
    terminals: str = Form("OUT,COMMON"),
):
    errors = []
    led_code = (led_code or "").strip().upper()
    led_name = (led_name or "").strip()
    led_id_int = int(led_id) if (led_id and str(led_id).strip() != "") else None
    roles = [x.strip().upper() for x in (terminals or "").split(",") if x.strip()]

    if not led_code:
        errors.append("LedCode ist Pflicht.")
    if len(roles) == 0:
        errors.append("Mindestens ein Terminal ist nötig.")
    with db_conn() as conn:
        cur = conn.cursor()
        if errors:
            l = {"LedId": led_id_int, "LedCode": led_code, "LedName": led_name, "Terminals": terminals}
            return templates.TemplateResponse("led_edit.html", {"request": request, "l": l, "errors": errors})

        lid = upsert_led(cur, led_id_int, led_code, led_name)
        ensure_led_terminals(cur, lid, roles)
    return RedirectResponse(url=f"/leds/{lid}", status_code=302)

# Signals
@app.get("/signals", response_class=HTMLResponse)
def signals(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        rows = list_signals(cur, q=q)
    return templates.TemplateResponse("signals.html", {"request": request, "rows": rows, "q": q})

@app.get("/signals/new", response_class=HTMLResponse)
def signal_new(request: Request):
    s = {"SignalId": None, "SignalCode": "", "SignalName": "", "Terminals": "HP0,HP1,HP2,COMMON"}
    return templates.TemplateResponse("signal_edit.html", {"request": request, "s": s, "errors": []})

@app.get("/signals/{signal_id}", response_class=HTMLResponse)
def signal_edit(request: Request, signal_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        s = get_signal(cur, signal_id)
        if not s:
            return RedirectResponse(url="/signals", status_code=302)
        if not s.get("Terminals"):
            s["Terminals"] = "HP0,HP1,HP2,COMMON"
    return templates.TemplateResponse("signal_edit.html", {"request": request, "s": s, "errors": []})

@app.post("/signals/save", response_class=HTMLResponse)
def signal_save(
    request: Request,
    signal_id: str | None = Form(None),
    signal_code: str = Form(...),
    signal_name: str = Form(""),
    terminals: str = Form("HP0,HP1,HP2,COMMON"),
):
    errors = []
    signal_code = (signal_code or "").strip().upper()
    signal_name = (signal_name or "").strip()
    signal_id_int = int(signal_id) if (signal_id and str(signal_id).strip() != "") else None
    roles = [x.strip().upper() for x in (terminals or "").split(",") if x.strip()]

    if not signal_code:
        errors.append("SignalCode ist Pflicht.")
    if len(roles) == 0:
        errors.append("Mindestens ein Terminal ist nötig.")
    with db_conn() as conn:
        cur = conn.cursor()
        if errors:
            s = {"SignalId": signal_id_int, "SignalCode": signal_code, "SignalName": signal_name, "Terminals": terminals}
            return templates.TemplateResponse("signal_edit.html", {"request": request, "s": s, "errors": errors})

        sid = upsert_signal(cur, signal_id_int, signal_code, signal_name)
        ensure_signal_terminals(cur, sid, roles)
    return RedirectResponse(url=f"/signals/{sid}", status_code=302)


# HTMX partials
@app.get("/partials/decoder-pins", response_class=HTMLResponse)
def partial_decoder_pins(request: Request, address: int | None = None, decoder_address: int | None = None):
    addr = address if address is not None else decoder_address
    if addr is None:
        return templates.TemplateResponse("partial_decoder_pins.html", {"request": request, "pins": [], "cable": {"DecoderPinNo": None}})

    with db_conn() as conn:
        cur = conn.cursor()
        pins = list_decoder_pins(cur, addr)
    # cable wird nur für 'selected' benötigt; bei HTMX-Reload ist das ok
    return templates.TemplateResponse("partial_decoder_pins.html", {"request": request, "pins": pins, "cable": {"DecoderPinNo": None}})

@app.get("/partials/endpoint-options", response_class=HTMLResponse)
def partial_endpoint_options(request: Request, kind: str | None = None, endpoint_kind: str | None = None):
    k = kind if kind is not None else endpoint_kind
    with db_conn() as conn:
        cur = conn.cursor()
        options = list_endpoint_options(cur, k or "")
    return templates.TemplateResponse("partial_endpoint_options.html", {"request": request, "options": options})



# -----------------------
# Print views
# -----------------------
@app.get("/print/manufacturers", response_class=HTMLResponse)
def print_manufacturers(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_manufacturers(cur, q=q)
    return templates.TemplateResponse("print_manufacturers.html", {
        "request": request,
        "title": "Hersteller (Druck)",
        "header": "Hersteller",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/manufacturers",
        "items": items
    })

@app.get("/print/manufacturers/{manufacturer_id}", response_class=HTMLResponse)
def print_manufacturer_detail(request: Request, manufacturer_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        m = get_manufacturer(cur, manufacturer_id)
        if not m:
            return RedirectResponse(url=_add_msg("/manufacturers", "Hersteller nicht gefunden."), status_code=303)
        decoders = fetchall(cur, """
            SELECT DecoderKind, Address AS SelectrixAddress, ChannelCount, IFNULL(Name,'') AS Name
            FROM Decoder
            WHERE ManufacturerId=?
            ORDER BY Address
        """, (manufacturer_id,))
        decoders = [dict(x) for x in decoders]
    return templates.TemplateResponse("print_manufacturer_detail.html", {
        "request": request,
        "title": f"Hersteller {m['ManufacturerCode']} (Druck)",
        "header": f"Hersteller {m['ManufacturerCode']}",
        "subtitle": m["ManufacturerName"],
        "back_href": f"/manufacturers/{manufacturer_id}",
        "m": m,
        "decoders": decoders
    })

@app.get("/print/decoders", response_class=HTMLResponse)
def print_decoders(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_decoders(cur, q=q)
    return templates.TemplateResponse("print_decoders.html", {
        "request": request,
        "title": "Decoder (Druck)",
        "header": "Decoder",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/decoders",
        "items": items
    })

@app.get("/print/decoders/{decoder_id}", response_class=HTMLResponse)
def print_decoder_detail(request: Request, decoder_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        d = get_decoder(cur, decoder_id)
        if not d:
            return RedirectResponse(url=_add_msg("/decoders", "Decoder nicht gefunden."), status_code=303)
        pins = fetchall(cur, """
            SELECT PinNo, IFNULL(PinRole,'') AS PinRole
            FROM DecoderPin
            WHERE DecoderId=?
            ORDER BY PinNo
        """, (decoder_id,))
        pins = [dict(x) for x in pins]
    return templates.TemplateResponse("print_decoder_detail.html", {
        "request": request,
        "title": f"Decoder {d['SelectrixAddress']} (Druck)",
        "header": f"Decoder SX {d['SelectrixAddress']}",
        "subtitle": d.get("Name",""),
        "back_href": f"/decoders/{decoder_id}",
        "d": d,
        "pins": pins
    })

@app.get("/print/tracks", response_class=HTMLResponse)
def print_tracks(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_tracks(cur, q=q)
    return templates.TemplateResponse("print_tracks.html", {
        "request": request,
        "title": "Gleise (Druck)",
        "header": "Gleise",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/tracks",
        "items": items
    })

@app.get("/print/tracks/{track_id}", response_class=HTMLResponse)
def print_track_detail(request: Request, track_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        t = get_track(cur, track_id)
        if not t:
            return RedirectResponse(url=_add_msg("/tracks", "Gleis nicht gefunden."), status_code=303)
        blocks = fetchall(cur, """
            SELECT BlockCode, IFNULL(BlockName,'') AS BlockName, IFNULL(TrackPos,'') AS TrackPos
            FROM Block
            WHERE TrackId=?
            ORDER BY CAST(IFNULL(TrackPos,0) AS INTEGER), BlockCode
        """, (track_id,))
        blocks = [dict(x) for x in blocks]
    return templates.TemplateResponse("print_track_detail.html", {
        "request": request,
        "title": f"Gleis {t['TrackCode']} (Druck)",
        "header": f"Gleis {t['TrackCode']}",
        "subtitle": t.get("TrackName",""),
        "back_href": f"/tracks/{track_id}",
        "t": t,
        "blocks": blocks
    })

@app.get("/print/blocks", response_class=HTMLResponse)
def print_blocks(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_blocks(cur, q=q)
    return templates.TemplateResponse("print_blocks.html", {
        "request": request,
        "title": "Blöcke (Druck)",
        "header": "Blöcke",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/blocks",
        "items": items
    })

@app.get("/print/blocks/{block_id}", response_class=HTMLResponse)
def print_block_detail(request: Request, block_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        b = get_block(cur, block_id)
        if not b:
            return RedirectResponse(url=_add_msg("/blocks", "Block nicht gefunden."), status_code=303)
        track_label = ""
        if b.get("TrackId"):
            tr = fetchone(cur, "SELECT TrackCode, IFNULL(TrackName,'') AS TrackName FROM Track WHERE TrackId=?", (int(b["TrackId"]),))
            if tr:
                track_label = f"{tr['TrackCode']} {tr['TrackName']}".strip()
        sections = fetchall(cur, """
            SELECT ts.SectionRole, tst.TerminalRole
            FROM TrackSection ts
            JOIN TrackSectionTerminal tst ON tst.TrackSectionId = ts.TrackSectionId
            WHERE ts.BlockId=?
            ORDER BY ts.SectionRole, tst.TerminalRole
        """, (block_id,))
        sections = [dict(x) for x in sections]
        turnouts = fetchall(cur, """
            SELECT t.TurnoutCode, IFNULL(t.TurnoutName,'') AS TurnoutName
            FROM BlockTurnout bt
            JOIN Turnout t ON t.TurnoutId = bt.TurnoutId
            WHERE bt.BlockId=?
            ORDER BY t.TurnoutCode
        """, (block_id,))
        turnouts = [dict(x) for x in turnouts]
    return templates.TemplateResponse("print_block_detail.html", {
        "request": request,
        "title": f"Block {b['BlockCode']} (Druck)",
        "header": f"Block {b['BlockCode']}",
        "subtitle": b.get("BlockName",""),
        "back_href": f"/blocks/{block_id}",
        "b": b,
        "track_label": track_label,
        "sections": sections,
        "turnouts": turnouts
    })

@app.get("/print/turnouts", response_class=HTMLResponse)
def print_turnouts(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_turnouts(cur, q=q)
    return templates.TemplateResponse("print_turnouts.html", {
        "request": request,
        "title": "Weichen (Druck)",
        "header": "Weichen",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/turnouts",
        "items": items
    })

@app.get("/print/turnouts/{turnout_id}", response_class=HTMLResponse)
def print_turnout_detail(request: Request, turnout_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        t = get_turnout(cur, turnout_id)
        if not t:
            return RedirectResponse(url=_add_msg("/turnouts", "Weiche nicht gefunden."), status_code=303)
        terminals = fetchall(cur, "SELECT TerminalRole FROM TurnoutTerminal WHERE TurnoutId=? ORDER BY TerminalRole", (turnout_id,))
        terminals = [dict(x) for x in terminals]
    return templates.TemplateResponse("print_turnout_detail.html", {
        "request": request,
        "title": f"Weiche {t['TurnoutCode']} (Druck)",
        "header": f"Weiche {t['TurnoutCode']}",
        "subtitle": t.get("TurnoutName",""),
        "back_href": f"/turnouts/{turnout_id}",
        "t": t,
        "terminals": terminals
    })

@app.get("/print/routes", response_class=HTMLResponse)
def print_routes(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_routes(cur, q=q)
    return templates.TemplateResponse("print_routes.html", {
        "request": request,
        "title": "Weichenstrassen (Druck)",
        "header": "Weichenstrassen",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/routes",
        "items": items
    })

@app.get("/print/routes/{route_id}", response_class=HTMLResponse)
def print_route_detail(request: Request, route_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        r = get_route(cur, route_id)
        if not r:
            return RedirectResponse(url=_add_msg("/routes", "Weichenstraße nicht gefunden."), status_code=303)

        def _block_label(block_id):
            if not block_id:
                return ""
            br = fetchone(cur, "SELECT BlockCode, IFNULL(BlockName,'') AS BlockName FROM Block WHERE BlockId=?", (int(block_id),))
            return (br["BlockCode"] + (" - " + br["BlockName"] if br and br["BlockName"] else "")) if br else ""

        from_label = _block_label(r.get("FromBlockId"))
        to_label = _block_label(r.get("ToBlockId"))

        states = fetchall(cur, """
            SELECT t.TurnoutCode, rt.Position AS State
            FROM RouteTurnout rt
            JOIN Turnout t ON t.TurnoutId = rt.TurnoutId
            WHERE rt.RouteId=?
            ORDER BY rt.SeqNo
        """, (route_id,))
        states = [dict(x) for x in states]
    return templates.TemplateResponse("print_route_detail.html", {
        "request": request,
        "title": f"Route {r['RouteCode']} (Druck)",
        "header": f"Weichenstraße {r['RouteCode']}",
        "subtitle": r.get("RouteName",""),
        "back_href": f"/routes/{route_id}",
        "r": r,
        "from_label": from_label,
        "to_label": to_label,
        "states": states
    })

@app.get("/print/leds", response_class=HTMLResponse)
def print_leds(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_leds(cur, q=q)
    return templates.TemplateResponse("print_leds.html", {
        "request": request,
        "title": "LEDs (Druck)",
        "header": "LEDs",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/leds",
        "items": items
    })

@app.get("/print/leds/{led_id}", response_class=HTMLResponse)
def print_led_detail(request: Request, led_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        l = get_led(cur, led_id)
        if not l:
            return RedirectResponse(url=_add_msg("/leds", "LED nicht gefunden."), status_code=303)
        terminals = fetchall(cur, "SELECT TerminalRole FROM LedTerminal WHERE LedId=? ORDER BY TerminalRole", (led_id,))
        terminals = [dict(x) for x in terminals]
    return templates.TemplateResponse("print_led_detail.html", {
        "request": request,
        "title": f"LED {l['LedCode']} (Druck)",
        "header": f"LED {l['LedCode']}",
        "subtitle": l.get("LedName",""),
        "back_href": f"/leds/{led_id}",
        "l": l,
        "terminals": terminals
    })

@app.get("/print/signals", response_class=HTMLResponse)
def print_signals(request: Request, q: str = ""):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_signals(cur, q=q)
    return templates.TemplateResponse("print_signals.html", {
        "request": request,
        "title": "Signale (Druck)",
        "header": "Signale",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/signals",
        "items": items
    })

@app.get("/print/signals/{signal_id}", response_class=HTMLResponse)
def print_signal_detail(request: Request, signal_id: int):
    with db_conn() as conn:
        cur = conn.cursor()
        s = get_signal(cur, signal_id)
        if not s:
            return RedirectResponse(url=_add_msg("/signals", "Signal nicht gefunden."), status_code=303)
        terminals = fetchall(cur, "SELECT TerminalRole FROM SignalTerminal WHERE SignalId=? ORDER BY TerminalRole", (signal_id,))
        terminals = [dict(x) for x in terminals]
    return templates.TemplateResponse("print_signal_detail.html", {
        "request": request,
        "title": f"Signal {s['SignalCode']} (Druck)",
        "header": f"Signal {s['SignalCode']}",
        "subtitle": s.get("SignalName",""),
        "back_href": f"/signals/{signal_id}",
        "s": s,
        "terminals": terminals
    })

@app.get("/print/cables", response_class=HTMLResponse)
def print_cables(request: Request, q: str = "", status: str = "all"):
    if status == "open":
        status = "incomplete"
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_cables(cur, q=q, status=status)
    return templates.TemplateResponse("print_cables.html", {
        "request": request,
        "title": "Kabel (Druck)",
        "header": "Kabel",
        "subtitle": f"{len(items)} Einträge",
        "back_href": "/cables",
        "items": items
    })

@app.get("/print/cables/{cable_no}", response_class=HTMLResponse)
def print_cable_detail(request: Request, cable_no: int):
    with db_conn() as conn:
        cur = conn.cursor()
        c = get_cable_edit(cur, cable_no)
        if not c.get("exists"):
            return RedirectResponse(url=_add_msg("/cables", "Kabel nicht gefunden."), status_code=303)

        errors = []

        if not c.get("DecoderAddress") or c.get("DecoderPinNo") is None:
            errors.append("Decoder/Pin fehlt.")
        else:
            dp_id = resolve_decoder_pin_id(cur, int(c["DecoderAddress"]), int(c["DecoderPinNo"]))
            if dp_id:
                msg = check_decoder_pin_conflict(cur, dp_id, int(c["CableId"]))
                if msg:
                    errors.append(msg)

        if not c.get("EndpointKind") or not c.get("EndpointTerminalId"):
            errors.append("Endpoint fehlt.")
        else:
            msg = check_endpoint_conflict(cur, c["EndpointKind"], int(c["EndpointTerminalId"]), int(c["CableId"]))
            if msg:
                errors.append(msg)

        # enrich decoder label and pin role
        if c.get("DecoderAddress") is not None:
            drow = fetchone(cur, "SELECT DecoderKind, IFNULL(Name,'') AS Name FROM Decoder WHERE Address=?", (int(c["DecoderAddress"]),))
            if drow:
                c["DecoderKind"] = drow["DecoderKind"]
                c["DecoderName"] = drow["Name"]
            if c.get("DecoderPinNo") is not None:
                prow = fetchone(cur, """
                    SELECT IFNULL(PinRole,'') AS PinRole
                    FROM DecoderPin dp
                    JOIN Decoder d ON d.DecoderId = dp.DecoderId
                    WHERE d.Address=? AND dp.PinNo=?
                """, (int(c["DecoderAddress"]), int(c["DecoderPinNo"])))
                if prow:
                    c["PinRole"] = prow["PinRole"]

    return templates.TemplateResponse("print_cable_detail.html", {
        "request": request,
        "title": f"Kabel {cable_no} (Druck)",
        "header": f"Kabel {cable_no}",
        "subtitle": "",
        "back_href": f"/cables/{cable_no}",
        "c": c,
        "errors": errors
    })

@app.get("/print/cable-report", response_class=HTMLResponse)
def print_cable_report(request: Request):
    with db_conn() as conn:
        cur = conn.cursor()
        items = list_cables(cur, q="", status="all")

        rows = []
        open_rows = []
        for c in items:
            cable_no = c["CableNo"]
            note = c.get("Note","")
            decoder_label = "-"
            pin_label = "-"
            endpoint_label = "-"
            missing = []

            if c.get("SelectrixAddress") is not None:
                decoder_label = f"{c.get('DecoderKind','')} SX {c['SelectrixAddress']} {c.get('DecoderName','')}".strip()
            else:
                missing.append("Decoder/Pin")

            if c.get("PinNo") is not None:
                pin_label = f"{c['PinNo']} {c.get('PinRole','')}".strip()
            else:
                if "Decoder/Pin" not in missing:
                    missing.append("Decoder/Pin")

            if c.get("EndpointKind"):
                endpoint_label = f"{c['EndpointKind']}: {c.get('EndpointLabel','')}".strip()
            else:
                missing.append("Endpoint")

            status = "OK"
            if missing:
                status = "OFFEN"

            rows.append({
                "CableNo": cable_no,
                "Color": c.get("Color",""),
                "DecoderLabel": decoder_label,
                "PinLabel": pin_label,
                "EndpointLabel": endpoint_label,
                "Status": status,
                "Note": note
            })
            if missing:
                open_rows.append({"CableNo": cable_no, "Missing": ", ".join(sorted(set(missing))), "Note": note})

    return templates.TemplateResponse("print_cable_report.html", {
        "request": request,
        "title": "Kabel-Report (Druck)",
        "header": "Kabel-Report",
        "subtitle": f"{len(rows)} Kabel",
        "back_href": "/cables",
        "rows": rows,
        "open_rows": open_rows
    })
