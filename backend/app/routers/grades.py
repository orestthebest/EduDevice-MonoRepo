"""Noten (Ziel-M-4): GET /grades/{student_id}, POST /grades, POST /grades/batch,
PATCH /grades/{id}, DELETE /grades/{id}

Aendern und Loeschen wird immer in grade_changes festgehalten. SchuelerInnen sehen
eine Aenderung nur, wenn der alte Wert schon laenger als CHANGE_GRACE stand - ein
Tippfehler, der gleich korrigiert wird, taucht bei ihnen nicht auf."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models as m
from app.core.database import get_db
from app.core.security import get_current_user, require_roles, role_of
from app.schemas import GradeBatchIn, GradeIn, GradeOut, GradeUpdate, check_grade_value
from app.services import groups as grp
from app.services.access import check_teaches, get_class_subject_or_404

router = APIRouter(prefix="/grades", tags=["Noten"])

CHANGE_GRACE = timedelta(hours=1)   # so lange darf eine Note "frisch" korrigiert werden


def _check_takes_subject(db: Session, student_id: int, cs: m.ClassSubject) -> None:
    """Darf diese Person in diesem Fach eine Note bekommen? Eingetragen im Fach
    (class_subject_students) reicht immer - bei Gruppen und Wahlfaechern (V4.15) auch
    aus einer anderen Klasse. Bei Faechern fuer die ganze Klasse reicht wie bisher die Klasse."""
    enrolled = (db.query(m.ClassSubjectStudent)
                .filter(m.ClassSubjectStudent.class_subject_id == cs.id,
                        m.ClassSubjectStudent.student_id == student_id).first())
    if enrolled is not None:
        return
    if cs.group_id is None:
        in_class = (db.query(m.StudentClass)
                    .filter(m.StudentClass.student_id == student_id,
                            m.StudentClass.class_id.in_(grp.class_ids_of(db, cs))).first())
        if in_class is None:
            raise HTTPException(status_code=400, detail="SchuelerIn ist nicht in dieser Klasse")
        return
    raise HTTPException(status_code=400, detail="SchuelerIn ist in diesem Fach nicht eingetragen")


@router.get("/{student_id}", response_model=list[GradeOut])
def get_grades(student_id: int, db: Session = Depends(get_db), current: m.User = Depends(get_current_user)):
    query = db.query(m.Grade).filter(m.Grade.student_id == student_id)
    role = role_of(current)
    if role == "schueler" and current.id != student_id:
        raise HTTPException(status_code=403, detail="Nur eigene Noten einsehbar")
    if role == "lehrkraft":   # nur Noten aus eigenen Faechern
        query = query.join(m.ClassSubject, m.Grade.class_subject_id == m.ClassSubject.id) \
                     .filter(m.ClassSubject.teacher_id == current.id)
    return query.order_by(m.Grade.date).all()


@router.post("", response_model=GradeOut, status_code=201)
def add_grade(grade: GradeIn, db: Session = Depends(get_db),
              current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    cs = get_class_subject_or_404(db, grade.class_subject_id)
    check_teaches(current, cs)
    _check_takes_subject(db, grade.student_id, cs)
    new = m.Grade(student_id=grade.student_id, class_subject_id=grade.class_subject_id,
                  category=grade.category, value=grade.value, weight=grade.weight,
                  date=grade.date or date.today(), homework_id=grade.homework_id)
    db.add(new)
    db.commit()
    db.refresh(new)
    return new


@router.post("/batch", response_model=list[GradeOut], status_code=201)
def add_grades(batch: GradeBatchIn, db: Session = Depends(get_db),
               current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    """Eine Pruefung fuer mehrere SchuelerInnen auf einmal - alle oder keine."""
    cs = get_class_subject_or_404(db, batch.class_subject_id)
    check_teaches(current, cs)
    for e in batch.entries:
        _check_takes_subject(db, e.student_id, cs)
    day = batch.date or date.today()
    new = [m.Grade(student_id=e.student_id, class_subject_id=cs.id, category=batch.category,
                   value=e.value, weight=batch.weight, date=day) for e in batch.entries]
    db.add_all(new)
    db.commit()
    for g in new:
        db.refresh(g)
    return new


def _own_grade_or_404(db: Session, grade_id: int, user: m.User) -> m.Grade:
    grade = db.get(m.Grade, grade_id)
    if grade is None:
        raise HTTPException(status_code=404, detail="Note nicht gefunden")
    check_teaches(user, get_class_subject_or_404(db, grade.class_subject_id))
    return grade


def _log_change(db: Session, grade: m.Grade, action: str, user: m.User, new: dict | None = None) -> None:
    """Haelt die Aenderung fest. Fuer SchuelerInnen sichtbar nur, wenn der alte Wert
    schon laenger als CHANGE_GRACE stand (seit dem Eintragen oder der letzten Aenderung)."""
    now = db.execute(select(func.now())).scalar()
    last_change = (db.query(func.max(m.GradeChange.changed_at))
                   .filter(m.GradeChange.grade_id == grade.id).scalar())
    standing_since = max((t for t in (grade.created_at, last_change) if t is not None), default=None)
    shown = standing_since is None or now - standing_since > CHANGE_GRACE
    new = new or {}
    db.add(m.GradeChange(
        grade_id=grade.id, student_id=grade.student_id, class_subject_id=grade.class_subject_id,
        action=action, old_category=grade.category, old_value=grade.value, old_weight=grade.weight,
        old_date=grade.date, new_category=new.get("category"), new_value=new.get("value"),
        new_weight=new.get("weight"), new_date=new.get("date"), changed_by=user.id, changed_at=now,
        shown_to_student=shown))


@router.patch("/{grade_id}", response_model=GradeOut)
def update_grade(grade_id: int, change: GradeUpdate, db: Session = Depends(get_db),
                 current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    grade = _own_grade_or_404(db, grade_id, current)
    before = {"category": grade.category, "value": float(grade.value),
              "weight": float(grade.weight), "date": grade.date}
    after = {**before, **change.model_dump(exclude_none=True)}
    try:
        check_grade_value(after["category"], after["value"])
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if after == before:                      # nichts geaendert: auch nichts festhalten
        return grade
    _log_change(db, grade, "updated", current, after)
    grade.category, grade.value, grade.weight, grade.date = (
        after["category"], after["value"], after["weight"], after["date"])
    db.commit()
    db.refresh(grade)
    return grade


@router.delete("/{grade_id}", status_code=204)
def delete_grade(grade_id: int, db: Session = Depends(get_db),
                 current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    grade = _own_grade_or_404(db, grade_id, current)
    _log_change(db, grade, "deleted", current)
    db.delete(grade)
    db.commit()
    return Response(status_code=204)