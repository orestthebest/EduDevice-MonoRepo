-- ===========================================================================
-- Migration V4.12 -> V4.13: Fachbild (API 2.14)
-- class_subjects.image = Dateiname im Ordner /srv/edudevice/uploads/subjects (wie users.profile_image).
-- Aendert keine bestehenden Daten. VOR DEM AUSFUEHREN: Backup machen.
-- ===========================================================================

USE edudevice_db;

ALTER TABLE class_subjects ADD COLUMN image VARCHAR(255) NULL;

-- Kontrolle
SHOW COLUMNS FROM class_subjects LIKE 'image';
