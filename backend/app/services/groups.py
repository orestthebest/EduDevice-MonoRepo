"""
Gruppen (V4.19, vorher fix X/Y + Wahlfaecher seit V4.15).

- Der Admin legt Gruppen frei an (student_groups) und bestimmt die Mitglieder (student_group_members).
  Eine Gruppe kann SchuelerInnen aus allen Klassen haben (z. B. "X" fuer die ganze Schule oder "MED").
- Ein Fach (class_subjects) hat eine oder mehrere beteiligte Klassen (class_subject_classes, die
  Hauptklasse class_subjects.class_id zaehlt immer dazu) und optional eine Gruppe (group_id).
- Wer ist im Fach? SchuelerInnen aus allen beteiligten Klassen - und wenn eine Gruppe gesetzt ist,
  nur die Mitglieder dieser Gruppe.
    Mathe 4A ganze Klasse -> Klasse 4A, keine Gruppe
    D fuer X              -> Klasse 4A + Gruppe "X"
    MED                   -> Klassen 5A + 5B + Gruppe "MED"
- Faecher mit Gruppe werden automatisch nachgezogen (sync), wenn sich Mitglieder oder Klassen aendern.
  Faecher fuer die ganzen Klassen nicht: dort kann die Lehrkraft selbst SchuelerInnen hinzufuegen/entfernen.
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import models as m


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


def group_names_map(db: Session, group_ids) -> dict[int, str]:
    ids = {g for g in group_ids if g is not None}
    if not ids:
        return {}
    return dict(db.query(m.StudentGroup.id, m.StudentGroup.name).filter(m.StudentGroup.id.in_(ids)))


def group_by_name(db: Session, name: str) -> m.StudentGroup | None:
    return db.query(m.StudentGroup).filter(m.StudentGroup.name == name).first()


def subjects_of_class(class_id: int):
    """SQL-Bedingung: Fach gehoert zur Klasse (Hauptklasse oder beteiligt)."""
    involved = select(m.ClassSubjectClass.class_subject_id).where(m.ClassSubjectClass.class_id == class_id)
    return or_(m.ClassSubject.class_id == class_id, m.ClassSubject.id.in_(involved))


def members(db: Session, cs: m.ClassSubject) -> set[int]:
    """SchuelerInnen, die in dieses Fach gehoeren: alle beteiligten Klassen, mit Gruppe nur deren Mitglieder."""
    q = (db.query(m.StudentClass.student_id)
         .join(m.User, m.User.id == m.StudentClass.student_id)
         .filter(m.User.role == "schueler", m.StudentClass.class_id.in_(class_ids_of(db, cs))))
    if cs.group_id is not None:
        in_group = select(m.StudentGroupMember.student_id).where(m.StudentGroupMember.group_id == cs.group_id)
        q = q.filter(m.StudentClass.student_id.in_(in_group))
    return {r[0] for r in q}


def sync(db: Session, cs: m.ClassSubject) -> None:
    """class_subject_students eines Fachs mit Gruppe genau auf die Mitglieder setzen."""
    if cs.group_id is None:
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
    """Alle Faecher mit Gruppe nachziehen, an denen die Klasse beteiligt ist."""
    for cs in db.query(m.ClassSubject).filter(subjects_of_class(class_id), m.ClassSubject.group_id.isnot(None)):
        sync(db, cs)


def sync_group(db: Session, group_id: int) -> None:
    """Alle Faecher nachziehen, die diese Gruppe benutzen."""
    for cs in db.query(m.ClassSubject).filter(m.ClassSubject.group_id == group_id):
        sync(db, cs)


def set_members(db: Session, group_id: int, student_ids: set[int]) -> None:
    """Mitglieder einer Gruppe genau auf student_ids setzen (ohne commit, ohne sync)."""
    current = {r[0] for r in db.query(m.StudentGroupMember.student_id).filter_by(group_id=group_id)}
    for sid in student_ids - current:
        db.add(m.StudentGroupMember(group_id=group_id, student_id=sid))
    if current - student_ids:
        (db.query(m.StudentGroupMember)
           .filter(m.StudentGroupMember.group_id == group_id,
                   m.StudentGroupMember.student_id.in_(current - student_ids))
           .delete(synchronize_session=False))
