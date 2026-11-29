"""
Notenstatistiken (Ziel-M-3): GET /statistics/student/{student_id}

Liefert die fertig gerechnete Notenuebersicht einer Schuelerin oder eines
Schuelers. Die Rechenregeln stehen in services/grade_stats.py.

Warum ein eigener Endpunkt und nicht die Rechnung im Frontend?
  - Die Notenordnung ist Fachlogik und darf nur an einer Stelle stehen. Zwei
    Implementierungen (hier und im Frontend) wuerden frueher oder spaeter
    unterschiedliche Noten anzeigen.
  - Dieselbe Antwort wird spaeter auch vom EduDevice abgerufen. Das Geraet
    rechnet nicht selbst, es stellt nur dar.

Zugriffsregeln (dieselben wie in grades.py):
  schueler    nur die eigenen Daten
  lehrkraft   nur Faecher, die sie selbst unterrichtet
  admin       alles

Der Klassenvergleich wird ausschliesslich aggregiert ausgeliefert - Mittelwert
und eigene Position. Namen oder Noten einzelner Mitschuelerinnen und
Mitschueler verlassen diesen Endpunkt nie.

V2 (November 2026):
  recent_overall  die neuesten Noten ueber alle Faecher, je mit ihrer Wirkung
                  auf den Fachschnitt
  progression     Verlauf des Fachschnitts nach jedem Notentag (fuer die Verlaufslinie)
  notices         Hinweise, die oben auf der Seite stehen (nicht mehr erreichbar,
                  unter der Grenze, knapp darueber) - als Daten, der Text steht
                  im Frontend; spaeter kommen hier Anwesenheitshinweise dazu
  insights        die Beobachtungen der Woche aus student_insights (geschrieben
                  vom naechtlichen Auswertungslauf)

V3 (November 2026):
  attendance      Fehlzeiten je Fach in Minuten, gemessen am ganzen Jahr
                  (Regeln in services/attendance_stats.py); dazu Hinweise ab
                  20 % / 30 % und bei einer Hochrechnung ueber 20 %
  growth          Entwicklung je Fach (rising / steady / falling / up_and_down /
                  too_early), live berechnet (services/trend_stats.py)
  forecast        letztes Ergebnis des naechtlichen Laufs je Fach (risk_assessments):
                  noch moeglicher Bereich der Endnote; die Ausfallwahrscheinlichkeit
                  NUR fuer Lehrkraefte und Admin, nie fuer Schueler
  model           wann der naechtliche Lauf zuletzt erfolgreich war
  
V4 (November 2026):
  Jahresnote nach Trimestern (services/final_range.py): M1 und M2 je Trimester
                  gemittelt, dann das Mittel der Trimester; M3 einmal im Jahr.
                  Gilt fuer Fachschnitt, Komponenten, Verlauf und Klassenvergleich.
  possible        noch moeglicher Bereich der Endnote, live: offen sind die
                  kommenden Trimester, der Rest des laufenden und fehlende Teile.
                  Daraus auch required_remaining_avg, reachable und secured.
  forecast.likely wahrscheinlicher Bereich (80 %) aus dem Prognosemodell
                  (grade_forecasts, letzter erfolgreicher Lauf) - fuer alle Rollen
  marks           alle Einzelnoten eines Fachs (Datum, Wert) fuer die Zeitleiste
  trimesters      Beginn und Ende der Trimester (die Zeitleiste zeigt das Jahr)
                  by_trimester entfaellt: die Zeitleiste zeigt den Verlauf
                  statt nur den Stand am Trimesterende
"""

import json
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, text
from sqlalchemy.orm import Session

from app import models as m
from app.core.database import get_db
from app.core.security import get_current_user, role_of
from app.services.access import get_class_subject_or_404
from app.services import attendance_stats as att
from app.services import final_range as fr
from app.services import grade_stats as gs
from app.services import trend_stats as trend

router = APIRouter(prefix="/statistics", tags=["Notenstatistiken"])


def _trimester_windows(db: Session) -> list[dict]:
    """Die Trimesterzeitraeume aus der Tabelle trimesters, aller Schuljahre
    (year = school_year_id); welches Schuljahr gilt, entscheiden die Aufrufer.

    Die Tabelle gehoert zum Schema, hat in models.py aber noch kein ORM-Modell,
    deshalb hier als einfache Abfrage. Ist sie leer, liefert die Funktion eine
    leere Liste und die Auswertung laesst die Trimesteraufteilung weg, statt
    falsche Zahlen zu zeigen.
    """
    try:
        rows = db.execute(text(
            "SELECT school_year_id, number, start_date, end_date FROM trimesters "
            "ORDER BY school_year_id, number"
        )).all()
    except Exception:
        return []
    return [{"year": r[0], "number": r[1], "start": r[2], "end": r[3]} for r in rows]


def _windows_of_year(windows: list[dict], year_id) -> list[tuple]:
    """Die Trimester eines Schuljahres als (Beginn, Ende)."""
    return [(w["start"], w["end"]) for w in windows if w["year"] == year_id]


def _year_now(windows: list[dict], today: date):
    """Das laufende Schuljahr: das zuletzt begonnene; vor dem ersten das erste."""
    starts = {}
    for w in windows:
        starts[w["year"]] = min(starts.get(w["year"], w["start"]), w["start"])
    begun = [y for y, start in starts.items() if start <= today]
    if begun:
        return max(begun, key=starts.get)
    return min(starts, key=starts.get, default=None)


RECENT_OVERALL = 6          # so viele neueste Noten im Kasten "Recent grades"
NEW_DAYS = 7                # Noten der letzten 7 Tage bekommen die Markierung "new"
CHANGES_DAYS = 14           # geaenderte oder geloeschte Noten so lange anzeigen
INSIGHTS_SHOWN = 3          # so viele Beobachtungen pro Woche
INSIGHTS_MAX_AGE_DAYS = 13  # aeltere Wochen werden nicht mehr gezeigt (Lauf ausgefallen)


def _components(marks: list, tris: list) -> dict:
    """M1, M2, M3 fuers Jahr: M1 und M2 je Trimester gemittelt, dann das Mittel
    der Trimester (services/final_range.py - dieselbe Rechnung wie im Lauf)."""
    return fr.year_components([(mk.component, mk.value, mk.weight, mk.date) for mk in marks], tris)


def _raw_grade(marks: list, tris: list) -> Decimal | None:
    """Fachschnitt (ungerundet) aus Einzelnoten - dieselbe Rechnung wie ueberall."""
    c = _components(marks, tris)
    raw, _, _ = gs.subject_grade(c["M1"], c["M2"], c["M3"])
    return raw


def _progression(rows, tris: list) -> list[dict]:
    """Fachschnitt nach jedem Notentag: so hat sich der Schnitt im Jahr entwickelt.
    Mehrere Noten am selben Tag ergeben einen Punkt."""
    points, seen = [], []
    by_date = defaultdict(list)
    for r in rows:
        by_date[r.date].append(r)
    for day in sorted(by_date):
        seen += [gs.Mark(r.category, r.value, r.weight, r.date) for r in by_date[day]]
        raw = _raw_grade(seen, tris)
        if raw is not None:
            points.append({"date": day.isoformat(), "raw": gs.as_float(raw)})
    return points


def _recent_overall(grades, meta: dict, today: date, tris: dict) -> list[dict]:
    """Die neuesten Noten ueber alle Faecher.

    effect = Fachschnitt mit dieser Note minus Fachschnitt ohne sie. Fuer die
    neueste Note eines Fachs ist das genau "vorher -> nachher". Eine 6 bedeutet
    etwas anderes, wenn sie den Schnitt hebt, als wenn sie ihn senkt.
    """
    by_subject = defaultdict(list)
    for g in grades:
        by_subject[g.class_subject_id].append(g)

    newest = sorted(grades, key=lambda g: (g.date, g.id), reverse=True)[:RECENT_OVERALL]
    out = []
    for g in newest:
        rows = by_subject[g.class_subject_id]
        t = tris.get(g.class_subject_id, [])
        with_it = _raw_grade([gs.Mark(r.category, r.value, r.weight, r.date) for r in rows], t)
        without = _raw_grade([gs.Mark(r.category, r.value, r.weight, r.date)
                              for r in rows if r.id != g.id], t)
        effect = None if with_it is None or without is None else gs.as_float(with_it - without)
        out.append({
            "class_subject_id": g.class_subject_id,
            "subject_name": meta.get(g.class_subject_id, {}).get("subject_name", ""),
            "category": g.category,
            "component": gs.component_of(g.category),
            "value": float(g.value),
            "weight": float(g.weight),
            "date": g.date.isoformat(),
            "is_new": (today - g.date).days < NEW_DAYS,
            "effect": effect,
        })
    return out


def _grade_changes(db: Session, student_id: int, teacher_id, include_hidden: bool, today: date) -> list[dict]:
    """Geaenderte und geloeschte Noten der letzten CHANGES_DAYS Tage, neueste zuerst.
    SchuelerInnen sehen nur die, deren alter Wert laenger als eine Stunde stand;
    Lehrkraefte nur ihre Faecher, dafuer auch die gleich korrigierten.
    new_value ist der Wert, den die Note JETZT hat (auch nach weiteren Korrekturen)."""
    try:
        q = (db.query(m.GradeChange, m.Subject.name, m.Grade.value)
             .join(m.ClassSubject, m.GradeChange.class_subject_id == m.ClassSubject.id)
             .join(m.Subject, m.ClassSubject.subject_id == m.Subject.id)
             .outerjoin(m.Grade, and_(m.Grade.id == m.GradeChange.grade_id,
                                      m.Grade.student_id == m.GradeChange.student_id))
             .filter(m.GradeChange.student_id == student_id,
                     m.GradeChange.changed_at >= today - timedelta(days=CHANGES_DAYS)))
        if not include_hidden:
            q = q.filter(m.GradeChange.shown_to_student.is_(True))
        if teacher_id is not None:
            q = q.filter(m.ClassSubject.teacher_id == teacher_id)
        rows = q.order_by(m.GradeChange.changed_at.desc(), m.GradeChange.id.desc()).limit(RECENT_OVERALL).all()
    except Exception:                      # Tabelle noch nicht angelegt (Migration V4.14)
        db.rollback()
        return []
    out = []
    for c, subject_name, value_now in rows:
        if c.action == "deleted":
            new_value = None
        else:
            new_value = float(value_now if value_now is not None else c.new_value)
        out.append({
            "action": c.action,
            "class_subject_id": c.class_subject_id,
            "subject_name": subject_name,
            "category": c.new_category or c.old_category,
            "old_value": float(c.old_value),
            "new_value": new_value,
            "date": (c.new_date or c.old_date).isoformat(),
            "changed_at": c.changed_at.isoformat(),
            "shown_to_student": bool(c.shown_to_student),
        })
    return out


def _notices(subjects: list[dict]) -> list[dict]:
    """Was oben auf der Seite stehen soll, wichtigstes zuerst.
    Nur Daten (Art + Zahlen); die Saetze stehen im Frontend."""
    order = {"unreachable": 0, "absence_fail": 1, "failing": 2, "absence_exam": 3,
             "absence_trend": 4, "fragile": 5}
    out = []
    for s in subjects:
        a = s.get("attendance")
        absence_kind = {"not_assessable": "absence_fail", "exam_required": "absence_exam",
                        "trending": "absence_trend"}.get(a["status"]) if a else None
        if absence_kind:
            out.append({
                "kind": absence_kind,
                "class_subject_id": s["class_subject_id"],
                "subject_name": s["subject_name"],
                "current": s["current"]["raw"],
                "rate": a["rate"],
                "projected_rate": a["projected_rate"],
            })
        if not s["reachable"]:
            kind = "unreachable"
        elif s["standing"] in ("failing", "fragile"):
            kind = s["standing"]
        else:
            continue
        out.append({
            "kind": kind,
            "class_subject_id": s["class_subject_id"],
            "subject_name": s["subject_name"],
            "current": s["current"]["raw"],
            "required_remaining_avg": s["required_remaining_avg"],
            "secured": s["secured"],
        })
    out.sort(key=lambda n: (order[n["kind"]], n["current"] if n["current"] is not None else 0))
    return out


def _insights(db: Session, student_id: int, visible_cs: set[int] | None, today: date) -> list[dict]:
    """Die Beobachtungen der Woche (Tabelle student_insights, Schema V4.8).

    Geschrieben werden sie vom naechtlichen Auswertungslauf; gezeigt werden die
    staerksten des letzten Laufs. Die Tabelle hat (noch) kein ORM-Modell, daher
    eine direkte Abfrage. Fehlt sie oder ist sie leer, kommt eine leere Liste -
    die Seite zeigt dann ihren Platzhalter.
    visible_cs: fuer Lehrkraefte nur Beobachtungen zu eigenen Faechern (None = alle).

    Regel fuer den Auswertungslauf: message enthaelt den Fachnamen NICHT -
    die Seite stellt ihn selbst voran ("Mathematics: ..."). Saetze auf Englisch.
    """
    try:
        rows = db.execute(text("""
            SELECT i.kind, i.tone, i.message, i.class_subject_id, s.name, i.week_start, i.params
            FROM student_insights i
            LEFT JOIN class_subjects cs ON cs.id = i.class_subject_id
            LEFT JOIN subjects s ON s.id = cs.subject_id
            WHERE i.student_id = :sid
              AND i.run_id = (SELECT MAX(run_id) FROM pipeline_runs WHERE status = 'success')
            ORDER BY i.score DESC
        """), {"sid": student_id}).all()
    except Exception:
        return []
    out = []
    for kind, tone, message, cs_id, subject_name, week_start, params in rows:
        if (today - week_start).days > INSIGHTS_MAX_AGE_DAYS:
            return []
        if visible_cs is not None and cs_id not in visible_cs:
            continue
        if isinstance(params, str):                 # MySQL liefert JSON als Text
            params = json.loads(params)
        out.append({"kind": kind, "tone": tone, "message": message, "params": params,
                    "class_subject_id": cs_id, "subject_name": subject_name,
                    "week_start": week_start.isoformat()})
        if len(out) == INSIGHTS_SHOWN:
            break
    return out


def _minutes(start, end) -> int:
    return (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)


def _attendance(db: Session, student_id: int, cs_ids: list[int], today: date) -> dict[int, dict]:
    """Fehlzeiten je Fach: {class_subject_id: absence_summary(...)}.

    Grundlage ist die Tabelle lessons (alle Stunden des Jahres, im Voraus
    angelegt). Gezaehlt wird bis zum letzten Unterrichtstag der Klasse
    (classes.last_lesson_day, sonst der des Schuljahres). Faecher ohne
    angelegte Stunden fehlen im Ergebnis - die Seite zeigt dort nichts an.
    """
    if not cs_ids:
        return {}
    last_day = {
        cs_id: class_last or year_last
        for cs_id, class_last, year_last in (
            db.query(m.ClassSubject.id, m.SchoolClass.last_lesson_day, m.SchoolYear.last_lesson_day)
            .join(m.SchoolClass, m.SchoolClass.id == m.ClassSubject.class_id)
            .join(m.SchoolYear, m.SchoolYear.id == m.SchoolClass.school_year_id)
            .filter(m.ClassSubject.id.in_(cs_ids))
        )
    }

    total, held, n_lessons, length = defaultdict(int), defaultdict(int), defaultdict(int), {}
    cancelled = set()
    for lesson_id, day, is_cancelled, cs_id, start, end in (
        db.query(m.Lesson.id, m.Lesson.date, m.Lesson.cancelled,
                 m.TimetableEntry.class_subject_id, m.TimetableEntry.start_time, m.TimetableEntry.end_time)
        .join(m.TimetableEntry, m.TimetableEntry.id == m.Lesson.timetable_id)
        .filter(m.TimetableEntry.class_subject_id.in_(cs_ids))
    ):
        if last_day.get(cs_id) and day > last_day[cs_id]:
            continue
        minutes = _minutes(start, end)
        length[lesson_id] = (cs_id, minutes, day)
        total[cs_id] += minutes            # abgesagte zaehlen im Jahresgesamt mit
        n_lessons[cs_id] += 1
        if day <= today:
            held[cs_id] += minutes
        if is_cancelled:
            cancelled.add(lesson_id)

    missed, unknown = defaultdict(int), defaultdict(int)
    for lesson_id, status, minutes in (
        db.query(m.Attendance.lesson_id, m.Attendance.status, m.Attendance.minutes_missed)
        .join(m.Lesson, m.Lesson.id == m.Attendance.lesson_id)
        .join(m.TimetableEntry, m.TimetableEntry.id == m.Lesson.timetable_id)
        .filter(m.Attendance.student_id == student_id,
                m.TimetableEntry.class_subject_id.in_(cs_ids))
    ):
        if lesson_id not in length or lesson_id in cancelled or status == "anwesend":
            continue                        # nach Klassenende, abgesagt oder anwesend
        cs_id, lesson_minutes, _ = length[lesson_id]
        if minutes is None:
            if status == "abwesend":
                missed[cs_id] += lesson_minutes      # alter Eintrag ohne Minuten: ganze Stunde
            else:
                unknown[cs_id] += 1                  # Verspaetung ohne Minuten: unbekannt
            continue
        missed[cs_id] += minutes

    return {cs_id: att.absence_summary(total[cs_id], held[cs_id], missed[cs_id],
                                       unknown[cs_id], n_lessons[cs_id])
            for cs_id in total}


def _forecasts(db: Session, student_id: int, show_probability: bool) -> dict[int, dict]:
    """Neuestes Ergebnis des naechtlichen Laufs je Fach (Tabelle risk_assessments).
    Ohne Tabelle oder ohne Lauf: leeres dict - die Seite zeigt dann nichts an."""
    try:
        rows = db.execute(text("""
            SELECT r.class_subject_id, r.status, r.predicted_final, r.predicted_low,
                   r.predicted_high, r.fail_probability, r.computed_at, r.model_version
            FROM risk_assessments r
            WHERE r.student_id = :sid
            ORDER BY r.computed_at DESC, r.id DESC
        """), {"sid": student_id}).all()
    except Exception:
        return {}
    out = {}
    for cs_id, status, final, low, high, p, computed_at, version in rows:
        if cs_id in out:
            continue                                   # schon das neuere
        out[cs_id] = {
            "status": status,
            "predicted": float(final), "low": float(low), "high": float(high),
            # MySQL liefert datetime, SQLite (Tests) einen Text
            "computed_at": computed_at.isoformat() if hasattr(computed_at, "isoformat") else str(computed_at),
            "model_version": version,
        }
        if show_probability:
            out[cs_id]["fail_probability"] = None if p is None else float(p)
            
    # wahrscheinlicher Bereich (Prognosemodell, 80 %) - nur aus dem letzten erfolgreichen
    # Lauf, damit nach Jahresende keine alte Prognose stehen bleibt
    try:
        likely = db.execute(text("""
            SELECT f.class_subject_id, f.predicted_grade, f.predicted_low, f.predicted_high,
                   f.model_version
            FROM grade_forecasts f
            WHERE f.student_id = :sid
              AND f.run_id = (SELECT MAX(run_id) FROM pipeline_runs WHERE status = 'success')
        """), {"sid": student_id}).all()
    except Exception:
        likely = []
    for cs_id, grade, low, high, version in likely:
        if cs_id in out and low is not None and high is not None:
            out[cs_id]["likely"] = {"predicted": float(grade), "low": float(low),
                                    "high": float(high), "model_version": version}
    return out


def _last_run(db: Session) -> str | None:
    try:
        when = db.execute(text("SELECT MAX(finished_at) FROM pipeline_runs WHERE status = 'success'")).scalar()
    except Exception:
        return None
    return when.isoformat() if when else None


def _subject_names(db: Session, cs_ids: list[int]) -> dict[int, dict]:
    """class_subject_id -> Fachname, Klassenname, Lehrkraft."""
    if not cs_ids:
        return {}
    rows = (db.query(m.ClassSubject.id, m.Subject.name, m.SchoolClass.name,
                     m.ClassSubject.teacher_id)
            .join(m.Subject, m.Subject.id == m.ClassSubject.subject_id)
            .join(m.SchoolClass, m.SchoolClass.id == m.ClassSubject.class_id)
            .filter(m.ClassSubject.id.in_(cs_ids))
            .all())
    return {r[0]: {"subject_name": r[1], "class_name": r[2], "teacher_id": r[3]}
            for r in rows}


def _trimesters_per_subject(db: Session, cs_ids: list[int], windows: list[dict]) -> dict[int, list]:
    """class_subject_id -> Trimester des Schuljahres seiner Klasse als (Beginn, Ende),
    gekuerzt auf den letzten Unterrichtstag der Klasse (5. Klassen: 30.04.), sonst
    den des Schuljahres."""
    if not cs_ids:
        return {}
    rows = (db.query(m.ClassSubject.id, m.SchoolClass.school_year_id,
                     m.SchoolClass.last_lesson_day, m.SchoolYear.last_lesson_day)
            .join(m.SchoolClass, m.SchoolClass.id == m.ClassSubject.class_id)
            .join(m.SchoolYear, m.SchoolYear.id == m.SchoolClass.school_year_id)
            .filter(m.ClassSubject.id.in_(cs_ids))
            .all())
    return {cs_id: fr.clip_to(_windows_of_year(windows, year_id), class_last or year_last)
            for cs_id, year_id, class_last, year_last in rows}


def _class_average(db: Session, cs_id: int, exclude_student: int, tris: list):
    """Mittelwert der Fachnoten aller uebrigen Lernenden - nur als Aggregat.

    Rueckgabe (Mittelwert, Anzahl) oder (None, 0), wenn zu wenige Daten
    vorliegen. Unter drei Vergleichspersonen wird nichts ausgeliefert, weil
    sich aus einem Mittelwert ueber ein oder zwei Personen die Einzelnote
    zurueckrechnen liesse.
    """
    rows = db.query(m.Grade).filter(m.Grade.class_subject_id == cs_id,
                                    m.Grade.student_id != exclude_student).all()
    by_student = defaultdict(list)
    for r in rows:
        by_student[r.student_id].append(
            gs.Mark(r.category, r.value, r.weight, r.date))

    finals = []
    for marks in by_student.values():
        raw = _raw_grade(marks, tris)
        if raw is not None:
            finals.append(raw)

    if len(finals) < 3:
        return None, len(finals)
    return gs.mean(finals), len(finals)


@router.get("/student/{student_id}")
def student_statistics(student_id: int, db: Session = Depends(get_db),
                       current: m.User = Depends(get_current_user)):
    role = role_of(current)
    if role == "schueler" and current.id != student_id:
        raise HTTPException(status_code=403, detail="Nur eigene Statistiken einsehbar")

    student = db.get(m.User, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Schueler nicht gefunden")

    query = db.query(m.Grade).filter(m.Grade.student_id == student_id)
    if role == "lehrkraft":
        query = (query.join(m.ClassSubject, m.Grade.class_subject_id == m.ClassSubject.id)
                      .filter(m.ClassSubject.teacher_id == current.id))
    grades = query.order_by(m.Grade.date).all()

    windows = _trimester_windows(db)
    meta = _subject_names(db, sorted({g.class_subject_id for g in grades}))
    today = date.today()
    year = _year_now(windows, today)
    shown = [w for w in windows if w["year"] == year]      # fuer die Zeitleiste: das laufende Schuljahr
    absences = _attendance(db, student_id, sorted(meta), today)
    forecasts = _forecasts(db, student_id, show_probability=role != "schueler")
    tris = _trimesters_per_subject(db, sorted(meta), windows)

    by_subject = defaultdict(list)
    for g in grades:
        by_subject[g.class_subject_id].append(g)

    subjects = []
    for cs_id, rows in by_subject.items():
        marks = [gs.Mark(r.category, r.value, r.weight, r.date) for r in rows]
        t = tris.get(cs_id, [])
        c = _components(marks, t)
        m1, m2, m3 = c["M1"], c["M2"], c["M3"]
        raw, provisional, missing = gs.subject_grade(m1, m2, m3)

        # Komponenten einzeln, mit Anzahl der eingegangenen Einzelnoten
        components = []
        for key, value in (("M1", m1), ("M2", m2), ("M3", m3)):
            n = sum(1 for mk in marks if mk.component == key)
            components.append({
                "key": key,
                "label": gs.COMPONENT_LABEL[key],
                "weight": float(gs.COMPONENT_WEIGHT[key]),
                "raw": gs.as_float(value),
                "rounded": None if value is None else gs.round_grade(value),
                "n_marks": n,
            })

        class_mean, n_compared = _class_average(db, cs_id, student_id, t)
        comparison = None
        if class_mean is not None and raw is not None:
            comparison = {
                "class_mean": gs.as_float(class_mean),
                "delta": gs.as_float(raw - class_mean),
                "n_compared": n_compared,
            }

        # noch offen: kommende Trimester, der Rest des laufenden und fehlende Teile
        possible = fr.final_range([(mk.component, mk.value, mk.weight, mk.date) for mk in marks], t, today)
        needed = possible.required
        info = meta.get(cs_id, {})
        subjects.append({
            "class_subject_id": cs_id,
            "subject_name": info.get("subject_name", f"Fach {cs_id}"),
            "class_name": info.get("class_name", ""),
            "current": {
                "raw": gs.as_float(raw),
                "rounded": None if raw is None else gs.round_grade(raw),
                "provisional": provisional,
                "missing": missing,
            },
            "standing": gs.standing(raw),
            "components": components,
            "required_remaining_avg": gs.as_float(needed),
            "reachable": needed is None or needed <= gs.GRADE_MAX,
            # schon sicher bestanden: selbst lauter 4er auf das Offene reichen
            # (dann ist der "noetige Schnitt" kleiner als die kleinste Note)
            "secured": needed is not None and needed <= gs.GRADE_MIN,
            # noch moeglicher Bereich der Endnote (Regeln, live; services/final_range.py)
            "possible": {"low": gs.as_float(possible.low), "high": gs.as_float(possible.high),
                         "status": possible.status},
            "class_comparison": comparison,
            "n_marks": len(marks),
            "progression": _progression(rows, t),
            # alle Einzelnoten fuer die Zeitleiste (Punkte hinter der Schnittlinie)
            "marks": [{"date": r.date.isoformat(), "value": float(r.value)}
                      for r in sorted(rows, key=lambda r: r.date)],
            "attendance": absences.get(cs_id),
            "growth": trend.growth([(r.date, r.value) for r in rows]),
            "forecast": forecasts.get(cs_id),
            "recent": [
                {"category": r.category, "value": float(r.value),
                 "weight": float(r.weight), "date": r.date.isoformat(),
                 "component": gs.component_of(r.category)}
                for r in sorted(rows, key=lambda r: r.date, reverse=True)[:5]
            ],
        })

    subjects.sort(key=lambda s: (s["current"]["raw"] is None,
                                 s["current"]["raw"] if s["current"]["raw"] is not None else 0))

    finals = [Decimal(str(s["current"]["raw"])) for s in subjects
              if s["current"]["raw"] is not None]
    overall = gs.mean(finals)

    return {
        "student": {"id": student.id,
                    "name": f"{student.first_name} {student.last_name}"},
        "as_of": today.isoformat(),
        "scale": {"min": 4, "max": 10, "best": 10,
                  "pass_threshold": float(gs.PASS_THRESHOLD),
                  "fragile_below": float(gs.FRAGILE_BELOW)},
        "has_trimesters": bool(shown),
        "trimesters": [{"number": w["number"], "start": w["start"].isoformat(),
                        "end": w["end"].isoformat()} for w in shown],
        "overall": {
            "raw": gs.as_float(overall),
            "rounded": None if overall is None else gs.round_grade(overall),
            "n_subjects": len(subjects),
            "n_at_risk": sum(1 for s in subjects if s["standing"] == "failing"),
            "n_fragile": sum(1 for s in subjects if s["standing"] == "fragile"),
            "n_ok": sum(1 for s in subjects if s["standing"] == "ok"),
            "attendance": att.overall_summary(list(absences.values())),
            "growth": {label: sum(1 for s in subjects if s["growth"]["label"] == label)
                       for label in ("rising", "steady", "falling", "up_and_down", "too_early")},
        },
        "model": {"updated_at": _last_run(db)},
        "notices": _notices(subjects),
        "recent_overall": _recent_overall(grades, meta, today, tris),
        "changes": _grade_changes(db, student_id, current.id if role == "lehrkraft" else None,
                                  include_hidden=role != "schueler", today=today),
        "insights": _insights(db, student_id,
                              set(meta) if role == "lehrkraft" else None, today),
        "subjects": subjects,
    }


# ---------------------------------------------------------------- Uebersicht fuer die Lehrkraft

def _forecasts_for_subject(db: Session, cs_id: int) -> dict[int, dict]:
    """Wie _forecasts, aber fuer alle SchuelerInnen EINES Fachs: student_id ->
    Durchfall-Wahrscheinlichkeit und wahrscheinlicher Bereich. Ohne Lauf: leer."""
    out = {}
    try:
        rows = db.execute(text("""
            SELECT r.student_id, r.fail_probability
            FROM risk_assessments r
            WHERE r.class_subject_id = :cs
            ORDER BY r.computed_at DESC, r.id DESC
        """), {"cs": cs_id}).all()
    except Exception:
        rows = []
    for sid, p in rows:
        if sid not in out:                             # nur das neueste
            out[sid] = {"fail_probability": None if p is None else float(p)}
    try:
        likely = db.execute(text("""
            SELECT f.student_id, f.predicted_grade, f.predicted_low, f.predicted_high
            FROM grade_forecasts f
            WHERE f.class_subject_id = :cs
              AND f.run_id = (SELECT MAX(run_id) FROM pipeline_runs WHERE status = 'success')
        """), {"cs": cs_id}).all()
    except Exception:
        likely = []
    for sid, grade, low, high in likely:
        if sid in out and low is not None and high is not None:
            out[sid]["likely"] = {"predicted": float(grade), "low": float(low), "high": float(high)}
    return out


def _risk_order(row: dict):
    """Wer zuerst Aufmerksamkeit braucht: nicht mehr zu schaffen (Note oder ueber 30 %
    Fehlzeit), dann hohe Durchfall-Wahrscheinlichkeit, dann niedriger Schnitt;
    ohne Noten am Ende."""
    raw = row["current"]["raw"]
    lost = (row["possible"]["status"] == "fail_unavoidable"
            or (row["absence"] or {}).get("status") == "not_assessable")
    return (not lost, -(row["fail_probability"] or 0), raw is None, raw if raw is not None else 0, row["name"])


@router.get("/class-subject/{cs_id}")
def class_subject_overview(cs_id: int, db: Session = Depends(get_db),
                           current: m.User = Depends(get_current_user)):
    """Alle eingetragenen SchuelerInnen eines Fachs auf einen Blick, wer am meisten
    Aufmerksamkeit braucht zuerst. Nur die Lehrkraft dieses Fachs und Admins."""
    cs = get_class_subject_or_404(db, cs_id)
    role = role_of(current)
    if role == "schueler" or (role == "lehrkraft" and cs.teacher_id != current.id):
        raise HTTPException(status_code=403, detail="Nur die Lehrkraft dieses Fachs darf das")

    today = date.today()
    t = _trimesters_per_subject(db, [cs_id], _trimester_windows(db)).get(cs_id, [])
    students = (db.query(m.User)
                .join(m.ClassSubjectStudent, m.ClassSubjectStudent.student_id == m.User.id)
                .filter(m.ClassSubjectStudent.class_subject_id == cs_id).all())
    marks_of = defaultdict(list)
    for g in db.query(m.Grade).filter(m.Grade.class_subject_id == cs_id):
        marks_of[g.student_id].append(gs.Mark(g.category, g.value, g.weight, g.date))
    forecasts = _forecasts_for_subject(db, cs_id)
    open_alerts = defaultdict(list)                      # Warnungen, die noch niemand gesehen hat
    for sid, kind, severity in (db.query(m.Alert.student_id, m.Alert.type, m.Alert.severity)
                                .filter(m.Alert.class_subject_id == cs_id, m.Alert.acknowledged_at.is_(None))):
        open_alerts[sid].append({"type": kind, "severity": severity})

    rows = []
    for s in students:
        marks = marks_of.get(s.id, [])
        raw = _raw_grade(marks, t)
        possible = fr.final_range([(mk.component, mk.value, mk.weight, mk.date) for mk in marks], t, today)
        absence = _attendance(db, s.id, [cs_id], today).get(cs_id)
        last = max((mk.date for mk in marks), default=None)
        f = forecasts.get(s.id, {})
        rows.append({
            "student_id": s.id,
            "name": f"{s.first_name} {s.last_name}",
            "n_marks": len(marks),
            "last_mark": None if last is None else last.isoformat(),
            "current": {"raw": gs.as_float(raw), "rounded": None if raw is None else gs.round_grade(raw)},
            "standing": gs.standing(raw),
            "possible": {"low": gs.as_float(possible.low), "high": gs.as_float(possible.high),
                         "status": possible.status},
            "likely": f.get("likely"),
            "fail_probability": f.get("fail_probability"),
            "absence": None if absence is None else {"rate": absence["rate"], "status": absence["status"]},
            "alerts": open_alerts.get(s.id, []),
        })
    rows.sort(key=_risk_order)

    graded = [Decimal(str(r["current"]["raw"])) for r in rows if r["current"]["raw"] is not None]
    return {
        "class_subject_id": cs_id,
        "as_of": today.isoformat(),
        "summary": {
            "n_students": len(rows),
            "n_graded": len(graded),
            "class_mean": gs.as_float(gs.mean(graded)),
            "n_failing": sum(1 for r in rows if r["standing"] == "failing"),
            "n_fragile": sum(1 for r in rows if r["standing"] == "fragile"),
            "n_secured": sum(1 for r in rows if r["possible"]["status"] == "secured_pass"),
        },
        "students": rows,
    }