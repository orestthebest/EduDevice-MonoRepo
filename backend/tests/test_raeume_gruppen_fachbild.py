"""Tests V4.13-V4.15 (API 2.14): Fachbild, Raeume, Gruppen X/Y und Wahlfaecher.
Seit V4.19 laufen die Gruppen-Tests ueber die alten Endpunkte (Uebersetzung auf freie Gruppen).
Eigene Klassen 8G und 8H (gleiches Schuljahr) mit eigener Lehrkraft und SchuelerInnen.
Tokens werden direkt erzeugt (kein Login -> kein Rate-Limit)."""

import io
from datetime import date, timedelta

import pytest
from PIL import Image

from app import models as m
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password


def _tok(u):
    return {"Authorization": f"Bearer {create_access_token(u)}"}


def _png(size=(300, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (20, 120, 200)).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture(scope="module")
def w():
    """8G: g1, g2, g3   8H: h1, h2   Lehrkraefte t8 (macht die Faecher), t9 (fremd)."""
    with SessionLocal() as db:
        def user(name, role, first, last):
            u = m.User(first_name=first, last_name=last, username=name, role=role,
                       email=f"{name}@schule.at", password_hash=hash_password("geheim123"))
            db.add(u)
            return u
        t8, t9 = user("t8", "lehrkraft", "Theo", "Acht"), user("t9", "lehrkraft", "Tim", "Neun")
        studs = {n: user(n, "schueler", n.upper(), "Schueler") for n in ("g1", "g2", "g3", "h1", "h2")}
        db.flush()
        kg, kh = m.SchoolClass(school_year_id=1, name="8G"), m.SchoolClass(school_year_id=1, name="8H")
        db.add_all([kg, kh])
        db.flush()
        for n, s in studs.items():
            db.add(m.StudentClass(student_id=s.id, class_id=(kg if n.startswith("g") else kh).id))
        admin = db.query(m.User).filter_by(username="admin").one()
        db.commit()
        return {"t8": _tok(t8), "t9": _tok(t9), "admin": _tok(admin), "kg": kg.id, "kh": kh.id,
                "s": {n: s.id for n, s in studs.items()}, "stok": {n: _tok(s) for n, s in studs.items()}}


def _subject(client, w, name, group=None, class_ids=None, klasse="kg", teacher="t8"):
    return client.post("/subjects", headers=w[teacher],
                       json={"class_id": w[klasse], "name": name, "group": group, "class_ids": class_ids})


def _students(client, w, cs_id, teacher="t8"):
    return sorted(x["username"] for x in client.get(f"/subjects/{cs_id}/students", headers=w[teacher]).json())


# ---------------- Fachbild ----------------
def test_fachbild(client, w):
    cs = _subject(client, w, "Bildfach 8G").json()
    assert cs["image"] is None
    put = lambda h, data=None: client.put(f"/subjects/{cs['id']}/image", headers=h,
                                          files={"file": ("b.png", data or _png(), "image/png")})
    assert put(w["t9"]).status_code == 403                      # fremde Lehrkraft
    r = put(w["t8"])
    assert r.status_code == 200 and r.json()["image"].startswith(f"{cs['id']}-")
    first = r.json()["image"]
    img = client.get(f"/subjects/{cs['id']}/image", headers=w["stok"]["g1"])   # SchuelerIn im Fach
    assert img.status_code == 200 and img.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(img.content)).size == (256, 256)
    assert client.get(f"/subjects/{cs['id']}/image", headers=w["stok"]["h1"]).status_code == 404  # nicht im Fach
    r = put(w["admin"])                                          # Admin darf auch
    assert r.status_code == 200 and r.json()["image"] != first
    assert put(w["t8"], b"kein bild").status_code == 400
    assert put(w["t8"], b"x" * (2 * 1024 * 1024 + 1)).status_code == 413
    listed = [s for s in client.get("/subjects", headers=w["t8"]).json() if s["id"] == cs["id"]][0]
    assert listed["image"] == r.json()["image"]
    assert client.delete(f"/subjects/{cs['id']}/image", headers=w["t8"]).status_code == 204
    assert client.get(f"/subjects/{cs['id']}", headers=w["t8"]).json()["image"] is None
    assert client.get(f"/subjects/{cs['id']}/image", headers=w["t8"]).status_code == 404


# ---------------- Raeume ----------------
def test_raeume_verwalten(client, w):
    a = w["admin"]
    assert client.get("/rooms", headers=w["t8"]).status_code == 403
    for name in ("R10", "R2"):
        assert client.post("/rooms", headers=a, json={"name": name}).status_code == 201
    r = client.post("/rooms", headers=a, json={"name": " r2 ", "capacity": 30})
    assert r.status_code == 409 and r.json()["detail"] == "Room r2 already exists"
    assert client.post("/rooms", headers=a, json={"name": "R3", "capacity": 0}).status_code == 422
    names = [x["name"] for x in client.get("/rooms", headers=a).json()]
    assert names.index("R2") < names.index("R10")                # natuerlich sortiert
    rid = {x["name"]: x["id"] for x in client.get("/rooms", headers=a).json()}
    r = client.put(f"/rooms/{rid['R10']}", headers=a, json={"name": "R2"})
    assert r.status_code == 409
    r = client.put(f"/rooms/{rid['R10']}", headers=a, json={"name": "R11", "capacity": 24})
    assert r.status_code == 200 and r.json() == {"id": rid["R10"], "name": "R11", "capacity": 24}
    assert client.put("/rooms/99999", headers=a, json={"name": "X"}).status_code == 404
    assert client.delete(f"/rooms/{rid['R2']}", headers=a).status_code == 204


def test_raeume_im_stundenplan(client, w):
    a = w["admin"]
    room = client.post("/rooms", headers=a, json={"name": "LAB8", "capacity": 16}).json()
    other = client.post("/rooms", headers=a, json={"name": "LAB9"}).json()
    cs = _subject(client, w, "Raumfach 8G").json()
    block = lambda p1, p2, rid: client.post("/timetable", headers=a, json={
        "class_subject_id": cs["id"], "weekday": "Mi", "period_from": p1, "period_to": p2, "room_id": rid})
    assert block(1, 1, 99999).status_code == 422                 # Raum gibt es nicht
    rows = block(9, 10, room["id"]).json()
    assert rows[0]["room_id"] == room["id"] and rows[0]["room"] == "LAB8"

    avail = {x["name"]: x for x in client.get("/rooms/availability?weekday=Mi&period_from=10&period_to=11",
                                              headers=a).json()}
    assert avail["LAB8"]["taken_by"] == "8G" and avail["LAB9"]["taken_by"] is None
    assert avail["LAB8"]["capacity"] == 16
    ignore = ",".join(str(x["id"]) for x in rows)                # der Block, der gerade bearbeitet wird
    avail = {x["name"]: x for x in client.get(f"/rooms/availability?weekday=Mi&period_from=10&period_to=11"
                                              f"&ignore={ignore}", headers=a).json()}
    assert avail["LAB8"]["taken_by"] is None
    assert client.get("/rooms/availability?weekday=Mi&period_from=3&period_to=2", headers=a).status_code == 422

    # Raum belegt -> 409 auch fuer ein anderes Fach
    cs2 = _subject(client, w, "Raumfach 8H", klasse="kh", teacher="t9").json()   # andere Lehrkraft
    r = client.post("/timetable", headers=a, json={"class_subject_id": cs2["id"], "weekday": "Mi",
                                                    "period_from": 10, "period_to": 10, "room_id": room["id"]})
    assert r.status_code == 409 and r.json()["detail"] == "Room LAB8 is already used by class 8G in period 10"

    # Umbenennen -> sofort ueberall der neue Name
    client.put(f"/rooms/{room['id']}", headers=a, json={"name": "LAB8-neu", "capacity": 16})
    klasse = client.get(f"/timetable/class/{w['kg']}", headers=a).json()
    assert {x["room"] for x in klasse if x["class_subject_id"] == cs["id"]} == {"LAB8-neu"}

    # Raumbelegung der naechsten Woche (gleiche Form wie /timetable/week)
    next_week = date.today() + timedelta(days=7)
    wk = client.get(f"/rooms/{room['id']}/week?date={next_week}", headers=w["t9"]).json()
    assert {(x["subject"], x["period"], x["room"]) for x in wk["lessons"]} == {
        ("Raumfach 8G", 9, "LAB8-neu"), ("Raumfach 8G", 10, "LAB8-neu")}
    assert client.get(f"/rooms/{room['id']}/week?date={next_week}", headers=w["stok"]["g1"]).status_code == 403

    # Loeschen nur, wenn der Raum nicht mehr im Stundenplan steht
    r = client.delete(f"/rooms/{room['id']}", headers=a)
    assert r.status_code == 409 and r.json()["detail"] == "Room LAB8-neu is still used in the timetable"
    assert client.delete(f"/rooms/{other['id']}", headers=a).status_code == 204


# ---------------- Gruppen und Wahlfaecher ----------------
def _groups(client, w, klasse, assignments):
    return client.put(f"/classes/{w[klasse]}/groups", headers=w["admin"], json={"assignments": [
        {"student_id": w["s"][n], "group": g, "elective": e} for n, g, e in assignments]})


def test_gruppen_und_wahlfaecher(client, w):
    a = w["admin"]
    r = _groups(client, w, "kg", [("g1", "X", "MED"), ("g2", "Y", "NWTK"), ("g3", "X", None)])
    assert r.status_code == 200
    assert {x["student_id"]: (x["group"], x["elective"]) for x in r.json()} == {
        w["s"]["g1"]: ("X", "MED"), w["s"]["g2"]: ("Y", "NWTK"), w["s"]["g3"]: ("X", None)}
    assert _groups(client, w, "kh", [("h1", None, "MED"), ("h2", "Y", "SYT")]).status_code == 200
    assert _groups(client, w, "kg", [("h1", "X", None)]).status_code == 400          # nicht in 8G
    assert _groups(client, w, "kg", [("g1", "Z", None)]).status_code == 422
    assert client.get(f"/classes/{w['kg']}/groups", headers=w["t8"]).status_code == 403

    # Faecher fuer Gruppen: gleiches Fach fuer X und Y erlaubt, ganze Klasse doppelt nicht
    dx = _subject(client, w, "D 8G", "X").json()
    dy = _subject(client, w, "D 8G", "Y", teacher="t9").json()     # parallel, andere Lehrkraft
    assert dx["group"] == "X" and dx["class_names"] == ["8G"]
    assert _students(client, w, dx["id"]) == ["g1", "g3"] and _students(client, w, dy["id"], "t9") == ["g2"]
    assert _subject(client, w, "D 8G", "X").status_code == 409
    assert _subject(client, w, "AM 8G").status_code == 201
    assert _subject(client, w, "AM 8G").status_code == 409                          # NULL doppelt
    # V4.19: mehrere Klassen bei jedem Fach erlaubt - hier 409, weil 8G "AM 8G" schon hat
    assert _subject(client, w, "AM 8G", class_ids=[w["kg"], w["kh"]]).status_code == 409

    # Wahlfach ueber zwei Klassen
    med = _subject(client, w, "MEDT 8", "MED", [w["kh"]]).json()
    assert med["class_names"] == ["8G", "8H"] and med["group"] == "MED"
    assert _students(client, w, med["id"]) == ["g1", "h1"]
    assert _subject(client, w, "MEDT 8", "MED", klasse="kh").status_code == 409    # 8H hat es schon
    assert client.get(f"/subjects/{med['id']}/addable-students", headers=w["t8"]).json() == []
    r = client.delete(f"/subjects/{med['id']}/students/{w['s']['g1']}", headers=w["t8"])
    assert r.status_code == 400                                  # Liste kommt aus der Zuordnung

    # Zuordnung aendern -> Schuelerlisten werden nachgezogen
    _groups(client, w, "kg", [("g1", "Y", None), ("g2", "Y", "MED")])
    assert _students(client, w, dx["id"]) == ["g3"]
    assert _students(client, w, dy["id"], "t9") == ["g1", "g2"]
    assert _students(client, w, med["id"]) == ["g2", "h1"]

    # Stundenplan: Wahlfach erscheint auch bei 8H, mit Gruppe
    for cs_id, p in ((dx["id"], 7), (dy["id"], 7), (med["id"], 8)):
        assert client.post("/timetable", headers=a, json={"class_subject_id": cs_id, "weekday": "Fr",
                                                           "period_from": p, "period_to": p}).status_code == 201
    kh = client.get(f"/timetable/class/{w['kh']}", headers=a).json()
    assert [(x["subject"], x["group"]) for x in kh if x["weekday"] == "Fr"] == [("MEDT 8", "MED")]
    kg = client.get(f"/timetable/class/{w['kg']}", headers=a).json()
    assert sorted((x["subject"], x["group"]) for x in kg if x["weekday"] == "Fr") == [
        ("D 8G", "X"), ("D 8G", "Y"), ("MEDT 8", "MED")]
    next_week = date.today() + timedelta(days=7)
    wk = client.get(f"/timetable/week?user_id={w['s']['h1']}&date={next_week}", headers=w["stok"]["h1"]).json()
    assert [(x["subject"], x["group"]) for x in wk["lessons"]] == [("MEDT 8", "MED")]
    wk = client.get(f"/timetable/week?user_id={w['s']['g3']}&date={next_week}", headers=w["stok"]["g3"]).json()
    assert [(x["subject"], x["group"]) for x in wk["lessons"] if x["period"] in (7, 8)] == [("D 8G", "X")]

    # SubjectOut in der Liste: Gruppe + alle Klassen
    listed = {s["id"]: s for s in client.get("/subjects", headers=a).json()}
    assert listed[med["id"]]["class_names"] == ["8G", "8H"] and listed[dy["id"]]["group"] == "Y"

    # SchuelerIn aus 8H entfernen -> auch aus dem Wahlfach
    assert client.delete(f"/classes/{w['kh']}/students/{w['s']['h1']}", headers=a).status_code == 200
    assert _students(client, w, med["id"]) == ["g2"]
