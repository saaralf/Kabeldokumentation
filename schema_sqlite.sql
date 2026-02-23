PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Central (
  CentralId     INTEGER PRIMARY KEY AUTOINCREMENT,
  CentralCode   TEXT NOT NULL UNIQUE,
  CentralSystem TEXT NOT NULL CHECK (CentralSystem IN ('SX','RMX')),
  CentralName   TEXT NULL,
  Note          TEXT NULL
);

CREATE TABLE IF NOT EXISTS Bus (
  BusId     INTEGER PRIMARY KEY AUTOINCREMENT,
  CentralId INTEGER NOT NULL REFERENCES Central(CentralId) ON DELETE CASCADE,
  BusNo     INTEGER NOT NULL CHECK (BusNo IN (0,1)),
  BusCode   TEXT NOT NULL,
  Note      TEXT NULL,
  UNIQUE (CentralId, BusNo),
  UNIQUE (CentralId, BusCode)
);

CREATE TABLE IF NOT EXISTS SelectrixAddress (
  BusId   INTEGER NOT NULL REFERENCES Bus(BusId) ON DELETE CASCADE,
  Address INTEGER NOT NULL CHECK (Address BETWEEN 1 AND 112),
  PRIMARY KEY (BusId, Address)
);

CREATE TABLE IF NOT EXISTS Manufacturer (
  ManufacturerId     INTEGER PRIMARY KEY AUTOINCREMENT,
  ManufacturerCode   TEXT NOT NULL UNIQUE,
  ManufacturerName   TEXT NOT NULL,
  ProductDesignation TEXT NULL,
  Website            TEXT NULL,
  Note               TEXT NULL
);

CREATE TABLE IF NOT EXISTS Decoder (
  DecoderId      INTEGER PRIMARY KEY AUTOINCREMENT,
  DecoderKind    TEXT NOT NULL CHECK (DecoderKind IN ('LOCO','FUNCTION','OCCUPANCY')),
  BusId          INTEGER NOT NULL,
  Address        INTEGER NOT NULL,
  ChannelCount   INTEGER NOT NULL CHECK (ChannelCount > 0),
  Name           TEXT NOT NULL,
  ManufacturerId INTEGER NULL REFERENCES Manufacturer(ManufacturerId),
  FOREIGN KEY (BusId) REFERENCES Bus(BusId),
  FOREIGN KEY (BusId, Address) REFERENCES SelectrixAddress(BusId, Address),
  UNIQUE (BusId, Address),
  CHECK (
    Address BETWEEN 1 AND 112
  )
);


CREATE TABLE IF NOT EXISTS DecoderPin (
  DecoderPinId INTEGER PRIMARY KEY AUTOINCREMENT,
  DecoderId    INTEGER NOT NULL REFERENCES Decoder(DecoderId) ON DELETE CASCADE,
  PinNo        INTEGER NOT NULL CHECK (PinNo >= 0),
  PinRole      TEXT NOT NULL,
  Label        TEXT NULL,
  UNIQUE (DecoderId, PinNo)
);

CREATE TRIGGER IF NOT EXISTS trg_Decoder_BusRules
AFTER INSERT ON Decoder
BEGIN
  SELECT CASE
    WHEN EXISTS (
      SELECT 1
      FROM Decoder d
      JOIN Bus b ON b.BusId = d.BusId
      WHERE d.DecoderId = NEW.DecoderId
        AND ((b.BusNo = 0 AND d.DecoderKind <> 'LOCO')
          OR (b.BusNo = 1 AND d.DecoderKind = 'LOCO'))
    )
    THEN RAISE(ABORT, 'Bus 0 ist nur für Lokdecoder (DecoderKind=LOCO). Lokdecoder dürfen nicht auf Bus 1.')
  END;
END;

CREATE TRIGGER IF NOT EXISTS trg_Decoder_BusRules_Update
AFTER UPDATE OF DecoderKind, BusId ON Decoder
BEGIN
  SELECT CASE
    WHEN EXISTS (
      SELECT 1
      FROM Decoder d
      JOIN Bus b ON b.BusId = d.BusId
      WHERE d.DecoderId = NEW.DecoderId
        AND ((b.BusNo = 0 AND d.DecoderKind <> 'LOCO')
          OR (b.BusNo = 1 AND d.DecoderKind = 'LOCO'))
    )
    THEN RAISE(ABORT, 'Bus 0 ist nur für Lokdecoder (DecoderKind=LOCO). Lokdecoder dürfen nicht auf Bus 1.')
  END;
END;

CREATE TABLE IF NOT EXISTS Cable (
  CableId INTEGER PRIMARY KEY AUTOINCREMENT,
  CableNo INTEGER NOT NULL UNIQUE,
  Color   TEXT NOT NULL CHECK (Color IN ('RED','BLUE')),
  Note    TEXT NULL
);

CREATE TABLE IF NOT EXISTS CableToDecoderPin (
  CableId      INTEGER PRIMARY KEY REFERENCES Cable(CableId) ON DELETE CASCADE,
  DecoderPinId INTEGER NOT NULL UNIQUE REFERENCES DecoderPin(DecoderPinId) ON DELETE RESTRICT
);


CREATE TABLE IF NOT EXISTS Track (
  TrackId   INTEGER PRIMARY KEY AUTOINCREMENT,
  TrackCode TEXT NOT NULL UNIQUE,
  TrackName TEXT NULL,
  Note      TEXT NULL
);


CREATE TABLE IF NOT EXISTS Block (
  BlockId   INTEGER PRIMARY KEY AUTOINCREMENT,
  BlockCode TEXT NOT NULL UNIQUE,
  BlockName TEXT NULL,
  TrackId   INTEGER NULL REFERENCES Track(TrackId) ON DELETE SET NULL,
  TrackPos  INTEGER NULL
);


CREATE TABLE IF NOT EXISTS TrackSection (
  TrackSectionId INTEGER PRIMARY KEY AUTOINCREMENT,
  BlockId        INTEGER NOT NULL REFERENCES Block(BlockId) ON DELETE CASCADE,
  SectionRole    TEXT NOT NULL CHECK (SectionRole IN ('MAIN','BRAKE_L','BRAKE_R')),
  IsEnabled      INTEGER NOT NULL DEFAULT 1 CHECK (IsEnabled IN (0,1)),
  UNIQUE (BlockId, SectionRole)
);

CREATE TABLE IF NOT EXISTS TrackSectionTerminal (
  TrackSectionTerminalId INTEGER PRIMARY KEY AUTOINCREMENT,
  TrackSectionId         INTEGER NOT NULL REFERENCES TrackSection(TrackSectionId) ON DELETE CASCADE,
  TerminalRole           TEXT NOT NULL CHECK (TerminalRole IN ('RED','BLUE')),
  UNIQUE (TrackSectionId, TerminalRole)
);

CREATE TABLE IF NOT EXISTS CableToTrackSectionTerminal (
  CableId               INTEGER PRIMARY KEY REFERENCES Cable(CableId) ON DELETE CASCADE,
  TrackSectionTerminalId INTEGER NOT NULL UNIQUE REFERENCES TrackSectionTerminal(TrackSectionTerminalId) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS Turnout (
  TurnoutId   INTEGER PRIMARY KEY AUTOINCREMENT,
  TurnoutCode TEXT NOT NULL UNIQUE,
  TurnoutName TEXT NULL
);

CREATE TABLE IF NOT EXISTS TurnoutTerminal (
  TurnoutTerminalId INTEGER PRIMARY KEY AUTOINCREMENT,
  TurnoutId         INTEGER NOT NULL REFERENCES Turnout(TurnoutId) ON DELETE CASCADE,
  TerminalRole      TEXT NOT NULL,
  UNIQUE (TurnoutId, TerminalRole)
);

CREATE TABLE IF NOT EXISTS CableToTurnoutTerminal (
  CableId          INTEGER PRIMARY KEY REFERENCES Cable(CableId) ON DELETE CASCADE,
  TurnoutTerminalId INTEGER NOT NULL UNIQUE REFERENCES TurnoutTerminal(TurnoutTerminalId) ON DELETE RESTRICT
);


CREATE TABLE IF NOT EXISTS BlockTurnout (
  BlockId   INTEGER NOT NULL REFERENCES Block(BlockId) ON DELETE CASCADE,
  TurnoutId INTEGER NOT NULL REFERENCES Turnout(TurnoutId) ON DELETE CASCADE,
  Role      TEXT NULL,
  PRIMARY KEY (BlockId, TurnoutId)
);


CREATE TABLE IF NOT EXISTS Route (
  RouteId     INTEGER PRIMARY KEY AUTOINCREMENT,
  RouteCode   TEXT NOT NULL UNIQUE,
  RouteName   TEXT NULL,
  FromBlockId INTEGER NULL REFERENCES Block(BlockId) ON DELETE SET NULL,
  ToBlockId   INTEGER NULL REFERENCES Block(BlockId) ON DELETE SET NULL,
  Note        TEXT NULL
);

CREATE TABLE IF NOT EXISTS RouteTurnout (
  RouteTurnoutId INTEGER PRIMARY KEY AUTOINCREMENT,
  RouteId        INTEGER NOT NULL REFERENCES Route(RouteId) ON DELETE CASCADE,
  TurnoutId      INTEGER NOT NULL REFERENCES Turnout(TurnoutId) ON DELETE RESTRICT,
  SeqNo          INTEGER NOT NULL DEFAULT 1,
  Position       TEXT NOT NULL CHECK (Position IN ('STRAIGHT','DIVERGING')),
  UNIQUE (RouteId, TurnoutId),
  UNIQUE (RouteId, SeqNo)
);

CREATE TABLE IF NOT EXISTS Led (
  LedId   INTEGER PRIMARY KEY AUTOINCREMENT,
  LedCode TEXT NOT NULL UNIQUE,
  LedName TEXT NULL
);

CREATE TABLE IF NOT EXISTS LedTerminal (
  LedTerminalId INTEGER PRIMARY KEY AUTOINCREMENT,
  LedId         INTEGER NOT NULL REFERENCES Led(LedId) ON DELETE CASCADE,
  TerminalRole  TEXT NOT NULL,
  UNIQUE (LedId, TerminalRole)
);

CREATE TABLE IF NOT EXISTS CableToLedTerminal (
  CableId       INTEGER PRIMARY KEY REFERENCES Cable(CableId) ON DELETE CASCADE,
  LedTerminalId INTEGER NOT NULL UNIQUE REFERENCES LedTerminal(LedTerminalId) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS Signal (
  SignalId   INTEGER PRIMARY KEY AUTOINCREMENT,
  SignalCode TEXT NOT NULL UNIQUE,
  SignalName TEXT NULL
);

CREATE TABLE IF NOT EXISTS SignalTerminal (
  SignalTerminalId INTEGER PRIMARY KEY AUTOINCREMENT,
  SignalId         INTEGER NOT NULL REFERENCES Signal(SignalId) ON DELETE CASCADE,
  TerminalRole     TEXT NOT NULL,
  UNIQUE (SignalId, TerminalRole)
);

CREATE TABLE IF NOT EXISTS CableToSignalTerminal (
  CableId          INTEGER PRIMARY KEY REFERENCES Cable(CableId) ON DELETE CASCADE,
  SignalTerminalId INTEGER NOT NULL UNIQUE REFERENCES SignalTerminal(SignalTerminalId) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS IX_Block_Track ON Block(TrackId, TrackPos);
