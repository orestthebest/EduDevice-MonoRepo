-- ===========================================================================
-- Migration V4.19 TEIL 2 von 2: alte Gruppen-Spalten entfernen (API 2.16)
--
-- ERST AUSFUEHREN, WENN TEIL 1 (migration_v4_19_gruppen_allgemein.sql) gelaufen ist
-- und alle Kontroll-Zeilen dort "vorher = nachher" gezeigt haben.
-- Entfernt: class_subjects.group_name (+ alter Schluessel), student_classes.split_group / elective.
-- Die Daten stehen jetzt in student_groups / student_group_members / class_subjects.group_id.
-- ===========================================================================

USE edudevice_db;

ALTER TABLE class_subjects DROP INDEX uq_class_subject_group;
ALTER TABLE class_subjects DROP COLUMN group_name;
ALTER TABLE student_classes DROP COLUMN split_group, DROP COLUMN elective;

-- Kontrolle: die alten Spalten sind weg, der neue Schluessel ist da
SHOW COLUMNS FROM class_subjects;
SHOW COLUMNS FROM student_classes;
SHOW INDEX FROM class_subjects WHERE Key_name LIKE 'uq_%';
