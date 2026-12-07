-- ===========================================================================
-- Migration V4.18 -> V4.19: Gruppen allgemein statt fix X/Y + MED/NWTK/SYT (API 2.16)
-- TEIL 1 von 2: neue Tabellen anlegen und die bestehenden Daten uebernehmen.
--               Die alten Spalten bleiben noch, entfernt werden sie erst in Teil 2.
--
-- 1. student_groups (Name eindeutig) + student_group_members
--    (Tabelle heisst nicht "groups": GROUPS ist in MySQL 8 ein reserviertes Wort)
-- 2. Gruppen X, Y, MED, NWTK, SYT anlegen
-- 3. Mitglieder aus student_classes.split_group / elective uebernehmen
-- 4. class_subjects.group_id (FK, ON DELETE RESTRICT) aus group_name setzen
-- 5. neuer eindeutiger Schluessel (class_id, subject_id, group_id)
--
-- Regel ab jetzt: Wer ist im Fach? SchuelerInnen aus allen beteiligten Klassen
-- (class_subject_classes), und wenn group_id gesetzt ist, nur die Mitglieder der Gruppe.
-- Das ergibt fuer alle bestehenden Faecher genau dieselben SchuelerInnen wie vorher.
--
-- Zeichensatz: neue Tabellen und Vergleiche ausdruecklich utf8mb4_unicode_ci wie die alten Tabellen
-- (sonst MySQL 8: ERROR 1267 Illegal mix of collations, am 7.12.2026 am Server passiert).
-- NUR EINMAL AUSFUEHREN. VOR DEM AUSFUEHREN: Backup machen und die API stoppen.
-- Danach die Kontroll-Abfragen am Ende lesen. Erst wenn sie stimmen: Teil 2.
-- ===========================================================================

USE edudevice_db;

-- 1.
CREATE TABLE student_groups (
    id         INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(50) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_student_groups_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE student_group_members (
    group_id   INT UNSIGNED NOT NULL,
    student_id INT UNSIGNED NOT NULL,
    PRIMARY KEY (group_id, student_id),
    KEY idx_sgm_student (student_id),
    CONSTRAINT fk_sgm_group   FOREIGN KEY (group_id)   REFERENCES student_groups(id) ON DELETE CASCADE,
    CONSTRAINT fk_sgm_student FOREIGN KEY (student_id) REFERENCES users(id)          ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2.
INSERT INTO student_groups (name) VALUES ('X'), ('Y'), ('MED'), ('NWTK'), ('SYT');

-- 3. (CAST: der ENUM-Wert wird als Text verglichen)
INSERT IGNORE INTO student_group_members (group_id, student_id)
SELECT g.id, sc.student_id
FROM student_classes sc JOIN student_groups g ON g.name = CAST(sc.split_group AS CHAR) COLLATE utf8mb4_unicode_ci
WHERE sc.split_group IS NOT NULL;

INSERT IGNORE INTO student_group_members (group_id, student_id)
SELECT g.id, sc.student_id
FROM student_classes sc JOIN student_groups g ON g.name = CAST(sc.elective AS CHAR) COLLATE utf8mb4_unicode_ci
WHERE sc.elective IS NOT NULL;

-- 4.
ALTER TABLE class_subjects
    ADD COLUMN group_id INT UNSIGNED NULL AFTER teacher_id,
    ADD KEY idx_cs_group (group_id),
    ADD CONSTRAINT fk_cs_group FOREIGN KEY (group_id) REFERENCES student_groups(id) ON DELETE RESTRICT;

UPDATE class_subjects cs JOIN student_groups g ON g.name = CAST(cs.group_name AS CHAR) COLLATE utf8mb4_unicode_ci
SET cs.group_id = g.id
WHERE cs.group_name IS NOT NULL;

-- 5.
ALTER TABLE class_subjects
    ADD UNIQUE KEY uq_class_subject_grp (class_id, subject_id, group_id);

-- ---------------------------------------------------------------------------
-- Kontrolle: in jeder Zeile muessen "vorher" und "nachher" gleich sein
-- ---------------------------------------------------------------------------
SELECT 'Mitglieder X/Y'          AS was,
       (SELECT COUNT(*) FROM student_classes WHERE split_group IS NOT NULL) AS vorher,
       (SELECT COUNT(*) FROM student_group_members m JOIN student_groups g ON g.id = m.group_id
         WHERE g.name IN ('X','Y'))                                         AS nachher
UNION ALL
SELECT 'Mitglieder Wahlfaecher',
       (SELECT COUNT(*) FROM student_classes WHERE elective IS NOT NULL),
       (SELECT COUNT(*) FROM student_group_members m JOIN student_groups g ON g.id = m.group_id
         WHERE g.name IN ('MED','NWTK','SYT'))
UNION ALL
SELECT 'Faecher mit Gruppe',
       (SELECT COUNT(*) FROM class_subjects WHERE group_name IS NOT NULL),
       (SELECT COUNT(*) FROM class_subjects WHERE group_id IS NOT NULL)
UNION ALL
SELECT 'Gruppe falsch zugeordnet (muss 0 sein)',
       0,
       (SELECT COUNT(*) FROM class_subjects cs LEFT JOIN student_groups g ON g.id = cs.group_id
         WHERE NOT (CAST(cs.group_name AS CHAR) COLLATE utf8mb4_unicode_ci <=> g.name));

SELECT id, name FROM student_groups ORDER BY id;
