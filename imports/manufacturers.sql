INSERT INTO Manufacturer (ManufacturerCode, ManufacturerName, ProductDesignation, Website, Note)
VALUES
('RAUTENHAUS', 'rautenhaus digital', 'RMX7 / Selectrix / Selectrix2 Zentralen & Module', 'https://www.rautenhaus-digital.de/', NULL),
('DIGIRAIL',   'DIGIRAIL',          'SelecTrix® Baugruppen & Software (historisch: MÜT)', 'https://digirail.de/', NULL),
('MTTM',       'MTTM',              'Selectrix‑Komponenten (Kleinserie)', 'https://www.mttm.de/', NULL),
('DH',         'Doehler & Haass',   'Decoder & Komponenten (u. a. SelecTRIX®/DCC)', 'https://doehler-haass.de/cms/', NULL),
('TRIX',       'TRIX',              'Selectrix (Produktlinie/Marke)', 'https://www.trix.de/', NULL),
('STAERZ',     'Modellbahn Digital Peter Stärz', 'Selectrix‑Komponenten (u. a. Vertrieb D&H)', 'https://www.firma-staerz.de/', NULL),
('UHLENBROCK', 'Uhlenbrock',        'Selectrix‑kompatible Multiprotokoll‑Decoder/Zubehör', 'https://www.uhlenbrock.de/', NULL),
('CT',         'cT Elektronik (Tran)', 'Selectrix‑Decoder (historisch)', NULL, 'Hinweis: laut Quelle geschlossen (2022).'),
('UWEMAGNUS', 'Uwe Magnus', 'Selectrix Selbstbauprojekte (Handregler, Interface, Besetztmelder, Funktionsdecoder, u.a.)', 'https://www.uwe-magnus.de/', NULL),
('MARTSCH', 'SchnorpsTronik (Norbert Martsch)', 'SX‑Elektronik & Modelleisenbahn (Selectrix‑Selbstbau/Module)', 'https://www.schnorpstronik.de/', 'Alternative Domain: https://www.norbert-martsch.de/'),
('OPENSX', 'OpenSX', 'OpenSource Hard-/Software rund um Selectrix (Arduino/AVR Projekte)', 'https://opensx.net/', 'GitHub: https://github.com/opensx')
ON CONFLICT(ManufacturerCode) DO UPDATE SET
  ManufacturerName   = excluded.ManufacturerName,
  ProductDesignation = excluded.ProductDesignation,
  Website            = excluded.Website,
  Note               = excluded.Note;
