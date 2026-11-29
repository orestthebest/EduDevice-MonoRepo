"""Warnungen fuer Lehrkraefte (Lehrer-Ansicht Schritt 3): GET /alerts, POST /alerts/{id}/seen

Die Warnungen schreibt der naechtliche Lauf (dsp/src/score_job.py), jede nur einmal.
Wer sie sieht:
  - die Lehrkraft des Fachs: alle Arten
  - der Klassenvorstand der Klasse der SchuelerIn: nur die Fehlzeiten (20 %, 30 %, Tendenz)
  - Admins: alle
"Gesehen" gibt es nur einmal pro Warnung (eine Spalte acknowledged_at): markiert sie
eine Person als gesehen, ist sie es fuer alle, die sie sehen."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app import models as m
from app.core.database import get_db
from app.core.security import require_roles, role_of

router = APIRouter(prefix="/alerts", tags=["Warnungen"])

ATTENDANCE_TYPES = ("attendance_20", "attendance_30", "attendance_trend")
SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}
SEEN_DAYS = 14          # gesehene Warnungen bleiben so lange in der Liste (blass)
MAX_ALERTS = 100


def _visible(db: Session, user: m.User):
    """Alle Warnungen, die diese Person sehen darf - mit Fach, Klasse und Name."""
    q = (db.query(m.Alert, m.Subject.name, m.SchoolClass.name, m.ClassSubject.teacher_id,
                  m.User.first_name, m.User.last_name)
         .join(m.ClassSubject, m.ClassSubject.id == m.Alert.class_subject_id)
         .join(m.Subject, m.Subject.id == m.ClassSubject.subject_id)
         .join(m.SchoolClass, m.SchoolClass.id == m.ClassSubject.class_id)
         .join(m.User, m.User.id == m.Alert.student_id))
    if role_of(user) == "admin":
        return q
    my_class_students = (select(m.StudentClass.student_id)
                         .join(m.SchoolClass, m.SchoolClass.id == m.StudentClass.class_id)
                         .where(m.SchoolClass.class_teacher_id == user.id))
    return q.filter(or_(m.ClassSubject.teacher_id == user.id,
                        and_(m.Alert.type.in_(ATTENDANCE_TYPES), m.Alert.student_id.in_(my_class_students))))


@router.get("")
def list_alerts(db: Session = Depends(get_db), current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    """Offene Warnungen und die der letzten SEEN_DAYS Tage, die schon gesehen wurden.
    Offene zuerst, dann nach Schwere, dann neueste zuerst."""
    now = db.execute(select(func.now())).scalar()
    rows = (_visible(db, current)
            .filter(or_(m.Alert.acknowledged_at.is_(None),
                        m.Alert.acknowledged_at >= now - timedelta(days=SEEN_DAYS)))
            .order_by(m.Alert.created_at.desc(), m.Alert.id.desc())
            .limit(MAX_ALERTS).all())
    out = []
    for a, subject_name, class_name, teacher_id, first, last in rows:
        out.append({
            "id": a.id,
            "type": a.type,
            "severity": a.severity,
            "message": a.message,
            "params": a.params,
            "created_at": a.created_at.isoformat(),
            "seen": a.acknowledged_at is not None,
            "student_id": a.student_id,
            "student_name": f"{first} {last}",
            "class_subject_id": a.class_subject_id,
            "subject_name": subject_name,
            "class_name": class_name,
            # warum diese Person sie sieht: als Fachlehrkraft oder als Klassenvorstand
            "as": "subject_teacher" if teacher_id == current.id else
                  "class_teacher" if role_of(current) == "lehrkraft" else "admin",
        })
    out.sort(key=lambda x: (x["seen"], SEVERITY_ORDER.get(x["severity"], 3)))   # stabil: neueste bleiben vorn
    return out


@router.post("/{alert_id}/seen", status_code=204)
def mark_seen(alert_id: int, db: Session = Depends(get_db),
              current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    row = _visible(db, current).filter(m.Alert.id == alert_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Warnung nicht gefunden")
    alert = row[0]
    if alert.acknowledged_at is None:
        alert.acknowledged_at = db.execute(select(func.now())).scalar()
        db.commit()
    return Response(status_code=204)