-- ===========================================================================
-- Migration V4.16 -> V4.17: Aenderungen und Loeschungen von Noten festhalten
--
-- Jede Aenderung (PATCH /grades/{id}) und Loeschung (DELETE /grades/{id}) wird
-- hier gespeichert, mit altem und neuem Wert und wer es war. SchuelerInnen sehen
-- eine Aenderung nur, wenn shown_to_student = 1 (der alte Wert stand schon
-- laenger als eine Stunde). grade_id ohne Fremdschluessel: die Note kann geloescht sein.
-- Nur eine neue Tabelle, aendert keine bestehenden Daten.
-- ===========================================================================

USE edudevice_db;

CREATE TABLE grade_changes (
    id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    grade_id         INT UNSIGNED NOT NULL,
    student_id       INT UNSIGNED NOT NULL,
    class_subject_id INT UNSIGNED NOT NULL,
    action           ENUM('updated', 'deleted') NOT NULL,
    old_category     VARCHAR(20)  NOT NULL,
    old_value        DECIMAL(3,1) NOT NULL,
    old_weight       DECIMAL(4,2) NOT NULL,
    old_date         DATE         NOT NULL,
    new_category     VARCHAR(20)  NULL,
    new_value        DECIMAL(3,1) NULL,
    new_weight       DECIMAL(4,2) NULL,
    new_date         DATE         NULL,
    changed_by       INT UNSIGNED NOT NULL,
    changed_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    shown_to_student BOOLEAN NOT NULL,
    FOREIGN KEY (student_id)       REFERENCES users(id),
    FOREIGN KEY (class_subject_id) REFERENCES class_subjects(id),
    FOREIGN KEY (changed_by)       REFERENCES users(id),
    INDEX idx_grade_changes_student (student_id, changed_at),
    INDEX idx_grade_changes_grade (grade_id)
) ENGINE=InnoDB;

-- Kontrolle
SHOW COLUMNS FROM grade_changes;