"""
Gruppen und Wahlfaecher (V4.15).

- Jede Klasse hat fix die Gruppen X und Y (student_classes.split_group).
- Jede SchuelerIn hat hoechstens ein Wahlfach MED / NWTK / SYT (student_classes.elective).
- Ein Fach (class_subjects) ist fuer die ganze Klasse (group_name NULL), fuer X/Y oder fuer ein Wahlfach.
  Wahlfaecher koennen mehrere Klassen haben (class_subject_classes).
- Die SchuelerInnen eines Gruppen-/Wahlfachs (class_subject_students) ergeben sich automatisch und
  werden nachgezogen, wenn der Admin die Zuordnung aendert. Faecher fuer die ganze Klasse bleiben wie bisher
  (die Lehrkraft kann dort selbst SchuelerInnen hinzufuegen/entfernen).
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import models as m


def is_elective(group: str | None) -> bool:
    return group in m.ELECTIVES


def class_ids_of(db: Session, cs: m.ClassSubject) -> list[int]:
    """Beteiligte Klassen, die Hauptklasse immer zuerst."""
    others = [r[0] for r in db.query(m.ClassSubjectClass.class_id)
              .filter(m.ClassSubjectClass.class_subject_id == cs.id, m.ClassSubjectClass.class_id != cs.class_id)]
    return [cs.class_id] + sorted(others)


def class_names_map(db: Session, cs_ids: list[int]) -> dict[int, list[str]]:
    """class_subject_id -> Namen aller beteiligten Klassen (sortiert), fuer SubjectOut.class_names."""
    if not cs_ids:
        return {}
    pairs = set(db.query(m.ClassSubject.id, m.ClassSubject.class_id).filter(m.ClassSubject.id.in_(cs_ids)))
    pairs |= set(db.query(m.ClassSubjectClass.class_subject_id, m.ClassSubjectClass.class_id)
                 .filter(m.ClassSubjectClass.class_subject_id.in_(cs_ids)))
    names = dict(db.query(m.SchoolClass.id, m.SchoolClass.name)
                 .filter(m.SchoolClass.id.in_({c for _, c in pairs})))
    result: dict[int, list[str]] = {cs_id: [] for cs_id in cs_ids}
    for cs_id, class_id in pairs:
        result[cs_id].append(names[class_id])
    return {k: sorted(v) for k, v in result.items()}


def subjects_of_class(class_id: int):
    """SQL-Bedingung: Fach gehoert zur Klasse (Hauptklasse oder beteiligt)."""
    involved = select(m.ClassSubjectClass.class_subject_id).where(m.ClassSubjectClass.class_id == class_id)
    return or_(m.ClassSubject.class_id == class_id, m.ClassSubject.id.in_(involved))


def members(db: Session, cs: m.ClassSubject) -> set[int]:
    """SchuelerInnen, die laut Gruppe/Wahlfach in dieses Fach gehoeren."""
    q = (db.query(m.StudentClass.student_id)
         .join(m.User, m.User.id == m.StudentClass.student_id).filter(m.User.role == "schueler"))
    if cs.group_name is None:
        q = q.filter(m.StudentClass.class_id == cs.class_id)
    elif is_elective(cs.group_name):
        q = q.filter(m.StudentClass.class_id.in_(class_ids_of(db, cs)), m.StudentClass.elective == cs.group_name)
    else:
        q = q.filter(m.StudentClass.class_id == cs.class_id, m.StudentClass.split_group == cs.group_name)
    return {r[0] for r in q}


def sync(db: Session, cs: m.ClassSubject) -> None:
    """class_subject_students eines Gruppen-/Wahlfachs genau auf die Mitglieder setzen."""
    if cs.group_name is None:
        return
    should = members(db, cs)
    current = {r[0] for r in db.query(m.ClassSubjectStudent.student_id).filter_by(class_subject_id=cs.id)}
    for sid in should - current:
        db.add(m.ClassSubjectStudent(class_subject_id=cs.id, student_id=sid))
    if current - should:
        (db.query(m.ClassSubjectStudent)
           .filter(m.ClassSubjectStudent.class_subject_id == cs.id,
                   m.ClassSubjectStudent.student_id.in_(current - should))
           .delete(synchronize_session=False))


def sync_class(db: Session, class_id: int) -> None:
    """Alle Gruppen-/Wahlfaecher nachziehen, an denen die Klasse beteiligt ist."""
    for cs in db.query(m.ClassSubject).filter(subjects_of_class(class_id), m.ClassSubject.group_name.isnot(None)):
        sync(db, cs)
