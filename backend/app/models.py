"""
EduDevice REST-API - Datenbankmodelle (ORM), Schema V4.19
Bildet die Tabellen aus Joriks Schema V4 ab, die von der API benutzt werden.
Die Tabellen werden NICHT von der API erzeugt - das macht das SQL-Schema.
"""

import enum
from datetime import date as date_type
from sqlalchemy import (
    Column, Integer, SmallInteger, String, Text, DateTime, Date, Time, Boolean,
    DECIMAL, ForeignKey, Enum, TIMESTAMP, func, UniqueConstraint, JSON,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class RoleEnum(str, enum.Enum):
    schueler = "schueler"
    lehrkraft = "lehrkraft"
    admin = "admin"


GRADE_CATEGORIES = (
    "homework", "mini_test", "oral", "presentation", "classwork",
    "participation", "behaviour", "schularbeit", "project",
)
ATTENDANCE_STATUS = ("anwesend", "abwesend", "verspaetet")
ABSENCE_STATUS = ("abwesend", "verspaetet")              # zaehlt als Fehlstunde, kann entschuldigt werden
EXCUSE_STATUS = ("pending", "accepted", "rejected")
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr")
# V4.8: Arten von Kalendertagen (nur Tage, die vom normalen Wochenplan abweichen)
CALENDAR_DAY_TYPES = ("holiday", "autonomous_day", "break", "swapped_timetable", "info")
# V4.19: Gruppen sind frei (Tabelle student_groups). Diese Namen gab es bis V4.18 fix, sie werden fuer die
# alten Endpunkte (GET/PUT /classes/{id}/groups, POST /subjects mit "group") noch verstanden.
SPLIT_GROUPS = ("X", "Y")
ELECTIVES = ("MED", "NWTK", "SYT")


# ---------------- Benutzer ----------------
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    username = Column(String(50), nullable=False, unique=True)
    role = Column(Enum(RoleEnum), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    profile_image = Column(String(255), nullable=True)   # V4.5: Dateiname im Ordner uploads/avatars
    created_at = Column(DateTime, server_default=func.now())


class PasswordReset(Base):
    """V4.12: Link zum Passwort-Zuruecksetzen. Gespeichert wird nur der SHA-256-Hash des Tokens,
    der Token selbst steht nur in der Mail (wer die DB liest, kann damit nichts anfangen)."""
    __tablename__ = "password_resets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True)
    created_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)


# ---------------- Schulstruktur ----------------
class SchoolYear(Base):
    __tablename__ = "school_years"
    id = Column(Integer, primary_key=True, autoincrement=True)
    label = Column(String(20), nullable=False, unique=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    first_lesson_day = Column(Date, nullable=True)   # V4.8: erster Unterrichtstag
    last_lesson_day = Column(Date, nullable=True)    # V4.8: letzter Unterrichtstag


class SchoolCalendarDay(Base):
    """V4.8: Tag, der vom normalen Wochenplan abweicht (Feiertag, Ferien, getauschter Stundenplan ...).
    Ein Datum, das hier nicht steht, ist ein normaler Unterrichtstag."""
    __tablename__ = "school_calendar"
    date = Column(Date, primary_key=True)
    school_year_id = Column(Integer, ForeignKey("school_years.id"), nullable=False)
    day_type = Column(Enum(*CALENDAR_DAY_TYPES, name="calendar_day_type"), nullable=False)
    has_lessons = Column(Boolean, nullable=False)
    timetable_weekday = Column(Enum(*WEEKDAYS, name="calendar_weekday"), nullable=True)  # nur bei swapped_timetable
    note = Column(String(100), nullable=True)


class SchoolClass(Base):
    __tablename__ = "classes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    school_year_id = Column(Integer, ForeignKey("school_years.id"), nullable=False)
    name = Column(String(20), nullable=False)
    class_teacher_id = Column(Integer, ForeignKey("users.id"), nullable=True)   # V4.6: Klassenvorstand
    last_lesson_day = Column(Date, nullable=True)   # V4.10: frueher als das Schuljahr (z. B. 5. Klassen)


class StudentClass(Base):
    __tablename__ = "student_classes"
    __table_args__ = (UniqueConstraint("student_id", "class_id", name="uq_student_class"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False)


class Subject(Base):
    __tablename__ = "subjects"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False, unique=True)


class ClassSubject(Base):
    """Welche Lehrkraft unterrichtet welches Fach in welcher Klasse."""
    __tablename__ = "class_subjects"
    # V4.19: eindeutig pro Gruppe. NULL (ganze Klasse) zaehlt in MySQL nicht als doppelt -> prueft die API
    __table_args__ = (UniqueConstraint("class_id", "subject_id", "group_id", name="uq_class_subject_grp"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False)   # bei Wahlfaechern die "Hauptklasse"
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    image = Column(String(255), nullable=True)          # V4.13: Fachbild, Dateiname in uploads/subjects
    color = Column(String(7), nullable=True)            # V4.18: Farbe im Stundenplan, #rrggbb, NULL = keine
    group_id = Column(Integer, ForeignKey("student_groups.id", ondelete="RESTRICT"),
                      nullable=True)                    # V4.19: NULL = alle SchuelerInnen der Klassen


class StudentGroup(Base):
    """V4.19: frei benannte Gruppe (X, Y, MED, Robotik ...), kann SchuelerInnen aus allen Klassen haben.
    Heisst nicht "groups", weil GROUPS in MySQL 8 ein reserviertes Wort ist."""
    __tablename__ = "student_groups"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False, unique=True)
    created_at = Column(DateTime, server_default=func.now())


class StudentGroupMember(Base):
    __tablename__ = "student_group_members"
    group_id = Column(Integer, ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class ClassSubjectClass(Base):
    """V4.15: alle Klassen, die an einem Fach beteiligt sind (Wahlfach: 5A + 5B sitzen zusammen in MED).
    Die Hauptklasse class_subjects.class_id zaehlt immer dazu, auch wenn hier keine Zeile steht."""
    __tablename__ = "class_subject_classes"
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id", ondelete="CASCADE"), primary_key=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True)


class ClassSubjectStudent(Base):
    """V4.3: welche SchuelerInnen in einem Fach eingetragen sind (WebApp von Orest)."""
    __tablename__ = "class_subject_students"
    __table_args__ = (UniqueConstraint("class_subject_id", "student_id", name="uq_cs_student"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    added_at = Column(DateTime, server_default=func.now())


class Material(Base):
    """V4.3: Lernmaterialien. Die Datei liegt im Upload-Ordner, hier nur die Metadaten."""
    __tablename__ = "materials"
    id = Column(Integer, primary_key=True, autoincrement=True)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id", ondelete="CASCADE"), nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(150), nullable=False)
    original_name = Column(String(255), nullable=False)
    stored_name = Column(String(100), nullable=False, unique=True)
    mime_type = Column(String(100), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    uploaded_at = Column(DateTime, server_default=func.now())


# ---------------- Stundenplan / Anwesenheit ----------------
class Room(Base):
    """V4.14: Raeume als eigene Tabelle (vorher Freitext timetable.room)."""
    __tablename__ = "rooms"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False, unique=True)
    capacity = Column(Integer, nullable=True)


class TimetableEntry(Base):
    __tablename__ = "timetable"
    id = Column(Integer, primary_key=True, autoincrement=True)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id"), nullable=False)
    weekday = Column(Enum(*WEEKDAYS, name="weekday"), nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=True)          # V4.14
    room_ref = relationship(Room, lazy="joined")
    valid_from = Column(Date, nullable=False, default=date_type(2000, 1, 1))   # V4.11 (Seed ohne Angabe: gilt immer)
    valid_to = Column(Date, nullable=True)                                    # V4.11: NULL = offen

    @property
    def room(self):
        """Raumname wie frueher (z. B. fuer die Anwesenheit), None wenn kein Raum eingetragen ist."""
        return self.room_ref.name if self.room_ref is not None else None


class Lesson(Base):
    __tablename__ = "lessons"
    id = Column(Integer, primary_key=True, autoincrement=True)
    timetable_id = Column(Integer, ForeignKey("timetable.id"), nullable=False)
    date = Column(Date, nullable=False)
    cancelled = Column(Boolean, nullable=False, default=False)


class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    lesson_id = Column(Integer, ForeignKey("lessons.id"), nullable=False)
    status = Column(Enum(*ATTENDANCE_STATUS, name="attendance_status"), nullable=False)
    # V4.8: versaeumte Minuten (anwesend 0, abwesend ganze Stunde, verspaetet tatsaechliche Minuten,
    # NULL = verspaetet, Minuten unbekannt)
    minutes_missed = Column(SmallInteger, nullable=True)
    excuse_id = Column(Integer, ForeignKey("excuses.id"), nullable=True)


class Excuse(Base):
    """Entschuldigung (Schema V4.2, Pruefung durch den Klassenvorstand seit V4.6).
    Welche Fehlstunden dazugehoeren, steht in attendance.excuse_id."""
    __tablename__ = "excuses"
    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date_from = Column(Date, nullable=False)
    date_to = Column(Date, nullable=False)
    reason = Column(Text)
    status = Column(Enum(*EXCUSE_STATUS, name="excuse_status"), nullable=False, default="pending")
    submitted_at = Column(DateTime, nullable=False, server_default=func.now())
    teacher_comment = Column(Text, nullable=True)                              # V4.6
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)       # V4.6
    reviewed_at = Column(DateTime, nullable=True)                              # V4.6


class ExcuseAttachment(Base):
    """V4.9: Anhang zu einer Entschuldigung (Datei in UPLOAD_DIR/excuses)."""
    __tablename__ = "excuse_attachments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    excuse_id = Column(Integer, ForeignKey("excuses.id", ondelete="CASCADE"), nullable=False)
    original_name = Column(String(255), nullable=False)
    stored_name = Column(String(100), nullable=False, unique=True)
    mime_type = Column(String(100), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    uploaded_at = Column(DateTime, nullable=False, server_default=func.now())


# ---------------- Hausaufgaben ----------------
class Homework(Base):
    __tablename__ = "homework"
    id = Column(Integer, primary_key=True, autoincrement=True)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id"), nullable=False)
    description = Column(Text, nullable=False)
    due_date = Column(DateTime, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class HomeworkConfirmation(Base):
    __tablename__ = "homework_confirmations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    homework_id = Column(Integer, ForeignKey("homework.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    confirmed_at = Column(TIMESTAMP, nullable=True)
    status = Column(Enum("confirmed", "excused", name="confirmation_status"),
                    nullable=False, default="confirmed")


# ---------------- Noten ----------------
class Grade(Base):
    __tablename__ = "grades"
    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id"), nullable=False)
    category = Column(Enum(*GRADE_CATEGORIES, name="grade_category"), nullable=False)
    weight = Column(DECIMAL(4, 2), nullable=False, default=1.00)
    value = Column(DECIMAL(3, 1), nullable=False)
    date = Column(Date, nullable=False)
    homework_id = Column(Integer, ForeignKey("homework.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


# V4.14: jede Aenderung und Loeschung einer Note (fuer SchuelerInnen und zur Kontrolle)
GRADE_CHANGE_ACTIONS = ("updated", "deleted")


class GradeChange(Base):
    __tablename__ = "grade_changes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    grade_id = Column(Integer, nullable=False)          # kein Fremdschluessel: die Note kann geloescht sein
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id"), nullable=False)
    action = Column(Enum(*GRADE_CHANGE_ACTIONS, name="grade_change_action"), nullable=False)
    old_category = Column(String(20), nullable=False)
    old_value = Column(DECIMAL(3, 1), nullable=False)
    old_weight = Column(DECIMAL(4, 2), nullable=False)
    old_date = Column(Date, nullable=False)
    new_category = Column(String(20), nullable=True)    # bei "deleted" leer
    new_value = Column(DECIMAL(3, 1), nullable=True)
    new_weight = Column(DECIMAL(4, 2), nullable=True)
    new_date = Column(Date, nullable=True)
    changed_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    changed_at = Column(DateTime, nullable=False, server_default=func.now())
    shown_to_student = Column(Boolean, nullable=False)  # False: gleich wieder korrigiert




# Warnungen fuer Lehrkraefte - schreibt der naechtliche Lauf (dsp/src/score_job.py),
# die API liest sie und setzt nur acknowledged_at ("gesehen"). Tabelle seit V4.2, params seit V4.16.
ALERT_TYPES = ("fail_risk", "deterioration", "attendance_20", "attendance_30", "attendance_trend", "homework")
ALERT_SEVERITIES = ("info", "warning", "critical")


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id", ondelete="CASCADE"), nullable=False)
    type = Column(Enum(*ALERT_TYPES, name="alert_type"), nullable=False)
    severity = Column(Enum(*ALERT_SEVERITIES, name="alert_severity"), nullable=False)
    message = Column(Text, nullable=False)              # englischer Satz, Rueckfall ohne params
    params = Column(JSON, nullable=True)                # die Zahlen des Satzes (zum Uebersetzen)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    acknowledged_at = Column(DateTime, nullable=True)   # "gesehen" - gilt fuer alle, die sie sehen

    
# ---------------- Quiz (V4.4) ----------------
QUESTION_TYPES = ("mc", "tf", "gap")   # Multiple Choice, Wahr/Falsch, Lueckentext


class Quiz(Base):
    __tablename__ = "quizzes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    class_subject_id = Column(Integer, ForeignKey("class_subjects.id"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_published = Column(Boolean, nullable=False, default=False)
    created_at = Column(TIMESTAMP, server_default=func.now())


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False)
    position = Column(Integer, nullable=False, default=0)
    type = Column(Enum(*QUESTION_TYPES, name="question_type"), nullable=False)
    question_text = Column(Text, nullable=False)
    points = Column(Integer, nullable=False, default=1)


class QuizOption(Base):
    """mc/tf: Antwortmoeglichkeit. gap: akzeptierte Antwort fuer Luecke gap_index."""
    __tablename__ = "quiz_options"
    id = Column(Integer, primary_key=True, autoincrement=True)
    question_id = Column(Integer, ForeignKey("quiz_questions.id", ondelete="CASCADE"), nullable=False)
    option_text = Column(String(500), nullable=False)
    is_correct = Column(Boolean, nullable=False, default=False)
    gap_index = Column(Integer, nullable=True)
    position = Column(Integer, nullable=False, default=0)


class QuizResult(Base):
    """Eine Abgabe pro SchuelerIn und Quiz (wird von Joriks Pipeline gelesen)."""
    __tablename__ = "quiz_results"
    __table_args__ = (UniqueConstraint("quiz_id", "student_id", name="uq_quiz_result"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    score = Column(Integer, nullable=False)
    max_score = Column(Integer, nullable=True)
    submitted_at = Column(TIMESTAMP, server_default=func.now())


class QuizAnswer(Base):
    """Einzelne Antwort einer Abgabe (mc/tf: gewaehlte Option, gap: Text pro Luecke)."""
    __tablename__ = "quiz_answers"
    id = Column(Integer, primary_key=True, autoincrement=True)
    result_id = Column(Integer, ForeignKey("quiz_results.id", ondelete="CASCADE"), nullable=False)
    question_id = Column(Integer, ForeignKey("quiz_questions.id", ondelete="CASCADE"), nullable=False)
    option_id = Column(Integer, ForeignKey("quiz_options.id", ondelete="SET NULL"), nullable=True)
    gap_index = Column(Integer, nullable=True)
    text_answer = Column(String(500), nullable=True)
    is_correct = Column(Boolean, nullable=False)
