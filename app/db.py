import os
import re
import sqlite3
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
load_dotenv()

DB_PATH = os.environ.get("RAIL_DB_PATH", "rail.db")

_DEFAULT_BUS_ID: Optional[int] = None

@contextmanager
def db_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def fetchone(cur: sqlite3.Cursor, sql: str, params: Tuple[Any, ...] = ()) -> Optional[sqlite3.Row]:
    cur.execute(sql, params)
    return cur.fetchone()

def fetchall(cur: sqlite3.Cursor, sql: str, params: Tuple[Any, ...] = ()) -> List[sqlite3.Row]:
    cur.execute(sql, params)
    return cur.fetchall()

def exec_sql(cur: sqlite3.Cursor, sql: str, params: Tuple[Any, ...] = ()) -> None:
    cur.execute(sql, params)

def _get_default_bus_id(cur: sqlite3.Cursor) -> int:
    global _DEFAULT_BUS_ID
    if _DEFAULT_BUS_ID is not None:
        return _DEFAULT_BUS_ID
    row = fetchone(cur, "SELECT BusId FROM Bus WHERE BusNo=1 ORDER BY BusId LIMIT 1")
    if not row:
        raise RuntimeError("Kein Bus (BusNo=1) gefunden. Führe zuerst init_db.py aus.")
    _DEFAULT_BUS_ID = int(row["BusId"])
    return _DEFAULT_BUS_ID

# -----------------------
# Manufacturers
# -----------------------
def list_manufacturers(cur, q: str = "") -> List[Dict[str, Any]]:
    sql = """
      SELECT ManufacturerId, ManufacturerCode, ManufacturerName,
             IFNULL(ProductDesignation,'') AS ProductDesignation,
             IFNULL(Website,'') AS Website,
             IFNULL(Note,'') AS Note
      FROM Manufacturer
      WHERE 1=1
    """
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (ManufacturerCode LIKE ? OR ManufacturerName LIKE ? OR IFNULL(Note,'') LIKE ? OR IFNULL(ProductDesignation,'') LIKE ?)"
        params += [like, like, like, like]
    sql += " ORDER BY ManufacturerCode"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def get_manufacturer(cur, manufacturer_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, """
      SELECT ManufacturerId, ManufacturerCode, ManufacturerName,
             IFNULL(ProductDesignation,'') AS ProductDesignation,
             IFNULL(Website,'') AS Website,
             IFNULL(Note,'') AS Note
      FROM Manufacturer
      WHERE ManufacturerId=?
    """, (manufacturer_id,))
    return dict(row) if row else None

def upsert_manufacturer(cur, manufacturer_id: Optional[int], code: str, name: str, product: str, website: str, note: str) -> int:
    if manufacturer_id:
        exec_sql(cur, """
          UPDATE Manufacturer
          SET ManufacturerCode=?, ManufacturerName=?, ProductDesignation=?, Website=?, Note=?
          WHERE ManufacturerId=?
        """, (code, name, product or None, website or None, note or None, manufacturer_id))
        return manufacturer_id
    exec_sql(cur, """
      INSERT INTO Manufacturer(ManufacturerCode, ManufacturerName, ProductDesignation, Website, Note)
      VALUES (?,?,?,?,?)
    """, (code, name, product or None, website or None, note or None))
    return int(cur.lastrowid)

def list_manufacturer_choices(cur) -> List[Dict[str, Any]]:
    rows = fetchall(cur, """
      SELECT ManufacturerId, ManufacturerCode, ManufacturerName
      FROM Manufacturer
      ORDER BY ManufacturerCode
    """)
    out: List[Dict[str, Any]] = [{"id": "", "label": "—"}]
    for r in rows:
        out.append({"id": int(r["ManufacturerId"]), "label": f"{r['ManufacturerCode']} – {r['ManufacturerName']}"})
    return out

# -----------------------
# Decoders
# -----------------------
def list_decoders(cur, q: str = "") -> List[Dict[str, Any]]:
    bus_id = _get_default_bus_id(cur)
    sql = """
      SELECT d.DecoderId, d.DecoderKind, d.Address AS SelectrixAddress, d.ChannelCount, d.Name,
             m.ManufacturerCode, m.ManufacturerName
      FROM Decoder d
      LEFT JOIN Manufacturer m ON m.ManufacturerId = d.ManufacturerId
      WHERE d.BusId = ?
    """
    params: List[Any] = [bus_id]
    if q:
        like = f"%{q}%"
        sql += " AND (d.Name LIKE ? OR CAST(d.Address AS TEXT) LIKE ? OR d.DecoderKind LIKE ? OR IFNULL(m.ManufacturerName,'') LIKE ? OR IFNULL(m.ManufacturerCode,'') LIKE ?)"
        params += [like, like, like, like, like]
    sql += " ORDER BY d.DecoderKind, d.Address"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def get_decoder(cur, decoder_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, """
      SELECT DecoderId, DecoderKind, Address AS SelectrixAddress, ChannelCount, Name, ManufacturerId
      FROM Decoder
      WHERE DecoderId=?
    """, (decoder_id,))
    return dict(row) if row else None

def upsert_decoder(cur, decoder_id: Optional[int], kind: str, address: int, channel_count: int, name: str, manufacturer_id: Optional[int]) -> int:
    bus_id = _get_default_bus_id(cur)
    if decoder_id:
        exec_sql(cur, """
          UPDATE Decoder
          SET DecoderKind=?, BusId=?, Address=?, ChannelCount=?, Name=?, ManufacturerId=?
          WHERE DecoderId=?
        """, (kind, bus_id, address, channel_count, name, manufacturer_id, decoder_id))
        return decoder_id
    exec_sql(cur, """
      INSERT INTO Decoder(DecoderKind, BusId, Address, ChannelCount, Name, ManufacturerId)
      VALUES (?,?,?,?,?,?)
    """, (kind, bus_id, address, channel_count, name, manufacturer_id))
    return int(cur.lastrowid)

def rebuild_decoder_pins(cur, decoder_id: int, kind: str, channel_count: int) -> None:
    exec_sql(cur, "DELETE FROM DecoderPin WHERE DecoderId=?", (decoder_id,))
    exec_sql(cur, "INSERT INTO DecoderPin(DecoderId, PinNo, PinRole, Label) VALUES (?,?,?,?)", (decoder_id, 0, "COMMON", "COMMON/RETURN"))
    role = "OUT" if kind == "FUNCTION" else "IN"
    for i in range(1, channel_count + 1):
        exec_sql(cur, "INSERT INTO DecoderPin(DecoderId, PinNo, PinRole, Label) VALUES (?,?,?,?)", (decoder_id, i, role, f"CH{i}"))

def list_decoder_pins(cur, selectrix_address: int) -> List[Dict[str, Any]]:
    bus_id = _get_default_bus_id(cur)
    rows = fetchall(cur, """
        SELECT dp.DecoderPinId, dp.PinNo, dp.PinRole, IFNULL(dp.Label,'') AS Label
        FROM Decoder d
        JOIN DecoderPin dp ON dp.DecoderId = d.DecoderId
        WHERE d.BusId = ? AND d.Address = ?
        ORDER BY dp.PinNo
    """, (bus_id, selectrix_address))
    return [{"DecoderPinId": int(r["DecoderPinId"]), "PinNo": int(r["PinNo"]), "PinRole": r["PinRole"], "Label": r["Label"]} for r in rows]

def resolve_decoder_pin_id(cur, selectrix_address: int, pin_no: int) -> int:
    bus_id = _get_default_bus_id(cur)
    row = fetchone(cur, """
        SELECT dp.DecoderPinId
        FROM Decoder d
        JOIN DecoderPin dp ON dp.DecoderId = d.DecoderId
        WHERE d.BusId = ? AND d.Address = ? AND dp.PinNo = ?
    """, (bus_id, selectrix_address, pin_no))
    if not row:
        raise ValueError("Decoder/Pin nicht gefunden.")
    return int(row["DecoderPinId"])

def check_decoder_pin_conflict(cur, decoder_pin_id: int, cable_id: int) -> Optional[str]:
    row = fetchone(cur, """
        SELECT c.CableNo
        FROM CableToDecoderPin m
        JOIN Cable c ON c.CableId = m.CableId
        WHERE m.DecoderPinId = ? AND m.CableId <> ?
    """, (decoder_pin_id, cable_id))
    if row:
        return f"DecoderPin ist bereits von Kabel {row['CableNo']} belegt."
    return None

def upsert_decoder_mapping(cur, cable_id: int, decoder_pin_id: int) -> None:
    exec_sql(cur, "DELETE FROM CableToDecoderPin WHERE CableId=?", (cable_id,))
    exec_sql(cur, "INSERT INTO CableToDecoderPin(CableId, DecoderPinId) VALUES (?,?)", (cable_id, decoder_pin_id))

def clear_decoder_mapping(cur, cable_id: int) -> None:
    exec_sql(cur, "DELETE FROM CableToDecoderPin WHERE CableId=?", (cable_id,))

# -----------------------
# Tracks (Gleise)
# -----------------------
def list_tracks(cur, q: str = "") -> List[Dict[str, Any]]:
    sql = """
      SELECT TrackId, TrackCode, IFNULL(TrackName,'') AS TrackName, IFNULL(Note,'') AS Note
      FROM Track
      WHERE 1=1
    """
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (TrackCode LIKE ? OR IFNULL(TrackName,'') LIKE ? OR IFNULL(Note,'') LIKE ?)"
        params += [like, like, like]
    sql += " ORDER BY TrackCode"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def get_track(cur, track_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, """
      SELECT TrackId, TrackCode, IFNULL(TrackName,'') AS TrackName, IFNULL(Note,'') AS Note
      FROM Track
      WHERE TrackId=?
    """, (track_id,))
    return dict(row) if row else None

def upsert_track(cur, track_id: Optional[int], track_code: str, track_name: str, note: str) -> int:
    if track_id:
        exec_sql(cur, "UPDATE Track SET TrackCode=?, TrackName=?, Note=? WHERE TrackId=?",
                 (track_code, track_name or None, note or None, track_id))
        return track_id
    exec_sql(cur, "INSERT INTO Track(TrackCode, TrackName, Note) VALUES (?,?,?)",
             (track_code, track_name or None, note or None))
    return int(cur.lastrowid)

def list_track_choices(cur) -> List[Dict[str, Any]]:
    rows = fetchall(cur, """
      SELECT TrackId, TrackCode, IFNULL(TrackName,'') AS TrackName
      FROM Track
      ORDER BY TrackCode
    """)
    out: List[Dict[str, Any]] = [{"id": "", "label": "— (kein Gleis)"}]
    for r in rows:
        label = f"{r['TrackCode']}"
        if r["TrackName"]:
            label += f" – {r['TrackName']}"
        out.append({"id": int(r["TrackId"]), "label": label})
    return out

# -----------------------
# Blocks / Track
# -----------------------
def list_blocks(cur, q: str = "") -> List[Dict[str, Any]]:
    sql = """
      SELECT b.BlockId, b.BlockCode, IFNULL(b.BlockName,'') AS BlockName,
             IFNULL(t.TrackCode,'') AS TrackCode, IFNULL(t.TrackName,'') AS TrackName,
             IFNULL(b.TrackPos,'') AS TrackPos
      FROM Block b
      LEFT JOIN Track t ON t.TrackId = b.TrackId
      WHERE 1=1
    """
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (b.BlockCode LIKE ? OR IFNULL(b.BlockName,'') LIKE ? OR IFNULL(t.TrackCode,'') LIKE ? OR IFNULL(t.TrackName,'') LIKE ?)"
        params += [like, like, like, like]
    sql += " ORDER BY b.BlockCode"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def _get_block_turnout_codes(cur, block_id: int) -> str:
    rows = fetchall(cur, """
      SELECT t.TurnoutCode
      FROM BlockTurnout bt
      JOIN Turnout t ON t.TurnoutId = bt.TurnoutId
      WHERE bt.BlockId=?
      ORDER BY t.TurnoutCode
    """, (block_id,))
    return ",".join([r["TurnoutCode"] for r in rows])

def set_block_turnouts_by_codes(cur, block_id: int, codes_csv: str) -> None:
    codes = [c.strip().upper() for c in (codes_csv or "").split(",") if c.strip()]
    exec_sql(cur, "DELETE FROM BlockTurnout WHERE BlockId=?", (block_id,))
    if not codes:
        return
    unknown: List[str] = []
    for code in codes:
        row = fetchone(cur, "SELECT TurnoutId FROM Turnout WHERE TurnoutCode=?", (code,))
        if not row:
            unknown.append(code)
            continue
        exec_sql(cur, "INSERT OR IGNORE INTO BlockTurnout(BlockId, TurnoutId) VALUES (?,?)",
                 (block_id, int(row["TurnoutId"])))
    if unknown:
        raise ValueError("Unbekannte Weichen-Codes: " + ", ".join(unknown))

def get_block(cur, block_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, """
      SELECT b.BlockId, b.BlockCode, IFNULL(b.BlockName,'') AS BlockName,
             b.TrackId, IFNULL(b.TrackPos,'') AS TrackPos
      FROM Block b
      WHERE b.BlockId=?
    """, (block_id,))
    if not row:
        return None
    left = fetchone(cur, "SELECT IsEnabled FROM TrackSection WHERE BlockId=? AND SectionRole='BRAKE_L'", (block_id,))
    right = fetchone(cur, "SELECT IsEnabled FROM TrackSection WHERE BlockId=? AND SectionRole='BRAKE_R'", (block_id,))
    return {
        "BlockId": int(row["BlockId"]),
        "BlockCode": row["BlockCode"],
        "BlockName": row["BlockName"],
        "TrackId": int(row["TrackId"]) if row["TrackId"] is not None else None,
        "TrackPos": row["TrackPos"],
        "BrakeLeft": bool(left["IsEnabled"]) if left else False,
        "BrakeRight": bool(right["IsEnabled"]) if right else False,
        "TurnoutCodes": _get_block_turnout_codes(cur, block_id),
    }

def upsert_block(cur, block_id: Optional[int], block_code: str, block_name: str, track_id: Optional[int], track_pos: Optional[int]) -> int:
    if block_id:
        exec_sql(cur, """
          UPDATE Block
          SET BlockCode=?, BlockName=?, TrackId=?, TrackPos=?
          WHERE BlockId=?
        """, (block_code, block_name or None, track_id, track_pos, block_id))
        return block_id
    exec_sql(cur, """
      INSERT INTO Block(BlockCode, BlockName, TrackId, TrackPos)
      VALUES (?,?,?,?)
    """, (block_code, block_name or None, track_id, track_pos))
    return int(cur.lastrowid)


def _ensure_track_section(cur, block_id: int, role: str, enabled: bool) -> int:
    row = fetchone(cur, "SELECT TrackSectionId FROM TrackSection WHERE BlockId=? AND SectionRole=?", (block_id, role))
    if row:
        tsid = int(row["TrackSectionId"])
        exec_sql(cur, "UPDATE TrackSection SET IsEnabled=? WHERE TrackSectionId=?", (1 if enabled else 0, tsid))
        return tsid
    exec_sql(cur, "INSERT INTO TrackSection(BlockId, SectionRole, IsEnabled) VALUES (?,?,?)", (block_id, role, 1 if enabled else 0))
    return int(cur.lastrowid)

def _ensure_track_terminal(cur, track_section_id: int, terminal_role: str) -> None:
    row = fetchone(cur, "SELECT TrackSectionTerminalId FROM TrackSectionTerminal WHERE TrackSectionId=? AND TerminalRole=?", (track_section_id, terminal_role))
    if row:
        return
    exec_sql(cur, "INSERT INTO TrackSectionTerminal(TrackSectionId, TerminalRole) VALUES (?,?)", (track_section_id, terminal_role))

def ensure_block_sections_and_terminals(cur, block_id: int, brake_left: bool, brake_right: bool) -> None:
    """
    Legt die Standard-Abschnitte für einen Block an:
    - MAIN (immer aktiv)
    - BRAKE_L (optional)
    - BRAKE_R (optional)
    Und für aktive Abschnitte jeweils die Terminals RED/BLUE.
    """
    main_id = _ensure_track_section(cur, block_id, "MAIN", True)
    _ensure_track_terminal(cur, main_id, "RED")
    _ensure_track_terminal(cur, main_id, "BLUE")

    left_id = _ensure_track_section(cur, block_id, "BRAKE_L", brake_left)
    right_id = _ensure_track_section(cur, block_id, "BRAKE_R", brake_right)

    if brake_left:
        _ensure_track_terminal(cur, left_id, "RED")
        _ensure_track_terminal(cur, left_id, "BLUE")
    if brake_right:
        _ensure_track_terminal(cur, right_id, "RED")
        _ensure_track_terminal(cur, right_id, "BLUE")

# -----------------------
# Turnouts
# -----------------------
def list_turnouts(cur, q: str = "") -> List[Dict[str, Any]]:
    sql = "SELECT TurnoutId, TurnoutCode, IFNULL(TurnoutName,'') AS TurnoutName FROM Turnout WHERE 1=1"
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (TurnoutCode LIKE ? OR IFNULL(TurnoutName,'') LIKE ?)"
        params += [like, like]
    sql += " ORDER BY TurnoutCode"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def get_turnout(cur, turnout_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, "SELECT TurnoutId, TurnoutCode, IFNULL(TurnoutName,'') AS TurnoutName FROM Turnout WHERE TurnoutId=?", (turnout_id,))
    if not row:
        return None
    terms = fetchall(cur, "SELECT TerminalRole FROM TurnoutTerminal WHERE TurnoutId=? ORDER BY TerminalRole", (turnout_id,))
    return {"TurnoutId": int(row["TurnoutId"]), "TurnoutCode": row["TurnoutCode"], "TurnoutName": row["TurnoutName"], "Terminals": ",".join([t["TerminalRole"] for t in terms])}

def upsert_turnout(cur, turnout_id: Optional[int], turnout_code: str, turnout_name: str) -> int:
    if turnout_id:
        exec_sql(cur, "UPDATE Turnout SET TurnoutCode=?, TurnoutName=? WHERE TurnoutId=?", (turnout_code, turnout_name or None, turnout_id))
        return turnout_id
    exec_sql(cur, "INSERT INTO Turnout(TurnoutCode, TurnoutName) VALUES (?,?)", (turnout_code, turnout_name or None))
    return int(cur.lastrowid)

def ensure_turnout_terminals(cur, turnout_id: int, terminals_csv: str) -> None:
    terminals = [t.strip().upper() for t in (terminals_csv or "").split(",") if t.strip()]
    exec_sql(cur, "DELETE FROM TurnoutTerminal WHERE TurnoutId=?", (turnout_id,))
    for t in terminals:
        exec_sql(cur, "INSERT INTO TurnoutTerminal(TurnoutId, TerminalRole) VALUES (?,?)", (turnout_id, t))

# -----------------------
# LEDs
# -----------------------
def list_leds(cur, q: str = "") -> List[Dict[str, Any]]:
    sql = "SELECT LedId, LedCode, IFNULL(LedName,'') AS LedName FROM Led WHERE 1=1"
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (LedCode LIKE ? OR IFNULL(LedName,'') LIKE ?)"
        params += [like, like]
    sql += " ORDER BY LedCode"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def get_led(cur, led_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, "SELECT LedId, LedCode, IFNULL(LedName,'') AS LedName FROM Led WHERE LedId=?", (led_id,))
    if not row:
        return None
    terms = fetchall(cur, "SELECT TerminalRole FROM LedTerminal WHERE LedId=? ORDER BY TerminalRole", (led_id,))
    return {"LedId": int(row["LedId"]), "LedCode": row["LedCode"], "LedName": row["LedName"], "Terminals": ",".join([t["TerminalRole"] for t in terms])}

def upsert_led(cur, led_id: Optional[int], led_code: str, led_name: str) -> int:
    if led_id:
        exec_sql(cur, "UPDATE Led SET LedCode=?, LedName=? WHERE LedId=?", (led_code, led_name or None, led_id))
        return led_id
    exec_sql(cur, "INSERT INTO Led(LedCode, LedName) VALUES (?,?)", (led_code, led_name or None))
    return int(cur.lastrowid)

def ensure_led_terminals(cur, led_id: int, terminals_csv: str) -> None:
    terminals = [t.strip().upper() for t in (terminals_csv or "").split(",") if t.strip()]
    exec_sql(cur, "DELETE FROM LedTerminal WHERE LedId=?", (led_id,))
    for t in terminals:
        exec_sql(cur, "INSERT INTO LedTerminal(LedId, TerminalRole) VALUES (?,?)", (led_id, t))

# -----------------------
# Signals
# -----------------------
def list_signals(cur, q: str = "") -> List[Dict[str, Any]]:
    sql = "SELECT SignalId, SignalCode, IFNULL(SignalName,'') AS SignalName FROM Signal WHERE 1=1"
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (SignalCode LIKE ? OR IFNULL(SignalName,'') LIKE ?)"
        params += [like, like]
    sql += " ORDER BY SignalCode"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def get_signal(cur, signal_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, "SELECT SignalId, SignalCode, IFNULL(SignalName,'') AS SignalName FROM Signal WHERE SignalId=?", (signal_id,))
    if not row:
        return None
    terms = fetchall(cur, "SELECT TerminalRole FROM SignalTerminal WHERE SignalId=? ORDER BY TerminalRole", (signal_id,))
    return {"SignalId": int(row["SignalId"]), "SignalCode": row["SignalCode"], "SignalName": row["SignalName"], "Terminals": ",".join([t["TerminalRole"] for t in terms])}

def upsert_signal(cur, signal_id: Optional[int], signal_code: str, signal_name: str) -> int:
    if signal_id:
        exec_sql(cur, "UPDATE Signal SET SignalCode=?, SignalName=? WHERE SignalId=?", (signal_code, signal_name or None, signal_id))
        return signal_id
    exec_sql(cur, "INSERT INTO Signal(SignalCode, SignalName) VALUES (?,?)", (signal_code, signal_name or None))
    return int(cur.lastrowid)

def ensure_signal_terminals(cur, signal_id: int, terminals_csv: str) -> None:
    terminals = [t.strip().upper() for t in (terminals_csv or "").split(",") if t.strip()]
    exec_sql(cur, "DELETE FROM SignalTerminal WHERE SignalId=?", (signal_id,))
    for t in terminals:
        exec_sql(cur, "INSERT INTO SignalTerminal(SignalId, TerminalRole) VALUES (?,?)", (signal_id, t))

# -----------------------
# Routes (Weichenstrassen)
# -----------------------
def list_routes(cur, q: str = "") -> List[Dict[str, Any]]:
    sql = """
      SELECT r.RouteId, r.RouteCode, IFNULL(r.RouteName,'') AS RouteName,
             IFNULL(f.BlockCode,'') AS FromBlockCode,
             IFNULL(t.BlockCode,'') AS ToBlockCode,
             IFNULL(r.Note,'') AS Note
      FROM Route r
      LEFT JOIN Block f ON f.BlockId = r.FromBlockId
      LEFT JOIN Block t ON t.BlockId = r.ToBlockId
      WHERE 1=1
    """
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (r.RouteCode LIKE ? OR IFNULL(r.RouteName,'') LIKE ? OR IFNULL(r.Note,'') LIKE ? OR IFNULL(f.BlockCode,'') LIKE ? OR IFNULL(t.BlockCode,'') LIKE ?)"
        params += [like, like, like, like, like]
    sql += " ORDER BY r.RouteCode"
    rows = fetchall(cur, sql, tuple(params))
    return [dict(r) for r in rows]

def _route_turnouts_text(cur, route_id: int) -> str:
    rows = fetchall(cur, """
      SELECT tr.SeqNo, tw.TurnoutCode, tr.Position
      FROM RouteTurnout tr
      JOIN Turnout tw ON tw.TurnoutId = tr.TurnoutId
      WHERE tr.RouteId=?
      ORDER BY tr.SeqNo
    """, (route_id,))
    lines = [f"{r['TurnoutCode']}={r['Position']}" for r in rows]
    return "\n".join(lines)

def get_route(cur, route_id: int) -> Optional[Dict[str, Any]]:
    row = fetchone(cur, """
      SELECT RouteId, RouteCode, IFNULL(RouteName,'') AS RouteName,
             FromBlockId, ToBlockId, IFNULL(Note,'') AS Note
      FROM Route
      WHERE RouteId=?
    """, (route_id,))
    if not row:
        return None
    return {
        "RouteId": int(row["RouteId"]),
        "RouteCode": row["RouteCode"],
        "RouteName": row["RouteName"],
        "FromBlockId": int(row["FromBlockId"]) if row["FromBlockId"] is not None else None,
        "ToBlockId": int(row["ToBlockId"]) if row["ToBlockId"] is not None else None,
        "Note": row["Note"],
        "TurnoutsText": _route_turnouts_text(cur, int(row["RouteId"])),
    }

def upsert_route(cur, route_id: Optional[int], route_code: str, route_name: str,
                from_block_id: Optional[int], to_block_id: Optional[int], note: str) -> int:
    if route_id:
        exec_sql(cur, """
          UPDATE Route
          SET RouteCode=?, RouteName=?, FromBlockId=?, ToBlockId=?, Note=?
          WHERE RouteId=?
        """, (route_code, route_name or None, from_block_id, to_block_id, note or None, route_id))
        return route_id
    exec_sql(cur, """
      INSERT INTO Route(RouteCode, RouteName, FromBlockId, ToBlockId, Note)
      VALUES (?,?,?,?,?)
    """, (route_code, route_name or None, from_block_id, to_block_id, note or None))
    return int(cur.lastrowid)

def set_route_turnouts_from_text(cur, route_id: int, text: str) -> None:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    exec_sql(cur, "DELETE FROM RouteTurnout WHERE RouteId=?", (route_id,))
    if not lines:
        return

    items: List[tuple[str, str]] = []
    unknown: List[str] = []
    badpos: List[str] = []

    for ln in lines:
        # accept: W01=STRAIGHT, W01: DIVERGING, W01,STRAIGHT, W01 STRAIGHT
        parts = re.split(r"[=,:\s]+", ln.strip())
        parts = [p for p in parts if p]
        if not parts:
            continue
        code = parts[0].upper()
        pos = (parts[1].upper() if len(parts) > 1 else "STRAIGHT")
        if pos not in ("STRAIGHT", "DIVERGING"):
            badpos.append(f"{code}:{pos}")
            continue
        row = fetchone(cur, "SELECT TurnoutId FROM Turnout WHERE TurnoutCode=?", (code,))
        if not row:
            unknown.append(code)
            continue
        items.append((code, pos))

    if unknown:
        raise ValueError("Unbekannte Weichen-Codes: " + ", ".join(sorted(set(unknown))))
    if badpos:
        raise ValueError("Ungültige Positionen (erlaubt STRAIGHT/DIVERGING): " + ", ".join(badpos))

    seq = 1
    for code, pos in items:
        tw = fetchone(cur, "SELECT TurnoutId FROM Turnout WHERE TurnoutCode=?", (code,))
        exec_sql(cur, "INSERT INTO RouteTurnout(RouteId, TurnoutId, SeqNo, Position) VALUES (?,?,?,?)",
                 (route_id, int(tw["TurnoutId"]), seq, pos))
        seq += 1

def list_block_choices(cur) -> List[Dict[str, Any]]:
    rows = fetchall(cur, "SELECT BlockId, BlockCode, IFNULL(BlockName,'') AS BlockName FROM Block ORDER BY BlockCode")
    out: List[Dict[str, Any]] = [{"id": "", "label": "—"}]
    for r in rows:
        label = f"{r['BlockCode']}"
        if r["BlockName"]:
            label += f" – {r['BlockName']}"
        out.append({"id": int(r["BlockId"]), "label": label})
    return out

# -----------------------
# Endpoints / conflicts
# -----------------------
def clear_endpoint_mappings(cur, cable_id: int) -> None:
    exec_sql(cur, "DELETE FROM CableToTrackSectionTerminal WHERE CableId=?", (cable_id,))
    exec_sql(cur, "DELETE FROM CableToTurnoutTerminal WHERE CableId=?", (cable_id,))
    exec_sql(cur, "DELETE FROM CableToLedTerminal WHERE CableId=?", (cable_id,))
    exec_sql(cur, "DELETE FROM CableToSignalTerminal WHERE CableId=?", (cable_id,))

def insert_endpoint_mapping(cur, cable_id: int, kind: str, terminal_id: int) -> None:
    clear_endpoint_mappings(cur, cable_id)
    kind = (kind or "").upper()
    if kind == "TRACK":
        exec_sql(cur, "INSERT INTO CableToTrackSectionTerminal(CableId, TrackSectionTerminalId) VALUES (?,?)", (cable_id, terminal_id))
    elif kind == "TURNOUT":
        exec_sql(cur, "INSERT INTO CableToTurnoutTerminal(CableId, TurnoutTerminalId) VALUES (?,?)", (cable_id, terminal_id))
    elif kind == "LED":
        exec_sql(cur, "INSERT INTO CableToLedTerminal(CableId, LedTerminalId) VALUES (?,?)", (cable_id, terminal_id))
    elif kind == "SIGNAL":
        exec_sql(cur, "INSERT INTO CableToSignalTerminal(CableId, SignalTerminalId) VALUES (?,?)", (cable_id, terminal_id))
    else:
        raise ValueError("Unbekannter Endpoint-Typ.")

def list_endpoint_options(cur, kind: str) -> List[Dict[str, Any]]:
    kind = (kind or "").upper()
    if kind == "TRACK":
        rows = fetchall(cur, """
            SELECT tst.TrackSectionTerminalId AS id,
                   (b.BlockCode ||
                    CASE WHEN IFNULL(b.BlockName,'')<>'' THEN ' - '||b.BlockName ELSE '' END ||
                    ' '|| ts.SectionRole || ' ' || tst.TerminalRole) AS label
            FROM Block b
            JOIN TrackSection ts ON ts.BlockId=b.BlockId AND ts.IsEnabled=1
            JOIN TrackSectionTerminal tst ON tst.TrackSectionId=ts.TrackSectionId
            ORDER BY b.BlockCode, ts.SectionRole, tst.TerminalRole
        """)
    elif kind == "TURNOUT":
        rows = fetchall(cur, """
            SELECT tt.TurnoutTerminalId AS id,
                   (t.TurnoutCode ||
                    CASE WHEN IFNULL(t.TurnoutName,'')<>'' THEN ' - '||t.TurnoutName ELSE '' END ||
                    ' ' || tt.TerminalRole) AS label
            FROM Turnout t
            JOIN TurnoutTerminal tt ON tt.TurnoutId=t.TurnoutId
            ORDER BY t.TurnoutCode, tt.TerminalRole
        """)
    elif kind == "LED":
        rows = fetchall(cur, """
            SELECT lt.LedTerminalId AS id,
                   (l.LedCode ||
                    CASE WHEN IFNULL(l.LedName,'')<>'' THEN ' - '||l.LedName ELSE '' END ||
                    ' ' || lt.TerminalRole) AS label
            FROM Led l
            JOIN LedTerminal lt ON lt.LedId=l.LedId
            ORDER BY l.LedCode, lt.TerminalRole
        """)
    elif kind == "SIGNAL":
        rows = fetchall(cur, """
            SELECT st.SignalTerminalId AS id,
                   (s.SignalCode ||
                    CASE WHEN IFNULL(s.SignalName,'')<>'' THEN ' - '||s.SignalName ELSE '' END ||
                    ' ' || st.TerminalRole) AS label
            FROM Signal s
            JOIN SignalTerminal st ON st.SignalId=s.SignalId
            ORDER BY s.SignalCode, st.TerminalRole
        """)
    else:
        return []
    return [{"id": int(r["id"]), "label": r["label"]} for r in rows]

def check_endpoint_conflict(cur, kind: str, terminal_id: int, cable_id: int) -> Optional[str]:
    table_map = {
        "TRACK": ("CableToTrackSectionTerminal", "TrackSectionTerminalId"),
        "TURNOUT": ("CableToTurnoutTerminal", "TurnoutTerminalId"),
        "LED": ("CableToLedTerminal", "LedTerminalId"),
        "SIGNAL": ("CableToSignalTerminal", "SignalTerminalId"),
    }
    kind = (kind or "").upper()
    if kind not in table_map:
        return "Unbekannter Endpoint-Typ."
    tname, col = table_map[kind]
    row = fetchone(cur, f"""
        SELECT c.CableNo
        FROM {tname} m
        JOIN Cable c ON c.CableId = m.CableId
        WHERE m.{col} = ? AND m.CableId <> ?
    """, (terminal_id, cable_id))
    if row:
        return f"Endpoint-Terminal ist bereits von Kabel {row['CableNo']} belegt."
    return None

# -----------------------
# Cables (list/edit)
# -----------------------
def get_cable_edit(cur, cable_no: int) -> Dict[str, Any]:
    row = fetchone(cur, "SELECT CableId, CableNo, Color, IFNULL(Note,'') AS Note FROM Cable WHERE CableNo=?", (cable_no,))
    if not row:
        return {"exists": False, "CableNo": cable_no, "Color": "RED", "Note": ""}

    cable_id = int(row["CableId"])

    dec = fetchone(cur, """
        SELECT d.Address AS SelectrixAddress, dp.PinNo
        FROM CableToDecoderPin m
        JOIN DecoderPin dp ON dp.DecoderPinId = m.DecoderPinId
        JOIN Decoder d ON d.DecoderId = dp.DecoderId
        WHERE m.CableId = ?
    """, (cable_id,))

    ep = fetchone(cur, """
      WITH ep_all AS (
        SELECT 1 AS Prio, 'TRACK' AS Kind,
               m.TrackSectionTerminalId AS TerminalId,
               (b.BlockCode ||
                CASE WHEN IFNULL(b.BlockName,'')<>'' THEN ' - '||b.BlockName ELSE '' END ||
                ' '||ts.SectionRole||' '||tst.TerminalRole) AS Label
        FROM CableToTrackSectionTerminal m
        JOIN TrackSectionTerminal tst ON tst.TrackSectionTerminalId = m.TrackSectionTerminalId
        JOIN TrackSection ts ON ts.TrackSectionId = tst.TrackSectionId
        JOIN Block b ON b.BlockId = ts.BlockId
        WHERE m.CableId = ?

        UNION ALL
        SELECT 2, 'TURNOUT', m.TurnoutTerminalId,
               (t.TurnoutCode||' '||tt.TerminalRole)
        FROM CableToTurnoutTerminal m
        JOIN TurnoutTerminal tt ON tt.TurnoutTerminalId = m.TurnoutTerminalId
        JOIN Turnout t ON t.TurnoutId = tt.TurnoutId
        WHERE m.CableId = ?

        UNION ALL
        SELECT 3, 'LED', m.LedTerminalId,
               (l.LedCode||' '||lt.TerminalRole)
        FROM CableToLedTerminal m
        JOIN LedTerminal lt ON lt.LedTerminalId = m.LedTerminalId
        JOIN Led l ON l.LedId = lt.LedId
        WHERE m.CableId = ?

        UNION ALL
        SELECT 4, 'SIGNAL', m.SignalTerminalId,
               (s.SignalCode||' '||st.TerminalRole)
        FROM CableToSignalTerminal m
        JOIN SignalTerminal st ON st.SignalTerminalId = m.SignalTerminalId
        JOIN Signal s ON s.SignalId = st.SignalId
        WHERE m.CableId = ?
      )
      SELECT Kind, TerminalId, Label
      FROM ep_all
      ORDER BY Prio
      LIMIT 1
    """, (cable_id, cable_id, cable_id, cable_id))

    return {
        "exists": True,
        "CableId": cable_id,
        "CableNo": int(row["CableNo"]),
        "Color": row["Color"],
        "Note": row["Note"],
        "DecoderAddress": int(dec["SelectrixAddress"]) if dec else None,
        "DecoderPinNo": int(dec["PinNo"]) if dec else None,
        "EndpointKind": ep["Kind"] if ep else None,
        "EndpointTerminalId": int(ep["TerminalId"]) if ep else None,
        "EndpointLabel": ep["Label"] if ep else None,
    }

def upsert_cable(cur, cable_no: int, color: str, note: str) -> int:
    row = fetchone(cur, "SELECT CableId FROM Cable WHERE CableNo=?", (cable_no,))
    if row:
        cable_id = int(row["CableId"])
        exec_sql(cur, "UPDATE Cable SET Color=?, Note=? WHERE CableId=?", (color, note or None, cable_id))
        return cable_id
    exec_sql(cur, "INSERT INTO Cable(CableNo, Color, Note) VALUES (?,?,?)", (cable_no, color, note or None))
    return int(cur.lastrowid)

def list_cables(cur, q: str = "", status: str = "all") -> List[Dict[str, Any]]:
    sql = """
    WITH ep_all AS (
      SELECT m.CableId AS CableId, 1 AS Prio, 'TRACK' AS Kind,
             (b.BlockCode ||
              CASE WHEN IFNULL(b.BlockName,'')<>'' THEN ' - '||b.BlockName ELSE '' END ||
              ' '||ts.SectionRole||' '||tst.TerminalRole) AS Label
      FROM CableToTrackSectionTerminal m
      JOIN TrackSectionTerminal tst ON tst.TrackSectionTerminalId = m.TrackSectionTerminalId
      JOIN TrackSection ts ON ts.TrackSectionId = tst.TrackSectionId
      JOIN Block b ON b.BlockId = ts.BlockId

      UNION ALL
      SELECT m.CableId, 2, 'TURNOUT', (t.TurnoutCode||' '||tt.TerminalRole)
      FROM CableToTurnoutTerminal m
      JOIN TurnoutTerminal tt ON tt.TurnoutTerminalId = m.TurnoutTerminalId
      JOIN Turnout t ON t.TurnoutId = tt.TurnoutId

      UNION ALL
      SELECT m.CableId, 3, 'LED', (l.LedCode||' '||lt.TerminalRole)
      FROM CableToLedTerminal m
      JOIN LedTerminal lt ON lt.LedTerminalId = m.LedTerminalId
      JOIN Led l ON l.LedId = lt.LedId

      UNION ALL
      SELECT m.CableId, 4, 'SIGNAL', (s.SignalCode||' '||st.TerminalRole)
      FROM CableToSignalTerminal m
      JOIN SignalTerminal st ON st.SignalTerminalId = m.SignalTerminalId
      JOIN Signal s ON s.SignalId = st.SignalId
    ),
    ep AS (
      SELECT a.CableId, a.Kind, a.Label
      FROM ep_all a
      JOIN (SELECT CableId, MIN(Prio) AS Prio FROM ep_all GROUP BY CableId) mn
        ON mn.CableId=a.CableId AND mn.Prio=a.Prio
    )
    SELECT
      c.CableId,
      c.CableNo,
      c.Color,
      IFNULL(c.Note,'') AS Note,

      d.DecoderKind,
      d.Address AS SelectrixAddress,
      d.Name AS DecoderName,
      dp.PinNo,
      dp.PinRole,

      ep.Kind AS EndpointKind,
      ep.Label AS EndpointLabel,

      CASE WHEN cdp.CableId IS NOT NULL AND ep.Kind IS NOT NULL THEN 1 ELSE 0 END AS IsComplete
    FROM Cable c
    LEFT JOIN CableToDecoderPin cdp ON cdp.CableId = c.CableId
    LEFT JOIN DecoderPin dp ON dp.DecoderPinId = cdp.DecoderPinId
    LEFT JOIN Decoder d ON d.DecoderId = dp.DecoderId
    LEFT JOIN ep ON ep.CableId = c.CableId
    WHERE 1=1
    """
    params: List[Any] = []
    if q:
        like = f"%{q}%"
        sql += """
        AND (
          CAST(c.CableNo AS TEXT) LIKE ?
          OR c.Color LIKE ?
          OR IFNULL(c.Note,'') LIKE ?
          OR IFNULL(d.Name,'') LIKE ?
          OR CAST(IFNULL(d.Address,'') AS TEXT) LIKE ?
          OR IFNULL(d.DecoderKind,'') LIKE ?
          OR CAST(IFNULL(dp.PinNo,'') AS TEXT) LIKE ?
          OR IFNULL(ep.Label,'') LIKE ?
        )
        """
        params += [like, like, like, like, like, like, like, like]

    if status == "complete":
        sql += " AND (cdp.CableId IS NOT NULL AND ep.Kind IS NOT NULL)"
    elif status == "incomplete":
        sql += " AND (cdp.CableId IS NULL OR ep.Kind IS NULL)"

    sql += " ORDER BY c.CableNo"
    rows = fetchall(cur, sql, tuple(params))
    out: List[Dict[str, Any]] = []
    for r in rows:
        out.append({
            "CableId": int(r["CableId"]),
            "CableNo": int(r["CableNo"]),
            "Color": r["Color"],
            "Note": r["Note"],
            "DecoderKind": r["DecoderKind"],
            "SelectrixAddress": int(r["SelectrixAddress"]) if r["SelectrixAddress"] is not None else None,
            "DecoderName": r["DecoderName"],
            "PinNo": int(r["PinNo"]) if r["PinNo"] is not None else None,
            "PinRole": r["PinRole"],
            "EndpointKind": r["EndpointKind"],
            "EndpointLabel": r["EndpointLabel"],
            "IsComplete": bool(r["IsComplete"]),
        })
    return out
