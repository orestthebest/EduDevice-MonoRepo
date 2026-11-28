-- ===========================================================================
-- Migration V4.13 -> V4.14: Raeume als eigene Tabelle (API 2.14)
--
-- 1. Neue Tabelle rooms (Name eindeutig, gross/klein egal)
-- 2. Alle bisherigen Raum-Texte aus timetable.room werden zu Raeumen (z. B. auch Joriks "SIM")
-- 3. timetable.room_id verweist auf rooms.id, danach wird timetable.room entfernt
--
-- NUR EINMAL AUSFUEHREN (Schritt 3 entfernt die alte Spalte). VOR DEM AUSFUEHREN: Backup machen.
-- Achtung Jorik: Sim-Skripte, die timetable.room setzen, muessen danach room_id benutzen.
-- ===========================================================================

USE edudevice_db;

-- 1. Raeume (gleiche Sortierung wie die anderen Tabellen, damit der Vergleich in Schritt 2 klappt)
CREATE TABLE IF NOT EXISTS rooms (
    id        INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name      VARCHAR(50)  NOT NULL,
    capacity  INT UNSIGNED NULL,
    UNIQUE KEY uq_rooms_name (name),
    CHECK (capacity IS NULL OR capacity > 0)
) ENGINE=InnoDB;

-- 2. bisherige Raum-Texte uebernehmen (doppelte, auch "k22"/"K22", werden nur einmal angelegt)
INSERT IGNORE INTO rooms (name)
SELECT DISTINCT TRIM(room) FROM timetable WHERE room IS NOT NULL AND TRIM(room) <> '';

ALTER TABLE timetable
    ADD COLUMN room_id INT UNSIGNED NULL AFTER end_time,
    ADD CONSTRAINT fk_timetable_room FOREIGN KEY (room_id) REFERENCES rooms(id);

UPDATE timetable t JOIN rooms r ON r.name = TRIM(t.room)
SET t.room_id = r.id
WHERE t.room IS NOT NULL AND TRIM(t.room) <> '';

-- Kontrolle VOR dem Entfernen: muss 0 sein
SELECT COUNT(*) AS raum_text_ohne_room_id
FROM timetable WHERE room IS NOT NULL AND TRIM(room) <> '' AND room_id IS NULL;

-- 3. alte Spalte entfernen
ALTER TABLE timetable DROP COLUMN room;

-- Kontrolle
SELECT r.name AS raum, COUNT(t.id) AS stundenplan_eintraege
FROM rooms r LEFT JOIN timetable t ON t.room_id = r.id GROUP BY r.id, r.name ORDER BY r.name;
