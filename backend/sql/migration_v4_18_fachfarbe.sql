-- ===========================================================================
-- Migration V4.17 -> V4.18: Farbe pro Fach im Stundenplan (API 2.16)
--
-- class_subjects.color: '#rrggbb' oder NULL (= keine Farbe). Gesetzt wird sie mit
-- PATCH /subjects/{id} (nur Admin), die API prueft das Format.
-- Aendert keine bestehenden Daten.
-- NUR EINMAL AUSFUEHREN. VOR DEM AUSFUEHREN: Backup machen.
-- ===========================================================================

USE edudevice_db;

ALTER TABLE class_subjects
    ADD COLUMN color CHAR(7) NULL AFTER image;

-- Kontrolle: Spalte da, alle Faecher ohne Farbe
SHOW COLUMNS FROM class_subjects LIKE 'color';
SELECT COUNT(*) AS faecher, SUM(color IS NULL) AS ohne_farbe FROM class_subjects;
