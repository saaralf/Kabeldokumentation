PRAGMA foreign_keys = ON;

INSERT OR IGNORE INTO Central(CentralCode, CentralSystem, CentralName, Note)
VALUES ('Z1','SX','SX Zentrale 1',NULL);

INSERT OR IGNORE INTO Bus(CentralId, BusNo, BusCode, Note)
SELECT c.CentralId, 0, c.CentralSystem || '0', 'Nur Lokdecoder'
FROM Central c WHERE c.CentralCode='Z1';

INSERT OR IGNORE INTO Bus(CentralId, BusNo, BusCode, Note)
SELECT c.CentralId, 1, c.CentralSystem || '1', 'Zubehör/Funktions-/Besetztmelderdecoder'
FROM Central c WHERE c.CentralCode='Z1';

WITH RECURSIVE n(i) AS (
  SELECT 1
  UNION ALL
  SELECT i+1 FROM n WHERE i < 112
)
INSERT OR IGNORE INTO SelectrixAddress(BusId, Address)
SELECT b.BusId, n.i
FROM Bus b
CROSS JOIN n;

INSERT OR IGNORE INTO Manufacturer(ManufacturerCode, ManufacturerName, ProductDesignation, Website, Note)
VALUES
  ('DH','Döhler & Haass','Decoder/Zubehör','https://www.doerhler-haass.de',''),
  ('TAMS','Tams Elektronik','Decoder/Zubehör','https://tams-online.de',''),
  ('UH','Uhlenbrock','Decoder/Zubehör','https://www.uhlenbrock.de','');

-- Example track
INSERT OR IGNORE INTO Track(TrackCode, TrackName, Note)
VALUES ('G1','Hauptgleis',NULL);
