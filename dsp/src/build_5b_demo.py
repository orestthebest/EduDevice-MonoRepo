"""
build_5b_demo.py - builds the real 5B timetable through the REST API (for the 14.12 demo).

Run on your PC with the school VPN on (same API as the frontend):
    cd dsp/src
    python build_5b_demo.py

Reads dsp/data/demo_5ab/teachers.csv, subjects.csv, timetable.csv (only the 5B rows) and:
  1. creates the teacher accounts (username = abbreviation, e.g. "opp"), one password for all
  2. puts orest.bashi (MED), jorik.kuci (SYT), gridi.bushati (NWTK) into class 5B and their group
  3. creates the rooms and the subjects of 5B (logged in as the teacher, like the app requires)
  4. sets the subject colors and enters the timetable
Already existing accounts, rooms, subjects and lessons are reused, never deleted. Safe to run again.
Two teachers for one subject in Untis -> the one with more periods (like seed_demo_5ab.py).
"""

from __future__ import annotations

import csv
import getpass
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data" / "demo_5ab"
FRONTEND_ENV = HERE.parent.parent / "frontend" / ".env"
CLASS = "5B"
DEMO_DOMAIN = "demo.edudevice.local"   # no real mail goes out
STUDENTS = [  # username, first name, last name, group
    ("orest.bashi", "Orest", "Bashi", "MED"),
    ("jorik.kuci", "Jorik", "Kuci", "SYT"),
    ("gridi.bushati", "Gridi", "Bushati", "NWTK"),
]
GROUP_ALIASES = {"N": "NWTK", "S": "SYT", "W": "MED"}
LOGIN_PAUSE = 7   # the API allows 10 logins per minute


# --- small API helper -------------------------------------------------------------

def api_url() -> str:
    if len(sys.argv) > 1:
        return sys.argv[1].rstrip("/")
    if FRONTEND_ENV.exists():
        for line in FRONTEND_ENV.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("API_URL="):
                return line.split("=", 1)[1].strip().strip('"').strip("'").rstrip("/")
    sys.exit("No API_URL found in frontend/.env - start it like: python build_5b_demo.py http://<server>:8000")


BASE = api_url()


def call(method: str, path: str, token: str | None = None, body=None, form=None):
    headers = {}
    data = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    elif form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            text = res.read().decode()
            return res.status, (json.loads(text) if text else None)
    except urllib.error.HTTPError as e:
        text = e.read().decode()
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, {"detail": text}
    except urllib.error.URLError as e:
        sys.exit(f"API not reachable at {BASE} ({e.reason}) - is the VPN on?")


def detail(res) -> str:
    d = res.get("detail") if isinstance(res, dict) else res
    return d if isinstance(d, str) else json.dumps(d)


def login(username: str, password: str) -> str | None:
    status, res = call("POST", "/auth/login", form={"username": username, "password": password})
    if status == 429:
        print("  login limit reached, waiting 60 s ...")
        time.sleep(60)
        return login(username, password)
    return res["access_token"] if status == 200 else None


# --- reading the CSV files --------------------------------------------------------

def read_csv(name: str) -> list[dict]:
    path = DATA / name
    if not path.exists():
        sys.exit(f"missing file: {path}")
    text = path.read_text(encoding="utf-8-sig")
    sep = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    return [{k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            for r in csv.DictReader(text.splitlines(), delimiter=sep) if any(r.values())]


def subjects_of_class():
    """Blocks of consecutive periods per subject+group of 5B, and one teacher per subject+group."""
    rows = [r for r in read_csv("timetable.csv") if r["class"].upper() == CLASS]
    periods = defaultdict(lambda: defaultdict(set))   # (subject, group) -> teacher -> {(day, period)}
    rooms = {}                                         # (subject, group, day, period) -> room
    for r in rows:
        key = (r["subject"].upper(), GROUP_ALIASES.get(r["group"].upper(), r["group"].upper()))
        periods[key][r["teacher"].upper()].add((r["weekday"], int(r["period"])))
        rooms[key + (r["weekday"], int(r["period"]))] = r["room"]
    subjects = {}
    for key, by_teacher in periods.items():
        counts = {t: len(p) for t, p in by_teacher.items()}
        teacher = max(counts, key=counts.get)          # tie: first in the CSV
        if len(counts) > 1:
            print(f"  note: {key[0]} {key[1] or 'whole class'} has {counts} in Untis -> all periods to {teacher}")
        slots = sorted(set().union(*by_teacher.values()), key=lambda s: ("Mo Di Mi Do Fr".split().index(s[0]), s[1]))
        blocks = []   # (day, from, to, room) - consecutive periods in the same room
        for day, p in slots:
            room = rooms[key + (day, p)]
            if blocks and blocks[-1][0] == day and blocks[-1][2] == p - 1 and blocks[-1][3] == room:
                blocks[-1] = (day, blocks[-1][1], p, room)
            else:
                blocks.append((day, p, p, room))
        subjects[key] = {"teacher": teacher, "blocks": blocks}
    return subjects


# --- main -------------------------------------------------------------------------

def main() -> None:
    print(f"API: {BASE}")
    teachers_csv = {r["abbreviation"].upper(): r for r in read_csv("teachers.csv")}
    colors = {r["abbreviation"].upper(): r.get("color", "").lower() or None for r in read_csv("subjects.csv")}
    names = {r["abbreviation"].upper(): r.get("full_name") or r["abbreviation"] for r in read_csv("subjects.csv")}
    plan = subjects_of_class()

    admin_user = input("admin username: ").strip()
    admin = login(admin_user, getpass.getpass("admin password: "))
    if not admin:
        sys.exit("admin login failed")
    teacher_pw = getpass.getpass("password for ALL new teacher + student accounts (min. 8): ")
    if len(teacher_pw) < 8 or teacher_pw != getpass.getpass("again: "):
        sys.exit("too short or not the same")

    # 1. class 5B
    _, classes = call("GET", "/classes", admin)
    cls = next((c for c in classes if c["name"].upper() == CLASS), None)
    if not cls:
        sys.exit(f"class {CLASS} not found")
    cid = cls["id"]

    # 2. teacher accounts
    print("\nTeachers")
    _, existing = call("GET", "/users?role=lehrkraft", admin)
    by_username = {u["username"].lower(): u for u in existing}
    by_name = {(u["first_name"].lower(), u["last_name"].lower()): u for u in existing}
    teacher_user = {}   # abbreviation -> username
    for abbr in sorted({s["teacher"] for s in plan.values()}):
        t = teachers_csv.get(abbr, {"first_name": "", "last_name": abbr})
        first, last = t.get("first_name") or abbr, t.get("last_name") or abbr
        found = by_username.get(abbr.lower()) or by_name.get((first.lower(), last.lower()))
        if found:
            teacher_user[abbr] = found["username"]
            print(f"  {abbr}: exists as '{found['username']}'")
            continue
        status, res = call("POST", "/users", admin, {
            "first_name": first, "last_name": last, "username": abbr.lower(),
            "email": f"{abbr.lower()}@{DEMO_DOMAIN}", "password": teacher_pw, "role": "lehrkraft"})
        if status == 201:
            teacher_user[abbr] = abbr.lower()
            print(f"  {abbr}: created ({first} {last})")
        else:
            print(f"  {abbr}: NOT created - {detail(res)}")

    # 3. our three students: account, class 5B, group
    print("\nStudents")
    _, all_students = call("GET", "/users?role=schueler", admin)
    st_by_username = {u["username"].lower(): u for u in all_students}
    _, in_class = call("GET", f"/classes/{cid}/students", admin)
    in_class_ids = {s["id"] for s in in_class}
    _, groups = call("GET", "/groups", admin)
    group_id = {g["name"].upper(): g["id"] for g in groups}
    for username, first, last, group in STUDENTS:
        u = st_by_username.get(username)
        if not u:
            status, res = call("POST", "/users", admin, {
                "first_name": first, "last_name": last, "username": username,
                "email": f"{username}@{DEMO_DOMAIN}", "password": teacher_pw, "role": "schueler"})
            if status != 201:
                print(f"  {username}: NOT created - {detail(res)}")
                continue
            u = res
            print(f"  {username}: created")
        if u["id"] not in in_class_ids:
            status, res = call("POST", f"/classes/{cid}/students", admin, {"student_id": u["id"]})
            print(f"  {username}: added to {CLASS}" if status < 300 else f"  {username}: NOT added to {CLASS} - {detail(res)}")
        if group not in group_id:
            status, res = call("POST", "/groups", admin, {"name": group})
            if status != 201:
                print(f"  group {group}: NOT created - {detail(res)}")
                continue
            group_id[group] = res["id"]
            print(f"  group {group}: created")
        _, members = call("GET", f"/groups/{group_id[group]}/members", admin)
        ids = {m_["student_id"] for m_ in members}
        if u["id"] not in ids:
            status, res = call("PUT", f"/groups/{group_id[group]}/members", admin,
                               {"student_ids": sorted(ids | {u["id"]})})
            print(f"  {username}: in group {group}" if status < 300 else f"  {username}: NOT in group {group} - {detail(res)}")
        else:
            print(f"  {username}: already in group {group}")

    # 4. rooms
    print("\nRooms")
    _, rooms = call("GET", "/rooms", admin)
    room_id = {r["name"].upper(): r["id"] for r in rooms}
    for room in sorted({b[3] for s in plan.values() for b in s["blocks"] if b[3]}):
        if room.upper() in room_id:
            continue
        status, res = call("POST", "/rooms", admin, {"name": room})
        if status == 201:
            room_id[room.upper()] = res["id"]
            print(f"  {room}: created")
        else:
            print(f"  {room}: NOT created - {detail(res)}")

    # 5. subjects (as the teacher) + colors
    print("\nSubjects")
    _, all_subjects = call("GET", "/subjects", admin)
    class_subjects = [s for s in all_subjects if s["class_name"] == CLASS or CLASS in (s.get("class_names") or [])]
    teacher_tokens = {}
    cs_id = {}
    for (subj, group), info in sorted(plan.items()):
        label = f"{subj}{' · ' + group if group else ''}"
        gid = group_id.get(group) if group else None
        if group and gid is None:
            print(f"  {label}: group {group} missing - skipped")
            continue
        uname = teacher_user.get(info["teacher"])
        # reuse: same name + group, or same teacher + group (e.g. "Deutsch" by Pannagger = D)
        match = next((s for s in class_subjects if s["subject_name"].upper() == names[subj].upper()
                      and (s.get("group_id") or None) == gid), None)
        if not match and uname:
            t = teachers_csv.get(info["teacher"], {})
            match = next((s for s in class_subjects if (s.get("group_id") or None) == gid
                          and s["teacher_name"].lower().endswith((t.get("last_name") or "#").lower())
                          and s["subject_name"].upper().startswith(subj[0])), None)
        if match:
            cs_id[(subj, group)] = match["id"]
            print(f"  {label}: exists as '{match['subject_name']}'")
        elif not uname:
            print(f"  {label}: teacher {info['teacher']} has no account - skipped")
            continue
        else:
            if uname not in teacher_tokens:
                time.sleep(LOGIN_PAUSE)
                tok = login(uname, teacher_pw)
                if not tok:
                    pw = getpass.getpass(f"  password of existing teacher '{uname}' (Enter = skip): ")
                    tok = login(uname, pw) if pw else None
                teacher_tokens[uname] = tok
            tok = teacher_tokens[uname]
            if not tok:
                print(f"  {label}: can't log in as {uname} - skipped")
                continue
            status, res = call("POST", "/subjects", tok, {"class_id": cid, "name": names[subj], "group_id": gid})
            if status != 201:
                print(f"  {label}: NOT created - {detail(res)}")
                continue
            cs_id[(subj, group)] = res["id"]
            match = res
            print(f"  {label}: created ({info['teacher']})")
        if colors.get(subj) and (match.get("color") or "").lower() != colors[subj]:
            call("PATCH", f"/subjects/{cs_id[(subj, group)]}", admin, {"color": colors[subj]})

    # 6. timetable
    print("\nTimetable")
    _, current = call("GET", f"/timetable/class/{cid}", admin)
    have = {(r["class_subject_id"], r["weekday"], r["period"]) for r in current}
    made = skipped = failed = 0
    for (subj, group), info in sorted(plan.items()):
        if (subj, group) not in cs_id:
            continue
        for day, p1, p2, room in info["blocks"]:
            if all((cs_id[(subj, group)], day, p) in have for p in range(p1, p2 + 1)):
                skipped += 1
                continue
            status, res = call("POST", "/timetable", admin, {
                "class_subject_id": cs_id[(subj, group)], "weekday": day,
                "period_from": p1, "period_to": p2, "room_id": room_id.get(room.upper())})
            if status == 201:
                made += 1
            else:
                failed += 1
                print(f"  {subj}{' · ' + group if group else ''} {day} {p1}-{p2}: {detail(res)}")
    print(f"  {made} blocks entered, {skipped} already there, {failed} failed")
    print("\nDone. Teachers log in with their abbreviation in lowercase (e.g. 'opp') and the password you typed.")


if __name__ == "__main__":
    main()
