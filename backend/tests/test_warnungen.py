"""Warnungen fuer Lehrkraefte (GET /alerts, POST /alerts/{id}/seen).
Eigene Klasse 7K: Klassenvorstand kv, Fachlehrkraft ft, SchuelerIn s. Die Warnungen
schreibt sonst der naechtliche Lauf - hier direkt in die Tabelle."""

import pytest

from app import models as m
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password


def _tok(u):
    return {"Authorization": f"Bearer {create_access_token(u)}"}


@pytest.fixture(scope="module")
def w():
    with SessionLocal() as db:
        def user(name, role):
            u = m.User(first_name=name, last_name="Test", username=name, role=role,
                       email=f"{name}@schule.at", password_hash=hash_password("geheim123"))
            db.add(u)
            return u
        kv, ft, s = user("al_kv", "lehrkraft"), user("al_ft", "lehrkraft"), user("al_s", "schueler")
        db.flush()
        k = m.SchoolClass(school_year_id=1, name="7K", class_teacher_id=kv.id)
        subject = m.Subject(name="Physik 7K")
        db.add_all([k, subject])
        db.flush()
        cs = m.ClassSubject(class_id=k.id, subject_id=subject.id, teacher_id=ft.id)
        db.add_all([cs, m.StudentClass(student_id=s.id, class_id=k.id)])
        db.flush()
        db.add(m.ClassSubjectStudent(class_subject_id=cs.id, student_id=s.id))
        absent = m.Alert(student_id=s.id, class_subject_id=cs.id, type="attendance_20", severity="warning",
                         message="Missed 21 %", params={"rate": 21.0})
        risk = m.Alert(student_id=s.id, class_subject_id=cs.id, type="fail_risk", severity="critical",
                       message="Fail probability 74 %", params={"reason": "probability", "probability": 0.74})
        db.add_all([absent, risk])
        db.commit()
        return {"kv": _tok(kv), "ft": _tok(ft), "s": _tok(s), "cs": cs.id, "absent": absent.id, "risk": risk.id}


def _mine(client, headers, w):
    return [a for a in client.get("/alerts", headers=headers).json() if a["class_subject_id"] == w["cs"]]


def test_wer_welche_warnungen_sieht(client, teacher, w):
    subject_teacher = _mine(client, w["ft"], w)
    assert [a["type"] for a in subject_teacher] == ["fail_risk", "attendance_20"]   # schwerste zuerst
    assert subject_teacher[0]["params"]["probability"] == 0.74
    assert subject_teacher[0]["student_name"] == "al_s Test" and subject_teacher[0]["as"] == "subject_teacher"
    class_teacher = _mine(client, w["kv"], w)
    assert [(a["type"], a["as"]) for a in class_teacher] == [("attendance_20", "class_teacher")]
    assert _mine(client, teacher, w) == []                                          # fremde Lehrkraft


def test_nicht_fuer_schueler(client, w):
    assert client.get("/alerts", headers=w["s"]).status_code == 403


def test_gesehen(client, w):
    assert client.post(f"/alerts/{w['risk']}/seen", headers=w["kv"]).status_code == 404   # sieht er nicht
    assert client.post(f"/alerts/{w['absent']}/seen", headers=w["kv"]).status_code == 204
    seen = {a["type"]: a["seen"] for a in _mine(client, w["ft"], w)}
    assert seen == {"fail_risk": False, "attendance_20": True}                      # gilt fuer alle
    assert [a["type"] for a in _mine(client, w["ft"], w)] == ["fail_risk", "attendance_20"]   # offene zuerst


def test_offene_warnungen_in_der_uebersicht(client, w):
    o = client.get(f"/statistics/class-subject/{w['cs']}", headers=w["ft"])
    assert o.status_code == 200, o.text
    [row] = o.json()["students"]
    assert row["alerts"] == [{"type": "fail_risk", "severity": "critical"}]   # die gesehene nicht mehr