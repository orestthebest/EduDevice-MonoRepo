"""
seed_demo_5ab.py - real 5A/5B demo data for EduDevice (names, groups, timetable).

Reads four CSV files and writes ONE SQL file. Running that file:
  1. stops at once if no admin account would be kept or the school year is missing,
  2. deletes the old demo data: everything except school years, trimesters,
     the school calendar, the pipeline run log and the accounts in --keep,
  3. loads 5A/5B: accounts, classes, rooms, groups, subjects, who takes what,
     timetable.
2 and 3 run in ONE transaction. If any statement fails, the database rolls the whole
thing back and nothing is deleted.

Input (dsp/data/demo_5ab/ - not in git, the files hold real names):
  students.csv   first_name,last_name,class,group,email   (or one "name" column)
  teachers.csv   abbreviation,first_name,last_name
  subjects.csv   abbreviation,full_name,color
  timetable.csv  class,weekday,period,subject,room,group,teacher

Usage (in dsp/src):
  python seed_demo_5ab.py --keep admin,mail.test --class-teacher 5A=KNI \
      --class-teacher 5B=PFM --demo-login jorkuc20 --demo-login opp

After loading on the server: python -m scripts.generate_lessons (backend).
"""

from __future__ import annotations

import argparse
import csv
import getpass
import re
import secrets
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import bcrypt

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "demo_5ab"
DEMO_DOMAIN = "demo.edudevice.local"   # not in MAIL_ALLOWED_DOMAINS -> no mail goes out
SCHOOL_YEAR = "2026/27"
FIFTH_LAST_DAY = "2027-04-30"          # last lesson day of 5th classes, as in migration V4.10

# Same grid as PERIODS in backend/app/core/config.py
PERIODS = {
    1: ("07:45", "08:30"), 2: ("08:35", "09:20"), 3: ("09:35", "10:20"),
    4: ("10:25", "11:10"), 5: ("11:20", "12:05"), 6: ("12:10", "12:55"),
    7: ("13:00", "13:45"), 8: ("13:50", "14:35"), 9: ("14:40", "15:25"),
    10: ("15:30", "16:15"), 11: ("16:20", "17:05"),
}
WEEKDAYS = {"mo": "Mo", "mon": "Mo", "montag": "Mo", "monday": "Mo", "1": "Mo",
            "di": "Di", "tue": "Di", "dienstag": "Di", "tuesday": "Di", "2": "Di",
            "mi": "Mi", "wed": "Mi", "mittwoch": "Mi", "wednesday": "Mi", "3": "Mi",
            "do": "Do", "thu": "Do", "donnerstag": "Do", "thursday": "Do", "4": "Do",
            "fr": "Fr", "fri": "Fr", "freitag": "Fr", "friday": "Fr", "5": "Fr"}

# Untis group letters in timetable.csv -> the group names used in students.csv
GROUP_ALIASES = {"N": "NWTK", "S": "SYT", "W": "MED"}

# Tables left alone. users is cleared separately (all but --keep).
KEEP_TABLES = {"school_years", "trimesters", "school_calendar", "pipeline_runs"}
WIPE_TABLES = [
    "alerts", "attendance", "class_subject_classes", "class_subject_students",
    "class_subjects", "classes", "email_log", "excuse_attachments", "excuses",
    "grade_changes", "grade_forecasts", "grades", "homework", "homework_confirmations",
    "lessons", "materials", "messages", "notifications", "password_resets",
    "period_grades", "quiz_answers", "quiz_options", "quiz_questions", "quiz_results",
    "quizzes", "risk_assessments", "rooms", "sessions", "student_classes",
    "student_group_members", "student_groups", "student_insights", "subjects", "timetable",
]

problems: list[str] = []   # errors: no SQL is written while there are any
warnings: list[str] = []   # printed, but the SQL is still written


# --- reading the CSV files -----------------------------------------------------

def read_csv(name: str, required: list[str]) -> list[dict]:
    """Rows of one CSV file as dicts. Accepts ; or , as separator (Excel uses ;)."""
    path = DATA_DIR / name
    if not path.exists():
        sys.exit(f"missing file: {path}")
    text = path.read_text(encoding="utf-8-sig")
    sep = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    rows = list(csv.DictReader(text.splitlines(), delimiter=sep))
    header = [h.strip().lower().replace(" ", "_") for h in (rows[0].keys() if rows else [])]
    missing = [c for c in required if c not in header]
    if missing:
        sys.exit(f"{name}: missing column(s) {', '.join(missing)} - header is {header}")
    clean = []
    for row in rows:
        row = {k.strip().lower().replace(" ", "_"): (v or "").strip() for k, v in row.items() if k}
        if any(row.values()):          # skip empty lines
            clean.append(row)
    return clean


def plain(s: str) -> str:
    """Lowercase ASCII for comparing names with e-mail shorthands (ë -> e, ç -> c)."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace(" ", "")


def split_name(full: str, shorthand: str, line: int) -> tuple[str, str]:
    """Splits "Jorik Kuci" or "Kuci Jorik" with the help of the school shorthand (jorkuc)."""
    words = full.split()
    for i in range(1, len(words)):
        for first, last in ((words[:i], words[i:]), (words[i:], words[:i])):
            if plain(" ".join(first))[:3] == shorthand[:3] and plain(" ".join(last))[:3] == shorthand[3:6]:
                return " ".join(first), " ".join(last)
    problems.append(f"students.csv line {line}: can't split '{full}' into first and last name "
                    f"- add first_name/last_name columns for this student")
    return full, ""


def load_students() -> list[dict]:
    rows = read_csv("students.csv", ["class", "group", "email"])
    students = []
    for line, r in enumerate(rows, start=2):
        local = r["email"].split("@")[0].lower()
        if not re.fullmatch(r"[a-z0-9._-]{3,50}", local):
            problems.append(f"students.csv line {line}: e-mail '{r['email']}' doesn't give a username")
            continue
        if r.get("first_name") or r.get("last_name"):
            first, last = r.get("first_name", ""), r.get("last_name", "")
        else:
            first, last = split_name(r.get("name", ""), local, line)
        students.append({
            "username": local, "first_name": first, "last_name": last,
            "class": r["class"].upper(),
            "groups": [GROUP_ALIASES.get(g.upper(), g.upper()) for g in re.split(r"[;/ ]+", r["group"]) if g],
        })
    return students


def load_teachers() -> dict[str, dict]:
    teachers = {}
    for line, r in enumerate(read_csv("teachers.csv", ["abbreviation"]), start=2):
        abbr = r["abbreviation"].upper()
        if len(abbr) < 3:
            problems.append(f"teachers.csv line {line}: '{abbr}' is shorter than 3 letters (username minimum)")
        # Only an abbreviation given -> it is shown as the name
        teachers[abbr] = {"username": abbr.lower(),
                          "first_name": r.get("first_name", ""),
                          "last_name": r.get("last_name", "") or abbr}
    return teachers


def load_subjects() -> dict[str, dict]:
    subjects = {}
    for line, r in enumerate(read_csv("subjects.csv", ["abbreviation"]), start=2):
        color = r.get("color", "").lower()
        if color and not re.fullmatch(r"#[0-9a-f]{6}", color):
            problems.append(f"subjects.csv line {line}: color '{color}' is not #rrggbb")
            color = ""
        subjects[r["abbreviation"].upper()] = {"name": r.get("full_name", "") or r["abbreviation"],
                                               "color": color}
    names = Counter(s["name"] for s in subjects.values())
    problems.extend(f"subjects.csv: the name '{n}' is used twice" for n, k in names.items() if k > 1)
    return subjects


def load_timetable() -> list[dict]:
    rows = read_csv("timetable.csv", ["class", "weekday", "period", "subject", "room", "group", "teacher"])
    slots = []
    for line, r in enumerate(rows, start=2):
        weekday = WEEKDAYS.get(r["weekday"].lower().rstrip("."))
        period = int(r["period"]) if r["period"].isdigit() else None
        if weekday is None or period not in PERIODS:
            problems.append(f"timetable.csv line {line}: weekday '{r['weekday']}' or period '{r['period']}' is invalid")
            continue
        slots.append({"line": line, "class": r["class"].upper(), "weekday": weekday, "period": period,
                      "subject": r["subject"].upper(), "room": r["room"],
                      "group": GROUP_ALIASES.get(r["group"].upper(), r["group"].upper()),
                      "teacher": r["teacher"].upper()})
    return slots


# --- putting it together -------------------------------------------------------

def build(students, teachers, subjects, slots, class_teachers: dict[str, str]) -> dict:
    """Checks every reference and works out the subjects (class_subjects) from the timetable."""
    classes = sorted({s["class"] for s in students})
    members = defaultdict(set)                       # group -> usernames
    for s in students:
        for g in s["groups"]:
            members[g].add(s["username"])

    for c, abbr in class_teachers.items():
        if c not in classes:
            problems.append(f"--class-teacher: class {c} has no students")
        if abbr not in teachers:
            problems.append(f"--class-teacher: teacher {abbr} is not in teachers.csv")

    # One subject (class_subjects row) per subject + group for group lessons, and per
    # class + subject for whole-class lessons. Two teachers in Untis -> one is picked below.
    lessons: dict[tuple, dict] = {}
    for t in slots:
        bad = [f"{what} '{t[k]}'" for k, what, known in (("class", "class", classes),
                                                         ("subject", "subject", subjects),
                                                         ("teacher", "teacher", teachers))
               if t[k] not in known]
        if bad:
            problems.append(f"timetable.csv line {t['line']}: unknown {', '.join(bad)}")
            continue
        if t["group"] and t["group"] not in members:
            warnings.append(f"timetable.csv line {t['line']}: group {t['group']} has no students")
        key = (t["subject"], t["group"]) if t["group"] else (t["class"], t["subject"])
        cs = lessons.setdefault(key, {"subject": t["subject"], "group": t["group"] or None,
                                      "teachers": defaultdict(set), "classes": set(), "slots": {},
                                      "per_class": defaultdict(set)})
        cs["teachers"][t["teacher"]].add((t["weekday"], t["period"]))
        cs["classes"].add(t["class"])
        cs["per_class"][t["class"]].add((t["weekday"], t["period"]))
        room = cs["slots"].setdefault((t["weekday"], t["period"]), t["room"])
        if room != t["room"]:
            warnings.append(f"timetable.csv line {t['line']}: {t['subject']} {t['weekday']} {t['period']} "
                            f"is in room '{room}' in another class - using '{room}'")

    by_class = defaultdict(list)
    for s in students:
        by_class[s["class"]].append(s["username"])
    for key, cs in lessons.items():
        # The app allows one teacher per subject: the one with the most periods (tie: first in the CSV)
        periods = {abbr: len(p) for abbr, p in cs["teachers"].items()}
        cs["teacher"] = max(periods, key=periods.get)
        if len(periods) > 1:
            where = cs["group"] or "+".join(sorted(cs["classes"]))
            warnings.append(f"{cs['subject']} {where}: Untis has {periods} periods per teacher - "
                            f"all of them go to {cs['teacher']}")
        cs["main"] = sorted(cs["classes"])[0]
        cs["students"] = sorted(u for c in cs["classes"] for u in by_class[c]
                                if cs["group"] is None or u in members[cs["group"]])
        if len({frozenset(v) for v in cs["per_class"].values()}) > 1:
            warnings.append(f"{cs['subject']} {cs['group']} {cs['teacher']}: the classes have different "
                            f"lesson times ({dict(cs['per_class'])}) - all students get all of them")

    # A student in two lessons at the same time means a mistake in the CSVs.
    busy = defaultdict(list)
    for cs in lessons.values():
        for slot in cs["slots"]:
            for u in cs["students"]:
                busy[(u, slot)].append(cs["subject"])
    clashes = [f"{u} {wd} {p}: {', '.join(subs)}" for (u, (wd, p)), subs in busy.items() if len(subs) > 1]
    if clashes:
        warnings.append(f"{len(clashes)} times a student has two lessons at once, e.g. " + "; ".join(clashes[:3]))

    usernames = Counter([s["username"] for s in students] + [t["username"] for t in teachers.values()])
    problems.extend(f"username '{u}' is used {n} times" for u, n in usernames.items() if n > 1)

    rooms = sorted({room for cs in lessons.values() for room in cs["slots"].values() if room})
    # Only teachers who teach 5A/5B or are Klassenvorstand get an account
    used = {cs["teacher"] for cs in lessons.values()} | set(class_teachers.values())
    return {"classes": classes, "members": members, "lessons": list(lessons.values()), "rooms": rooms,
            "teachers": {abbr: t for abbr, t in teachers.items() if abbr in used}}


# --- writing the SQL -----------------------------------------------------------

def q(value) -> str:
    """SQL literal."""
    if value is None:
        return "NULL"
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


def in_list(values) -> str:
    return "(" + ", ".join(q(v) for v in sorted(values)) + ")"


def password_hash(username: str, demo_logins: set[str]) -> str:
    """Demo logins: password typed in here (never stored in a file). Everyone else: random, thrown away."""
    if username in demo_logins:
        while True:
            pw = getpass.getpass(f"password for {username} (min. 8 characters): ")
            if len(pw) >= 8 and pw == getpass.getpass("again: "):
                return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=12)).decode()
            print("too short or not the same, once more")
    return bcrypt.hashpw(secrets.token_urlsafe(24).encode(), bcrypt.gensalt(rounds=10)).decode()


def write_sql(path: Path, data: dict, students, teachers, subjects, class_teachers, keep, demo_logins):
    L = []
    a = L.append
    a("-- EduDevice demo data 5A/5B - written by dsp/src/seed_demo_5ab.py, do not edit by hand.")
    a("-- Holds real names: never commit this file.")
    a("-- BACKUP FIRST. Run with:  mysql edudevice_db < demo_5ab.sql   (never with --force)")
    a("SET NAMES utf8mb4;")
    a("")
    a("-- 1. Stop at once if no admin account would be kept or the school year is missing.")
    a("CREATE TEMPORARY TABLE _check_admin_is_kept (n INT CHECK (n > 0));")
    a(f"INSERT INTO _check_admin_is_kept SELECT COUNT(*) FROM users WHERE role = 'admin' AND username IN {in_list(keep)};")
    a("CREATE TEMPORARY TABLE _check_school_year_exists (n INT CHECK (n > 0));")
    a(f"INSERT INTO _check_school_year_exists SELECT COUNT(*) FROM school_years WHERE label = {q(SCHOOL_YEAR)};")
    a("")
    a("-- 2. Delete the old data. Same transaction as the load: if the load fails, nothing is deleted.")
    a("START TRANSACTION;")
    a("SET FOREIGN_KEY_CHECKS = 0;")
    for table in WIPE_TABLES:
        a(f"DELETE FROM {table};")
    a(f"DELETE FROM users WHERE username NOT IN {in_list(keep)};")
    a("SET FOREIGN_KEY_CHECKS = 1;")
    a("")
    a("-- 3. Load 5A/5B.")
    a(f"SET @sy = (SELECT id FROM school_years WHERE label = {q(SCHOOL_YEAR)});")
    a("SET @first_day = (SELECT COALESCE(first_lesson_day, start_date) FROM school_years WHERE id = @sy);")
    a("")
    a("-- accounts")
    people = [(t, "lehrkraft") for t in data["teachers"].values()] + [(s, "schueler") for s in students]
    values = [f"({q(p['first_name'])}, {q(p['last_name'])}, {q(p['username'])}, '{role}', "
              f"{q(p['username'] + '@' + DEMO_DOMAIN)}, {q(password_hash(p['username'], demo_logins))})"
              for p, role in people]
    a("INSERT INTO users (first_name, last_name, username, role, email, password_hash) VALUES\n  "
      + ",\n  ".join(values) + ";")
    a("")
    a("-- classes and who is in them")
    for c in data["classes"]:
        kv = class_teachers.get(c)
        kv_sql = f"(SELECT id FROM users WHERE username = {q(teachers[kv]['username'])})" if kv else "NULL"
        last_day = q(FIFTH_LAST_DAY) if c.startswith("5") else "NULL"
        a(f"INSERT INTO classes (school_year_id, name, class_teacher_id, last_lesson_day) "
          f"VALUES (@sy, {q(c)}, {kv_sql}, {last_day});")
        names = [s["username"] for s in students if s["class"] == c]
        a(f"INSERT INTO student_classes (student_id, class_id) SELECT u.id, c.id FROM users u "
          f"JOIN classes c ON c.school_year_id = @sy AND c.name = {q(c)} WHERE u.username IN {in_list(names)};")
    a("")
    a("-- rooms, groups and their members")
    if data["rooms"]:
        a("INSERT INTO rooms (name) VALUES " + ", ".join(f"({q(r)})" for r in data["rooms"]) + ";")
    for g in sorted(data["members"]):
        a(f"INSERT INTO student_groups (name) VALUES ({q(g)});")
        a(f"INSERT INTO student_group_members (group_id, student_id) SELECT LAST_INSERT_ID(), id "
          f"FROM users WHERE username IN {in_list(data['members'][g])};")
    a("")
    a("-- subjects")
    used = sorted({cs["subject"] for cs in data["lessons"]})
    a("INSERT INTO subjects (name) VALUES " + ", ".join(f"({q(subjects[s]['name'])})" for s in used) + ";")
    a("")
    a("-- who teaches what, with which classes and students, and when")
    for cs in sorted(data["lessons"], key=lambda x: (x["main"], x["subject"], x["group"] or "")):
        group_sql = f"(SELECT id FROM student_groups WHERE name = {q(cs['group'])})" if cs["group"] else "NULL"
        a(f"-- {cs['subject']} {cs['group'] or 'whole class'} {'+'.join(sorted(cs['classes']))} {cs['teacher']}")
        a(f"INSERT INTO class_subjects (class_id, subject_id, teacher_id, color, group_id) VALUES ("
          f"(SELECT id FROM classes WHERE school_year_id = @sy AND name = {q(cs['main'])}), "
          f"(SELECT id FROM subjects WHERE name = {q(subjects[cs['subject']]['name'])}), "
          f"(SELECT id FROM users WHERE username = {q(teachers[cs['teacher']]['username'])}), "
          f"{q(subjects[cs['subject']]['color'] or None)}, {group_sql});")
        a("SET @cs = LAST_INSERT_ID();")
        a(f"INSERT INTO class_subject_classes (class_subject_id, class_id) SELECT @cs, id FROM classes "
          f"WHERE school_year_id = @sy AND name IN {in_list(cs['classes'])};")
        if cs["students"]:
            a(f"INSERT INTO class_subject_students (class_subject_id, student_id) SELECT @cs, id FROM users "
              f"WHERE username IN {in_list(cs['students'])};")
        rows = [f"(@cs, '{wd}', '{PERIODS[p][0]}', '{PERIODS[p][1]}', "
                f"{'(SELECT id FROM rooms WHERE name = ' + q(room) + ')' if room else 'NULL'}, @first_day)"
                for (wd, p), room in sorted(cs["slots"].items(), key=lambda x: (["Mo", "Di", "Mi", "Do", "Fr"].index(x[0][0]), x[0][1]))]
        a("INSERT INTO timetable (class_subject_id, weekday, start_time, end_time, room_id, valid_from) VALUES\n  "
          + ",\n  ".join(rows) + ";")
    a("")
    a("COMMIT;")
    a("")
    a("-- 4. Report. The first list should be empty: tables this file doesn't know about.")
    known = KEEP_TABLES | set(WIPE_TABLES) | {"users"}
    a(f"SELECT table_name AS table_not_handled FROM information_schema.tables "
      f"WHERE table_schema = DATABASE() AND table_name NOT IN {in_list(known)};")
    a("SELECT (SELECT COUNT(*) FROM users) AS users, (SELECT COUNT(*) FROM classes) AS classes, "
      "(SELECT COUNT(*) FROM class_subjects) AS subjects, (SELECT COUNT(*) FROM timetable) AS timetable_rows;")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", required=True,
                    help="usernames that stay, comma-separated (must include an admin), e.g. admin,mail.test")
    ap.add_argument("--class-teacher", action="append", default=[], metavar="CLASS=ABBR",
                    help="Klassenvorstand, e.g. 5A=OPP (once per class)")
    ap.add_argument("--demo-login", action="append", default=[], metavar="USERNAME",
                    help="account that gets a password you type in (once per account)")
    args = ap.parse_args()

    keep = {u.strip() for u in args.keep.split(",") if u.strip()}
    class_teachers = dict(x.upper().split("=", 1) for x in args.class_teacher)
    demo_logins = {u.strip().lower() for u in args.demo_login}

    students, teachers = load_students(), load_teachers()
    subjects, slots = load_subjects(), load_timetable()
    data = build(students, teachers, subjects, slots, class_teachers)

    known = {s["username"] for s in students} | {t["username"] for t in data["teachers"].values()}
    problems.extend(f"--demo-login {u}: no such student or teacher" for u in demo_logins - known)
    problems.extend(f"--keep {u}: also a username in the CSVs" for u in keep & known)

    for w in warnings:
        print("WARNING", w)
    if problems:
        for p in problems:
            print("ERROR  ", p)
        sys.exit(f"{len(problems)} error(s) - no SQL written")

    out = DATA_DIR / "demo_5ab.sql"
    write_sql(out, data, students, teachers, subjects, class_teachers, keep, demo_logins)
    print(f"{len(students)} students, {len(data['teachers'])} teachers, {len(data['classes'])} classes, "
          f"{len(data['members'])} groups, {len(data['lessons'])} subjects, "
          f"{sum(len(cs['slots']) for cs in data['lessons'])} timetable rows")
    print(f"written: {out}")


if __name__ == "__main__":
    main()