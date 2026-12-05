"""Tests V4.18 (Farbe pro Fach) und V4.19 (freie Gruppen), API 2.16.
Eigene Klassen 9A und 9B mit eigener Lehrkraft und SchuelerInnen, Tokens direkt erzeugt."""

from datetime import date, timedelta

import pytest

from app import models as m
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password


def _tok(u):
    return {"Authorization": f"Bearer {create_access_token(u)}"}


@pytest.fixture(scope="module")
def w():
    """9A: a1, a2, a3   9B: b1, b2   Lehrkraefte l1 (macht die Faecher), l2."""
    with SessionLocal() as db:
        def user(name, role):
            u = m.User(first_name=name.upper(), last_name="Neun", username=name, role=role,
                       email=f"{name}@schule.at", password_hash=hash_password("geheim123"))
            db.add(u)
            return u
        l1, l2 = user("l1", "lehrkraft"), user("l2", "lehrkraft")
        studs = {n: user(n, "schueler") for n in ("a1", "a2", "a3", "b1", "b2")}
        db.flush()
        ka, kb = m.SchoolClass(school_year_id=1, name="9A"), m.SchoolClass(school_year_id=1, name="9B")
        db.add_all([ka, kb])
        db.flush()
        for n, s in studs.items():
            db.add(m.StudentClass(student_id=s.id, class_id=(ka if n.startswith("a") else kb).id))
        admin = db.query(m.User).filter_by(username="admin").one()
        db.commit()
        return {"l1": _tok(l1), "l2": _tok(l2), "admin": _tok(admin), "ka": ka.id, "kb": kb.id,
                "s": {n: s.id for n, s in studs.items()}, "stok": {n: _tok(s) for n, s in studs.items()}}


def _subject(client, w, name, group_id=None, class_ids=None, klasse="ka", teacher="l1"):
    return client.post("/subjects", headers=w[teacher],
                       json={"class_id": w[klasse], "name": name, "group_id": group_id, "class_ids": class_ids})


def _students(client, w, cs_id, teacher="l1"):
    return sorted(x["username"] for x in client.get(f"/subjects/{cs_id}/students", headers=w[teacher]).json())


def _members(client, w, gid, names):
    return client.put(f"/groups/{gid}/members", headers=w["admin"],
                      json={"student_ids": [w["s"][n] for n in names]})


# ---------------- V4.18 Farbe ----------------
def test_farbe_pro_fach(client, w):
    a = w["admin"]
    cs = _subject(client, w, "Farbfach 9A").json()
    assert cs["color"] is None

    r = client.patch(f"/subjects/{cs['id']}", headers=a, json={"color": "#7C3AED"})
    assert r.status_code == 200 and r.json()["color"] == "#7c3aed"            # klein gespeichert
    for bad in ("7c3aed", "#7c3ae", "#7c3aedd", "#zzzzzz", "red"):
        assert client.patch(f"/subjects/{cs['id']}", headers=a, json={"color": bad}).status_code == 422
    assert client.patch(f"/subjects/{cs['id']}", headers=w["l1"], json={"color": "#000000"}).status_code == 403
    assert client.patch("/subjects/999999", headers=a, json={"color": "#000000"}).status_code == 404
    # ohne "color" im Body bleibt die Farbe
    assert client.patch(f"/subjects/{cs['id']}", headers=a, json={}).json()["color"] == "#7c3aed"

    # Farbe in allen Stundenplan-Zeilen
    assert client.post("/timetable", headers=a, json={"class_subject_id": cs["id"], "weekday": "Mo",
                                                       "period_from": 9, "period_to": 9}).status_code == 201
    row = [x for x in client.get(f"/timetable/class/{w['ka']}", headers=a).json() if x["subject"] == "Farbfach 9A"]
    assert row[0]["color"] == "#7c3aed"
    own = client.get(f"/timetable/{w['s']['a1']}", headers=w["stok"]["a1"]).json()
    assert [x["color"] for x in own if x["subject"] == "Farbfach 9A"] == ["#7c3aed"]
    wk = client.get(f"/timetable/week?user_id={w['s']['a1']}&date={date.today() + timedelta(days=7)}",
                    headers=w["stok"]["a1"]).json()
    assert {x["color"] for x in wk["lessons"] if x["subject"] == "Farbfach 9A"} == {"#7c3aed"}
    assert client.get(f"/subjects/{cs['id']}", headers=w["l1"]).json()["color"] == "#7c3aed"

    # Farbe wieder entfernen
    assert client.patch(f"/subjects/{cs['id']}", headers=a, json={"color": None}).json()["color"] is None


# ---------------- V4.19 Gruppen verwalten ----------------
def test_gruppen_verwalten(client, w):
    a = w["admin"]
    r = client.post("/groups", headers=a, json={"name": "  Robotik  "})
    assert r.status_code == 201 and r.json()["name"] == "Robotik" and r.json()["member_count"] == 0
    gid = r.json()["id"]
    assert client.post("/groups", headers=a, json={"name": "robotik"}).status_code == 409   # gross/klein egal
    assert client.post("/groups", headers=a, json={"name": "   "}).status_code == 422
    assert client.post("/groups", headers=w["l1"], json={"name": "Chor"}).status_code == 403

    assert _members(client, w, gid, ["a1", "b1"]).status_code == 200
    assert _members(client, w, gid, ["a1"]).json()[0]["class_name"] == "9A"                 # b1 wieder raus
    bad = client.put(f"/groups/{gid}/members", headers=a, json={"student_ids": [w["s"]["a1"], 999999]})
    assert bad.status_code == 400
    assert client.get(f"/groups/{gid}/members", headers=w["l1"]).status_code == 403

    listed = {g["name"]: g for g in client.get("/groups", headers=w["l1"]).json()}     # Lehrkraft darf lesen
    assert listed["Robotik"]["member_count"] == 1
    assert client.get("/groups", headers=w["stok"]["a1"]).status_code == 403

    r = client.patch(f"/groups/{gid}", headers=a, json={"name": "Robotik AG"})
    assert r.status_code == 200 and r.json()["name"] == "Robotik AG"
    other = client.post("/groups", headers=a, json={"name": "Chor"}).json()
    assert client.patch(f"/groups/{other['id']}", headers=a, json={"name": "robotik ag"}).status_code == 409
    assert client.delete(f"/groups/{other['id']}", headers=a).status_code == 204
    assert client.delete(f"/groups/{other['id']}", headers=a).status_code == 404


# ---------------- V4.19 Regel: Klassen + Gruppe ----------------
def test_faecher_mit_gruppen(client, w):
    a = w["admin"]
    gx = client.post("/groups", headers=a, json={"name": "X9"}).json()["id"]
    med = client.post("/groups", headers=a, json={"name": "MED9"}).json()["id"]
    _members(client, w, gx, ["a1", "a3", "b1"])          # X fuer die ganze Schule
    _members(client, w, med, ["a2", "b2"])

    # ganze Klasse
    ma = _subject(client, w, "M 9A").json()
    assert ma["group_id"] is None and _students(client, w, ma["id"]) == ["a1", "a2", "a3"]
    # Klasse 9A + Gruppe X -> nur a1, a3 (b1 ist in X, aber nicht in 9A)
    dx = _subject(client, w, "D 9A", gx).json()
    assert dx["group_id"] == gx and dx["group_name"] == "X9" and dx["group"] == "X9"
    assert _students(client, w, dx["id"]) == ["a1", "a3"]
    # MED fuer 9A + 9B
    md = _subject(client, w, "MEDT 9", med, [w["kb"]]).json()
    assert md["class_names"] == ["9A", "9B"] and _students(client, w, md["id"]) == ["a2", "b2"]
    # mehrere Klassen auch ohne Gruppe (V4.19 neu)
    both = _subject(client, w, "Sport 9", None, [w["kb"]]).json()
    assert _students(client, w, both["id"]) == ["a1", "a2", "a3", "b1", "b2"]

    # doppelt: gleiche Gruppe in einer beteiligten Klasse / ganze Klasse doppelt
    assert _subject(client, w, "D 9A", gx).status_code == 409
    assert _subject(client, w, "MEDT 9", med, klasse="kb").status_code == 409
    assert _subject(client, w, "M 9A").status_code == 409
    assert _subject(client, w, "Sport 9", klasse="kb").status_code == 409
    assert _subject(client, w, "D 9A", 999999).status_code == 400
    assert client.post("/subjects", headers=w["l1"], json={"class_id": w["ka"], "name": "Y", "group_id": gx,
                                                            "group": "X9"}).status_code == 422
    # altes Feld "group" mit Namen geht noch
    old = client.post("/subjects", headers=w["l1"], json={"class_id": w["ka"], "name": "E 9A", "group": "X9"})
    assert old.status_code == 201 and old.json()["group_id"] == gx

    # Mitglieder aendern -> alle Faecher mit der Gruppe werden nachgezogen
    _members(client, w, gx, ["a2", "b1"])
    assert _students(client, w, dx["id"]) == ["a2"]
    assert _students(client, w, old.json()["id"]) == ["a2"]
    assert _students(client, w, ma["id"]) == ["a1", "a2", "a3"]          # ganze Klasse bleibt

    # Faecher mit Gruppe: Lehrkraft kann nicht selbst eintragen/austragen
    assert client.get(f"/subjects/{dx['id']}/addable-students", headers=w["l1"]).json() == []
    assert client.delete(f"/subjects/{dx['id']}/students/{w['s']['a2']}", headers=w["l1"]).status_code == 400

    # Gruppe in Benutzung -> nicht loeschbar
    assert client.delete(f"/groups/{gx}", headers=a).status_code == 409

    # Stundenplan-Zeilen mit group_id + group_name
    assert client.post("/timetable", headers=a, json={"class_subject_id": md["id"], "weekday": "Di",
                                                       "period_from": 9, "period_to": 9}).status_code == 201
    kb = client.get(f"/timetable/class/{w['kb']}", headers=a).json()
    assert [(x["subject"], x["group_id"], x["group_name"]) for x in kb if x["weekday"] == "Di"] == [
        ("MEDT 9", med, "MED9")]
    wk = client.get(f"/timetable/week?user_id={w['s']['b2']}&date={date.today() + timedelta(days=7)}",
                    headers=w["stok"]["b2"]).json()
    assert {(x["subject"], x["group_name"]) for x in wk["lessons"]} == {("MEDT 9", "MED9")}

    # Note nur fuer eingetragene SchuelerInnen; ganze Faecher ueber mehrere Klassen: jede Klasse geht
    g = client.post("/grades", headers=w["l1"], json={"student_id": w["s"]["b1"], "class_subject_id": both["id"],
                                                       "value": 8, "category": "oral", "date": str(date.today())})
    assert g.status_code in (200, 201), g.text


def test_neue_schuelerin_in_klasse_kommt_in_gruppenfach(client, w):
    """Wer in die Klasse kommt und schon in der Gruppe ist, landet automatisch im Gruppenfach."""
    a = w["admin"]
    gid = client.post("/groups", headers=a, json={"name": "Chor9"}).json()["id"]
    with SessionLocal() as db:
        u = m.User(first_name="Neu", last_name="Neun", username="a4", role="schueler",
                   email="a4@schule.at", password_hash=hash_password("geheim123"))
        db.add(u)
        db.commit()
        new_id = u.id
    assert client.put(f"/groups/{gid}/members", headers=a, json={"student_ids": [new_id]}).status_code == 200
    chor = _subject(client, w, "Chor 9A", gid).json()
    assert _students(client, w, chor["id"]) == []                                   # noch nicht in 9A
    r = client.post(f"/classes/{w['ka']}/students", headers=a, json={"student_id": new_id})
    assert r.status_code == 201, r.text
    assert _students(client, w, chor["id"]) == ["a4"]
