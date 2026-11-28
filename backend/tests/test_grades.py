"""Noten eintragen, aendern, loeschen (Lehrer-Ansicht Schritt 2).
Seed: tschueler (id 3) in Klasse 4A, alehrer unterrichtet Mathe 4A (class_subject 1)."""

from datetime import timedelta

from sqlalchemy import update

from app import models as m
from app.core.database import SessionLocal

NOTE = {"student_id": 3, "class_subject_id": 1, "category": "oral", "value": 8}


def _new_grade(client, teacher, **extra):
    r = client.post("/grades", json={**NOTE, **extra}, headers=teacher)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _changes(grade_id):
    db = SessionLocal()
    try:
        return db.query(m.GradeChange).filter(m.GradeChange.grade_id == grade_id).order_by(m.GradeChange.id).all()
    finally:
        db.close()


def _make_old(grade_id, hours=2):
    """Als waere die Note schon vor ein paar Stunden eingetragen worden."""
    db = SessionLocal()
    try:
        g = db.get(m.Grade, grade_id)
        db.execute(update(m.Grade).where(m.Grade.id == grade_id)
                   .values(created_at=g.created_at - timedelta(hours=hours)))
        db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------- Regeln fuer den Wert

def test_halbe_schritte_und_ganze_bei_schularbeit_und_projekt(client, teacher):
    assert client.post("/grades", json={**NOTE, "value": 7.5}, headers=teacher).status_code == 201
    assert client.post("/grades", json={**NOTE, "value": 7.3}, headers=teacher).status_code == 422
    sa = {**NOTE, "category": "schularbeit"}
    assert client.post("/grades", json={**sa, "value": 7.5}, headers=teacher).status_code == 422
    assert client.post("/grades", json={**sa, "value": 7}, headers=teacher).status_code == 201
    pr = {**NOTE, "category": "project"}
    assert client.post("/grades", json={**pr, "value": 9.5}, headers=teacher).status_code == 422


# ---------------------------------------------------------------- ganze Klasse auf einmal

def test_klassenliste_alle_oder_keine(client, teacher):
    batch = {"class_subject_id": 1, "category": "schularbeit", "weight": 2, "date": "2026-11-20",
             "entries": [{"student_id": 3, "value": 6}]}
    r = client.post("/grades/batch", json=batch, headers=teacher)
    assert r.status_code == 201, r.text
    assert [(g["value"], g["weight"], g["date"]) for g in r.json()] == [(6, 2, "2026-11-20")]

    before = len(client.get("/grades/3", headers=teacher).json())
    wrong = {**batch, "entries": [{"student_id": 3, "value": 7}, {"student_id": 1, "value": 7}]}
    assert client.post("/grades/batch", json=wrong, headers=teacher).status_code == 400   # admin ist in keiner Klasse
    assert len(client.get("/grades/3", headers=teacher).json()) == before                # auch die 7 nicht gespeichert
    twice = {**batch, "entries": [{"student_id": 3, "value": 7}, {"student_id": 3, "value": 8}]}
    assert client.post("/grades/batch", json=twice, headers=teacher).status_code == 422
    half = {**batch, "entries": [{"student_id": 3, "value": 6.5}]}
    assert client.post("/grades/batch", json=half, headers=teacher).status_code == 422


def test_klassenliste_nicht_fuer_schueler(client, student):
    batch = {"class_subject_id": 1, "category": "oral", "entries": [{"student_id": 3, "value": 9}]}
    assert client.post("/grades/batch", json=batch, headers=student).status_code == 403


# ---------------------------------------------------------------- aendern und loeschen

def test_tippfehler_gleich_korrigiert_sieht_der_schueler_nicht(client, teacher):
    gid = _new_grade(client, teacher)
    r = client.patch(f"/grades/{gid}", json={"value": 9}, headers=teacher)
    assert r.status_code == 200 and r.json()["value"] == 9
    [c] = _changes(gid)
    assert c.action == "updated" and float(c.old_value) == 8 and float(c.new_value) == 9
    assert c.shown_to_student is False                    # trotzdem festgehalten


def test_aenderung_an_einer_alten_note_sieht_der_schueler(client, teacher):
    gid = _new_grade(client, teacher)
    _make_old(gid)
    assert client.patch(f"/grades/{gid}", json={"value": 6.5}, headers=teacher).status_code == 200
    # gleich danach nochmal korrigiert: der Wert 6.5 stand nur kurz -> nicht sichtbar
    assert client.patch(f"/grades/{gid}", json={"value": 7}, headers=teacher).status_code == 200
    first, second = _changes(gid)
    assert first.shown_to_student is True and second.shown_to_student is False


def test_loeschen_wird_festgehalten(client, teacher):
    gid = _new_grade(client, teacher)
    _new_grade(client, teacher)        # nicht die hoechste id loeschen: SQLite wuerde sie neu vergeben
    _make_old(gid)
    assert client.delete(f"/grades/{gid}", headers=teacher).status_code == 204
    assert gid not in [g["id"] for g in client.get("/grades/3", headers=teacher).json()]
    [c] = _changes(gid)
    assert c.action == "deleted" and c.shown_to_student is True and c.new_value is None
    assert client.delete(f"/grades/{gid}", headers=teacher).status_code == 404


def test_aendern_mit_regeln_und_ohne_leere_aenderung(client, teacher):
    gid = _new_grade(client, teacher, category="schularbeit", value=7)
    assert client.patch(f"/grades/{gid}", json={"value": 7.5}, headers=teacher).status_code == 422
    assert client.patch(f"/grades/{gid}", json={"value": 7}, headers=teacher).status_code == 200
    assert _changes(gid) == []                            # nichts geaendert -> nichts festgehalten


def test_schueler_darf_nicht_aendern_oder_loeschen(client, teacher, student):
    gid = _new_grade(client, teacher)
    assert client.patch(f"/grades/{gid}", json={"value": 10}, headers=student).status_code == 403
    assert client.delete(f"/grades/{gid}", headers=student).status_code == 403


# ---------------------------------------------------------------- was SchuelerInnen davon sehen

def test_schueler_sieht_nur_aenderungen_an_noten_die_schon_standen(client, teacher, student):
    old = _new_grade(client, teacher, category="presentation", value=4.5)
    _make_old(old)
    client.patch(f"/grades/{old}", json={"value": 9.5}, headers=teacher)
    client.patch(f"/grades/{old}", json={"value": 10}, headers=teacher)       # gleich nachkorrigiert
    fresh = _new_grade(client, teacher, category="presentation", value=5.5)
    client.delete(f"/grades/{fresh}", headers=teacher)                       # Tippfehler, sofort weg

    seen = [c for c in client.get("/statistics/student/3", headers=student).json()["changes"]
            if c["category"] == "presentation"]
    assert [(c["action"], c["old_value"], c["new_value"]) for c in seen] == [("updated", 4.5, 10)]
    assert seen[0]["subject_name"] and seen[0]["shown_to_student"] is True    # 10 = Wert jetzt

    for_teacher = [c for c in client.get("/statistics/student/3", headers=teacher).json()["changes"]
                   if c["category"] == "presentation"]
    assert {(c["action"], c["shown_to_student"]) for c in for_teacher} == {
        ("updated", True), ("updated", False), ("deleted", False)}