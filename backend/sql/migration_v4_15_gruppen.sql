-- ===========================================================================
-- Migration V4.14 -> V4.15: Gruppen X/Y und Wahlfaecher (API 2.14)
--
-- 1. student_classes: split_group (X/Y, fix pro Klasse) und elective (MED/NWTK/SYT, fix pro SchuelerIn)
-- 2. class_subjects.group_name: NULL = ganze Klasse, sonst X/Y oder ein Wahlfach
--    UNIQUE (class_id, subject_id) -> (class_id, subject_id, group_name)
--    ("D fuer X bei PAE" + "D fuer Y bei KOH" ist damit erlaubt; NULL doppelt prueft die API)
-- 3. class_subject_classes: alle beteiligten Klassen eines Fachs (Wahlfach: 5A + 5B zusammen)
--    Bestehende Faecher bekommen ihre Klasse als einzige beteiligte Klasse.
--
-- Aendert keine bestehenden Zuordnungen (alle Faecher bleiben "ganze Klasse").
-- NUR EINMAL AUSFUEHREN. VOR DEM AUSFUEHREN: Backup machen.
-- ===========================================================================

USE edudevice_db;

-- 1.
ALTER TABLE student_classes
    ADD COLUMN split_group ENUM('X','Y') NULL,
    ADD COLUMN elective ENUM('MED','NWTK','SYT') NULL;

-- 2. neuen Schluessel ZUERST anlegen (der alte wird sonst vom Fremdschluessel auf class_id gebraucht)
ALTER TABLE class_subjects
    ADD COLUMN group_name ENUM('X','Y','MED','NWTK','SYT') NULL,
    ADD UNIQUE KEY uq_class_subject_group (class_id, subject_id, group_name);
ALTER TABLE class_subjects DROP INDEX uq_class_subject;

-- 3.
CREATE TABLE IF NOT EXISTS class_subject_classes (
    class_subject_id INT UNSIGNED NOT NULL,
    class_id         INT UNSIGNED NOT NULL,
    PRIMARY KEY (class_subject_id, class_id),
    KEY idx_csc_class (class_id),
    CONSTRAINT fk_csc_subject FOREIGN KEY (class_subject_id) REFERENCES class_subjects(id) ON DELETE CASCADE,
    CONSTRAINT fk_csc_class   FOREIGN KEY (class_id)         REFERENCES classes(id)        ON DELETE CASCADE
) ENGINE=InnoDB;

INSERT IGNORE INTO class_subject_classes (class_subject_id, class_id)
SELECT id, class_id FROM class_subjects;

-- Kontrolle: gleich viele Zeilen wie Faecher
SELECT (SELECT COUNT(*) FROM class_subjects) AS faecher,
       (SELECT COUNT(*) FROM class_subject_classes) AS beteiligte_klassen;
SHOW INDEX FROM class_subjects WHERE Key_name LIKE 'uq_%';
