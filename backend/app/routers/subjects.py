"""
Faecher (ersetzt frontend/src/lib/server/subjects.js).
"Fach" in der WebApp = ein Eintrag in class_subjects (Klasse + Fach + Lehrkraft).
"""

import re
import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models as m
from app.core.config import SUBJECT_IMAGE_DIR, SUBJECT_IMAGE_MAX_BYTES
from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.schemas import StudentIdIn, StudentOut, SubjectCreateIn, SubjectOut, SubjectPatchIn
from app.routers.users import make_avatar
from app.services.access import (filter_subjects_for_user, own_subject_or_403, student_out,
                                 subject_for_user_or_404, subject_query, teacher_or_admin_or_403,
                                 to_subject_out)
from app.services import groups as grp
from app.services.files import delete_stored_file

router = APIRouter(prefix="/subjects", tags=["Faecher"])
IMAGE_NAME = re.compile(r"^\d+-\d+\.webp$")          # nur Namen, die die API selbst erzeugt


def image_path(filename: str) -> Path:
    return SUBJECT_IMAGE_DIR / Path(filename).name      # .name: niemand kommt aus dem Ordner heraus


def delete_image_file(filename: str | None) -> None:
    if filename:
        try:
            image_path(filename).unlink()
        except FileNotFoundError:
            pass


@router.get("", response_model=list[SubjectOut])
def list_subjects(db: Session = Depends(get_db), current: m.User = Depends(get_current_user)):
    rows = filter_subjects_for_user(subject_query(db), current).order_by(m.SchoolClass.name, m.Subject.name).all()
    names = grp.class_names_map(db, [r[0].id for r in rows])
    return [to_subject_out(r, names.get(r[0].id)) for r in rows]


@router.get("/names", response_model=list[str])
def subject_names(db: Session = Depends(get_db), current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    """Alle Fachnamen im Katalog (Vorschlaege beim Tippen)."""
    return [r[0] for r in db.query(m.Subject.name).order_by(m.Subject.name)]


@router.post("", response_model=SubjectOut, status_code=201)
def create_subject(data: SubjectCreateIn, db: Session = Depends(get_db),
                   current: m.User = Depends(require_roles("lehrkraft"))):
    """1. Fachname suchen/anlegen  2. class_subjects anlegen  3. SchuelerInnen eintragen.
    V4.19: class_ids = alle beteiligten Klassen (class_id ist immer dabei), bei jedem Fach erlaubt.
    group_id = null -> alle SchuelerInnen dieser Klassen, sonst nur die Mitglieder der Gruppe.
    Das alte Feld "group" (Gruppenname) wird noch verstanden, bis die WebApp umgestellt ist."""
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Bitte einen Fachnamen eingeben")
    klasse = db.get(m.SchoolClass, data.class_id)
    if klasse is None:
        raise HTTPException(status_code=400, detail="Diese Klasse existiert nicht")
    class_ids = sorted(set(data.class_ids or []) | {data.class_id})
    others = db.query(m.SchoolClass).filter(m.SchoolClass.id.in_(class_ids)).all()
    if len(others) != len(class_ids) or any(c.school_year_id != klasse.school_year_id for c in others):
        raise HTTPException(status_code=400, detail="Eine der Klassen existiert nicht (oder anderes Schuljahr)")
    group = None
    if data.group_id is not None:
        group = db.get(m.StudentGroup, data.group_id)
    elif data.group is not None:
        group = grp.group_by_name(db, data.group)
    if (data.group_id is not None or data.group is not None) and group is None:
        raise HTTPException(status_code=400, detail="Diese Gruppe existiert nicht")
    group_id = group.id if group else None
    target = f' fuer {group.name}' if group else ''
    duplicate = HTTPException(status_code=409, detail=f'Diese Klasse hat das Fach "{name}"{target} schon')
    try:
        subject = db.query(m.Subject).filter(m.Subject.name == name).first()
        if subject is None:
            subject = m.Subject(name=name)
            db.add(subject)
            db.flush()
        # gleiches Fach + gleiche Gruppe in einer der Klassen schon da? (NULL = ganze Klasse, prueft die API,
        # weil ein UNIQUE-Schluessel in MySQL NULL nie als doppelt sieht)
        same = (db.query(m.ClassSubject)
                .filter(m.ClassSubject.subject_id == subject.id,
                        m.ClassSubject.group_id.is_(None) if group_id is None
                        else m.ClassSubject.group_id == group_id).all())
        if any(set(grp.class_ids_of(db, x)) & set(class_ids) for x in same):
            raise duplicate
        cs = m.ClassSubject(class_id=data.class_id, subject_id=subject.id, teacher_id=current.id,
                            group_id=group_id)
        db.add(cs)
        db.flush()
        for cid in class_ids:
            db.add(m.ClassSubjectClass(class_subject_id=cs.id, class_id=cid))
        db.flush()
        for sid in grp.members(db, cs):
            db.add(m.ClassSubjectStudent(class_subject_id=cs.id, student_id=sid))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise duplicate
    except HTTPException:
        db.rollback()
        raise
    return subject_for_user_or_404(db, cs.id, current)


@router.get("/{cs_id}", response_model=SubjectOut)
def get_subject(cs_id: int, db: Session = Depends(get_db), current: m.User = Depends(get_current_user)):
    return subject_for_user_or_404(db, cs_id, current)


@router.patch("/{cs_id}", response_model=SubjectOut)
def patch_subject(cs_id: int, data: SubjectPatchIn, db: Session = Depends(get_db),
                  current: m.User = Depends(require_roles("admin"))):
    """V4.18: Farbe im Stundenplan setzen ({"color": "#7c3aed"}) oder entfernen ({"color": null}).
    Nur mitgeschickte Felder werden geaendert. 422 bei ungueltiger Farbe."""
    cs = db.get(m.ClassSubject, cs_id)
    if cs is None:
        raise HTTPException(status_code=404, detail="Fach nicht gefunden")
    if "color" in data.model_fields_set:
        cs.color = data.color.lower() if data.color else None
    db.commit()
    return subject_for_user_or_404(db, cs_id, current)


@router.delete("/{cs_id}")
def delete_subject(cs_id: int, db: Session = Depends(get_db),
                   current: m.User = Depends(require_roles("lehrkraft"))):
    """Nur wenn keine Noten, Quizzes, Hausaufgaben oder Stundenplan dranhaengen.
    Materialien (+ Dateien) und SchuelerInnenliste werden mitgeloescht."""
    own_subject_or_403(db, cs_id, current)
    used = sum(db.query(func.count(model.id)).filter(model.class_subject_id == cs_id).scalar()
               for model in (m.Grade, m.Quiz, m.TimetableEntry, m.Homework))
    if used > 0:
        raise HTTPException(status_code=409,
                            detail="Dieses Fach hat schon Noten, Quizzes, Hausaufgaben oder einen Stundenplan")
    stored = [r[0] for r in db.query(m.Material.stored_name).filter(m.Material.class_subject_id == cs_id)]
    image = db.get(m.ClassSubject, cs_id).image
    try:
        db.query(m.Material).filter(m.Material.class_subject_id == cs_id).delete()
        db.query(m.ClassSubjectStudent).filter(m.ClassSubjectStudent.class_subject_id == cs_id).delete()
        db.query(m.ClassSubjectClass).filter(m.ClassSubjectClass.class_subject_id == cs_id).delete()
        db.query(m.ClassSubject).filter(m.ClassSubject.id == cs_id).delete()
        db.commit()
    except IntegrityError:   # z. B. period_grades haengen dran (kein CASCADE)
        db.rollback()
        raise HTTPException(status_code=409, detail="Fach wird noch verwendet und kann nicht geloescht werden")
    for name in stored:
        delete_stored_file(name)
    delete_image_file(image)
    return {"status": "geloescht", "id": cs_id, "deleted_files": len(stored)}


# ---------------- SchuelerInnen eines Fachs (nur Lehrkraft des Fachs) ----------------
def addable_students(db: Session, cs: m.ClassSubject) -> list[m.User]:
    """Nur SchuelerInnen aus den Klassen des Fachs, die noch nicht eingetragen sind.
    V4.19: bei Faechern mit Gruppe niemand - die Liste ergibt sich aus den Gruppenmitgliedern."""
    if cs.group_id is not None:
        return []
    already = select(m.ClassSubjectStudent.student_id).where(m.ClassSubjectStudent.class_subject_id == cs.id)
    return (db.query(m.User).join(m.StudentClass, m.StudentClass.student_id == m.User.id)
            .filter(m.StudentClass.class_id.in_(grp.class_ids_of(db, cs)), m.User.role == "schueler",
                    m.User.id.not_in(already))
            .order_by(m.User.last_name, m.User.first_name).all())


@router.get("/{cs_id}/students", response_model=list[StudentOut])
def subject_students(cs_id: int, db: Session = Depends(get_db),
                     current: m.User = Depends(require_roles("lehrkraft"))):
    own_subject_or_403(db, cs_id, current)
    users = (db.query(m.User).join(m.ClassSubjectStudent, m.ClassSubjectStudent.student_id == m.User.id)
             .filter(m.ClassSubjectStudent.class_subject_id == cs_id)
             .order_by(m.User.last_name, m.User.first_name).all())
    result = []
    for u in users:
        names = [r[0] for r in db.query(m.SchoolClass.name)
                 .join(m.StudentClass, m.StudentClass.class_id == m.SchoolClass.id)
                 .filter(m.StudentClass.student_id == u.id)]
        result.append(student_out(u, ", ".join(names) or None))
    return result


@router.get("/{cs_id}/addable-students", response_model=list[StudentOut])
def subject_addable(cs_id: int, db: Session = Depends(get_db),
                    current: m.User = Depends(require_roles("lehrkraft"))):
    cs = own_subject_or_403(db, cs_id, current)
    return [student_out(u) for u in addable_students(db, cs)]


@router.post("/{cs_id}/students", status_code=201)
def subject_add_student(cs_id: int, data: StudentIdIn, db: Session = Depends(get_db),
                        current: m.User = Depends(require_roles("lehrkraft"))):
    cs = own_subject_or_403(db, cs_id, current)
    if data.student_id not in {u.id for u in addable_students(db, cs)}:
        raise HTTPException(status_code=400, detail="SchuelerIn nicht gefunden oder schon eingetragen")
    db.add(m.ClassSubjectStudent(class_subject_id=cs_id, student_id=data.student_id))
    db.commit()
    return {"status": "hinzugefuegt", "class_subject_id": cs_id, "student_id": data.student_id}


@router.delete("/{cs_id}/students/{student_id}")
def subject_remove_student(cs_id: int, student_id: int, db: Session = Depends(get_db),
                           current: m.User = Depends(require_roles("lehrkraft"))):
    cs = own_subject_or_403(db, cs_id, current)
    if cs.group_id is not None:
        raise HTTPException(status_code=400,
                            detail="Bei Faechern mit Gruppe aendert der Admin die Mitglieder der Gruppe")
    db.query(m.ClassSubjectStudent).filter_by(class_subject_id=cs_id, student_id=student_id).delete()
    db.commit()
    return {"status": "entfernt", "class_subject_id": cs_id, "student_id": student_id}


# ---------------- Fachbild (V4.13) ----------------
@router.put("/{cs_id}/image", response_model=SubjectOut)
def upload_image(cs_id: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                 current: m.User = Depends(get_current_user)):
    """Fachbild hochladen (Lehrkraft des Fachs oder Admin): JPG/PNG/WebP, max. 2 MB -> 256x256 WebP.
    Der Dateiname enthaelt einen Zeitstempel, so laedt der Browser ein neues Bild sofort."""
    cs = teacher_or_admin_or_403(db, cs_id, current)
    data = file.file.read(SUBJECT_IMAGE_MAX_BYTES + 1)
    if len(data) > SUBJECT_IMAGE_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Bild ist zu gross (max. 2 MB)")
    if not data:
        raise HTTPException(status_code=400, detail="Bitte ein Bild auswaehlen")
    img = make_avatar(data)                              # gleiche Pruefung wie beim Profilbild

    filename = f"{cs.id}-{time.time_ns() // 1_000_000}.webp"
    SUBJECT_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    img.save(image_path(filename), "WEBP", quality=85)
    old = cs.image
    cs.image = filename
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_image_file(filename)
        raise
    delete_image_file(old)
    return subject_for_user_or_404(db, cs_id, current)


@router.delete("/{cs_id}/image", status_code=204)
def delete_image(cs_id: int, db: Session = Depends(get_db), current: m.User = Depends(get_current_user)):
    """Fachbild entfernen (auch wenn keins da ist -> 204)."""
    cs = teacher_or_admin_or_403(db, cs_id, current)
    old = cs.image
    cs.image = None
    db.commit()
    delete_image_file(old)
    return Response(status_code=204)


@router.get("/{cs_id}/image")
def get_image(cs_id: int, db: Session = Depends(get_db), current: m.User = Depends(get_current_user)):
    """Fachbild fuer alle, die das Fach sehen duerfen (sonst 404)."""
    subject = subject_for_user_or_404(db, cs_id, current)
    if not subject.image or not IMAGE_NAME.match(subject.image) or not image_path(subject.image).is_file():
        raise HTTPException(status_code=404, detail="Bild nicht gefunden")
    return FileResponse(image_path(subject.image), media_type="image/webp")
