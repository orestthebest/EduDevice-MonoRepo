"""Gruppen (V4.19): der Admin legt Gruppen an und bestimmt die Mitglieder, die Lehrkraft waehlt beim Fach eine.

GET    /groups                 alle Gruppen mit Anzahl Mitglieder (admin, lehrkraft)
POST   /groups                 {name} -> 201, 409 Name doppelt (admin)
PATCH  /groups/{id}            {name} umbenennen (admin)
DELETE /groups/{id}            204, 409 wenn noch Faecher die Gruppe benutzen (admin)
GET    /groups/{id}/members    Mitglieder mit Klasse (admin)
PUT    /groups/{id}/members    {student_ids} Mitglieder genau so setzen, Faecher werden nachgezogen (admin)

Die Tabelle heisst student_groups, weil GROUPS in MySQL 8 ein reserviertes Wort ist.
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models as m
from app.core.database import get_db
from app.core.security import require_roles
from app.schemas import StudentGroupIn, StudentGroupMemberOut, StudentGroupMembersIn, StudentGroupOut
from app.services import groups as grp

router = APIRouter(prefix="/groups", tags=["Gruppen"])


def group_or_404(db: Session, group_id: int) -> m.StudentGroup:
    g = db.get(m.StudentGroup, group_id)
    if g is None:
        raise HTTPException(status_code=404, detail="Gruppe nicht gefunden")
    return g


def group_out(db: Session, g: m.StudentGroup) -> StudentGroupOut:
    count = db.query(func.count()).select_from(m.StudentGroupMember).filter_by(group_id=g.id).scalar()
    return StudentGroupOut(id=g.id, name=g.name, member_count=count or 0)


def clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise HTTPException(status_code=422, detail="Bitte einen Namen eingeben")
    return name


def name_taken(db: Session, name: str, except_id: int | None = None) -> bool:
    q = db.query(m.StudentGroup).filter(func.lower(m.StudentGroup.name) == name.lower())
    if except_id is not None:
        q = q.filter(m.StudentGroup.id != except_id)
    return q.first() is not None


@router.get("", response_model=list[StudentGroupOut])
def list_groups(db: Session = Depends(get_db), current: m.User = Depends(require_roles("admin", "lehrkraft"))):
    counts = dict(db.query(m.StudentGroupMember.group_id, func.count())
                  .group_by(m.StudentGroupMember.group_id))
    return [StudentGroupOut(id=g.id, name=g.name, member_count=counts.get(g.id, 0))
            for g in db.query(m.StudentGroup).order_by(m.StudentGroup.name)]


@router.post("", response_model=StudentGroupOut, status_code=201)
def create_group(data: StudentGroupIn, db: Session = Depends(get_db),
                 current: m.User = Depends(require_roles("admin"))):
    name = clean_name(data.name)
    if name_taken(db, name):
        raise HTTPException(status_code=409, detail=f'Die Gruppe "{name}" gibt es schon')
    g = m.StudentGroup(name=name)
    db.add(g)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f'Die Gruppe "{name}" gibt es schon')
    return group_out(db, g)


@router.patch("/{group_id}", response_model=StudentGroupOut)
def rename_group(group_id: int, data: StudentGroupIn, db: Session = Depends(get_db),
                 current: m.User = Depends(require_roles("admin"))):
    g = group_or_404(db, group_id)
    name = clean_name(data.name)
    if name_taken(db, name, except_id=g.id):
        raise HTTPException(status_code=409, detail=f'Die Gruppe "{name}" gibt es schon')
    g.name = name
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f'Die Gruppe "{name}" gibt es schon')
    return group_out(db, g)


@router.delete("/{group_id}", status_code=204)
def delete_group(group_id: int, db: Session = Depends(get_db),
                 current: m.User = Depends(require_roles("admin"))):
    """Nur wenn kein Fach die Gruppe benutzt (sonst 409). Die Mitgliedschaften werden mitgeloescht."""
    g = group_or_404(db, group_id)
    used = db.query(func.count(m.ClassSubject.id)).filter(m.ClassSubject.group_id == g.id).scalar()
    if used:
        raise HTTPException(status_code=409, detail=f"Die Gruppe wird noch von {used} Fach/Faechern benutzt")
    db.query(m.StudentGroupMember).filter_by(group_id=g.id).delete(synchronize_session=False)
    db.delete(g)
    db.commit()
    return Response(status_code=204)


def members_out(db: Session, group_id: int) -> list[StudentGroupMemberOut]:
    users = (db.query(m.User).join(m.StudentGroupMember, m.StudentGroupMember.student_id == m.User.id)
             .filter(m.StudentGroupMember.group_id == group_id)
             .order_by(m.User.last_name, m.User.first_name).all())
    classes: dict[int, list[str]] = {}
    if users:
        for sid, cname in (db.query(m.StudentClass.student_id, m.SchoolClass.name)
                           .join(m.SchoolClass, m.SchoolClass.id == m.StudentClass.class_id)
                           .filter(m.StudentClass.student_id.in_([u.id for u in users]))
                           .order_by(m.SchoolClass.name)):
            classes.setdefault(sid, []).append(cname)
    return [StudentGroupMemberOut(student_id=u.id, first_name=u.first_name, last_name=u.last_name,
                                  class_name=", ".join(classes.get(u.id, [])) or None) for u in users]


@router.get("/{group_id}/members", response_model=list[StudentGroupMemberOut])
def get_members(group_id: int, db: Session = Depends(get_db), current: m.User = Depends(require_roles("admin"))):
    group_or_404(db, group_id)
    return members_out(db, group_id)


@router.put("/{group_id}/members", response_model=list[StudentGroupMemberOut])
def set_members(group_id: int, data: StudentGroupMembersIn, db: Session = Depends(get_db),
                current: m.User = Depends(require_roles("admin"))):
    """Setzt die Mitglieder genau auf student_ids (nicht genannte fliegen raus) und zieht danach alle
    Faecher mit dieser Gruppe nach. 400, wenn eine ID keine SchuelerIn ist."""
    group_or_404(db, group_id)
    wanted = set(data.student_ids)
    if wanted:
        students = {r[0] for r in db.query(m.User.id).filter(m.User.id.in_(wanted), m.User.role == "schueler")}
        unknown = sorted(wanted - students)
        if unknown:
            raise HTTPException(status_code=400, detail=f"{unknown[0]} ist keine SchuelerIn")
    try:
        grp.set_members(db, group_id, wanted)
        db.flush()
        grp.sync_group(db, group_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return members_out(db, group_id)
