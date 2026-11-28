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


# ---------------------------------------------------------------- Gruppen und Wahlfaecher (V4.15)

def test_noten_im_wahlfach_auch_fuer_die_andere_klasse(client):
    """Wahlfach MED fuer 9G und 9H: beide Klassen bekommen Noten, wer MED nicht hat nicht.
    Gruppe X: nur wer in X ist."""
    from app.core.security import create_access_token, hash_password

    with SessionLocal() as db:
        def user(name, role):
            u = m.User(first_name=name, last_name="Test", username=name, role=role,
                       email=f"{name}@schule.at", password_hash=hash_password("geheim123"))
            db.add(u)
            return u
        teacher = user("ge_t", "lehrkraft")
        g1, g2, h1, h2 = (user(n, "schueler") for n in ("ge_g1", "ge_g2", "ge_h1", "ge_h2"))
        db.flush()
        kg, kh = m.SchoolClass(school_year_id=1, name="9G"), m.SchoolClass(school_year_id=1, name="9H")
        db.add_all([kg, kh])
        db.flush()
        for s, k in ((g1, kg), (g2, kg), (h1, kh), (h2, kh)):
            db.add(m.StudentClass(student_id=s.id, class_id=k.id))
        admin = db.query(m.User).filter_by(username="admin").one()
        db.commit()
        ids = {"g1": g1.id, "g2": g2.id, "h1": h1.id, "h2": h2.id, "kg": kg.id, "kh": kh.id}
        t_head = {"Authorization": f"Bearer {create_access_token(teacher)}"}
        a_head = {"Authorization": f"Bearer {create_access_token(admin)}"}

    def groups(klasse, rows):
        r = client.put(f"/classes/{ids[klasse]}/groups", headers=a_head, json={"assignments": [
            {"student_id": ids[n], "group": g, "elective": e} for n, g, e in rows]})
        assert r.status_code == 200, r.text
    groups("kg", [("g1", "X", "MED"), ("g2", "Y", None)])
    groups("kh", [("h1", "X", "MED"), ("h2", "Y", "SYT")])

    med = client.post("/subjects", headers=t_head, json={"class_id": ids["kg"], "name": "MEDT 9",
                                                         "group": "MED", "class_ids": [ids["kh"]]}).json()
    dx = client.post("/subjects", headers=t_head, json={"class_id": ids["kg"], "name": "D 9G", "group": "X"}).json()

    def batch(cs, *names):
        return client.post("/grades/batch", headers=t_head, json={
            "class_subject_id": cs["id"], "category": "oral",
            "entries": [{"student_id": ids[n], "value": 8} for n in names]}).status_code

    assert batch(med, "g1", "h1") == 201          # h1 ist aus 9H - im Wahlfach trotzdem erlaubt
    assert batch(med, "h2") == 400                # h2 hat SYT, nicht MED
    assert batch(dx, "g1") == 201
    assert batch(dx, "g2") == 400                 # g2 ist in Gruppe Y