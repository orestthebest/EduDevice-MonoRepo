"""Tests Notenstatistiken (GET /statistics/student/{id}), Version 2.
Seed: tschueler (id 3) hat in Mathe 4A (class_subject 1) eine Note: Mini-Test 9 am 21.09.2026.
Die Hilfsfunktionen werden mit eigenen Daten geprueft, damit kein anderer Test
durch zusaetzliche Noten in der Datenbank beeinflusst wird."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.routers.statistics import _notices, _progression, _recent_overall


def _grade(id, cs, category, value, day, weight=1):
    return SimpleNamespace(id=id, class_subject_id=cs, category=category,
                           value=Decimal(str(value)), weight=Decimal(str(weight)), date=day)


# ---------------------------------------------------------------- Endpunkt

def test_eigene_statistik_mit_neuen_feldern(client, student):
    """Andere Tests tragen weitere Noten ein - deshalb hier nur Aufbau und der
    aelteste Punkt (die Seed-Note), keine genauen Anzahlen."""
    r = client.get("/statistics/student/3", headers=student)
    assert r.status_code == 200, r.text
    s = r.json()
    assert {"notices", "recent_overall", "insights"} <= s.keys()
    assert s["insights"] == []                      # Tabelle gibt es im Test nicht -> leere Liste
    recent = s["recent_overall"]
    assert 1 <= len(recent) <= 6
    assert [x["date"] for x in recent] == sorted((x["date"] for x in recent), reverse=True)
    assert all({"effect", "is_new", "subject_name"} <= x.keys() for x in recent)
    mathe = next(x for x in s["subjects"] if x["class_subject_id"] == 1)
    assert mathe["progression"][0]["date"] == "2026-09-21"
    assert isinstance(mathe["secured"], bool)
    possible = mathe["possible"]
    assert 4 <= possible["low"] <= possible["high"] <= 10
    assert possible["status"] in ("secured_pass", "undecided", "fail_unavoidable")
    assert len(mathe["marks"]) == mathe["n_marks"]                         # Punkte der Zeitleiste


def test_fremde_statistik_verboten(client, student):
    assert client.get("/statistics/student/1", headers=student).status_code == 403


# ---------------------------------------------------------------- Hilfsfunktionen

def test_wirkung_einer_note_auf_den_schnitt():
    rows = [_grade(1, 7, "mini_test", 8, date(2026, 10, 1)),
            _grade(2, 7, "mini_test", 6, date(2026, 10, 8))]
    newest, older = _recent_overall(rows, {7: {"subject_name": "Physik"}}, date(2026, 10, 10), {7: []})
    assert newest["subject_name"] == "Physik" and newest["value"] == 6
    assert newest["effect"] == -1.0                  # Schnitt 8 -> 7
    assert newest["is_new"] is True                  # 2 Tage alt
    assert older["effect"] == 1.0 and older["is_new"] is False


def test_verlauf_ein_punkt_pro_notentag():
    rows = [_grade(1, 7, "mini_test", 8, date(2026, 10, 1)),
            _grade(2, 7, "oral", 6, date(2026, 10, 1)),
            _grade(3, 7, "mini_test", 10, date(2026, 10, 8))]
    assert _progression(rows, []) == [{"date": "2026-10-01", "raw": 7.0},
                                      {"date": "2026-10-08", "raw": 8.0}]


def test_verlauf_jedes_trimester_zaehlt_gleich():
    tris = [(date(2026, 9, 7), date(2026, 12, 4)), (date(2026, 12, 7), date(2027, 3, 19))]
    rows = [_grade(1, 7, "mini_test", 8, date(2026, 10, 1)),
            _grade(2, 7, "mini_test", 8, date(2026, 10, 8)),
            _grade(3, 7, "mini_test", 5, date(2027, 1, 10))]
    assert _progression(rows, tris)[-1] == {"date": "2027-01-10", "raw": 6.5}   # (8 + 5) / 2


def _subject(cs, standing, raw, needed, reachable=True, secured=False):
    return {"class_subject_id": cs, "subject_name": f"Fach {cs}", "standing": standing,
            "current": {"raw": raw}, "required_remaining_avg": needed,
            "reachable": reachable, "secured": secured}


def test_hinweise_wichtigstes_zuerst():
    notices = _notices([
        _subject(1, "ok", 8.0, None),
        _subject(2, "fragile", 5.2, 4.1),
        _subject(3, "failing", 4.2, 7.5),
        _subject(4, "failing", 4.0, 11.0, reachable=False),
        _subject(5, "fragile", 5.0, 3.0, secured=True),
    ])
    assert [(n["class_subject_id"], n["kind"]) for n in notices] == [
        (4, "unreachable"), (3, "failing"), (5, "fragile"), (2, "fragile")]
    assert notices[2]["secured"] is True


# ---------------------------------------------------------------- Ergebnisse des naechtlichen Laufs

def test_forecast_likely_range_and_probability_by_role():
    """risk_assessments / grade_forecasts / pipeline_runs haben kein ORM-Modell; im Test
    nur mit den Spalten, die _forecasts liest. Eigener Schueler 9001, beeinflusst nichts.
    Nur auf der SQLite-Testdatenbank: auf MySQL/MariaDB gibt es die echten Tabellen mit
    Pflichtspalten und Fremdschluesseln, dort passen diese Mini-Tabellen nicht."""
    import pytest
    from sqlalchemy import text
    from app.core.database import SessionLocal, engine
    from app.routers.statistics import _forecasts

    if engine.dialect.name != "sqlite":
        pytest.skip("baut eigene Mini-Tabellen - nur fuer die SQLite-Testdatenbank")

    db = SessionLocal()
    try:
        db.execute(text("CREATE TABLE IF NOT EXISTS pipeline_runs (run_id INTEGER PRIMARY KEY, status TEXT, "
                        "finished_at TIMESTAMP)"))
        db.execute(text("CREATE TABLE IF NOT EXISTS risk_assessments (id INTEGER PRIMARY KEY, student_id INT, "
                        "class_subject_id INT, status TEXT, predicted_final NUMERIC, predicted_low NUMERIC, "
                        "predicted_high NUMERIC, fail_probability NUMERIC, computed_at TIMESTAMP, model_version TEXT)"))
        db.execute(text("CREATE TABLE IF NOT EXISTS grade_forecasts (id INTEGER PRIMARY KEY, run_id INT, "
                        "student_id INT, class_subject_id INT, predicted_grade NUMERIC, predicted_low NUMERIC, "
                        "predicted_high NUMERIC, model_version TEXT)"))
        db.execute(text("INSERT INTO pipeline_runs (run_id, status, finished_at) VALUES "
                        "(901, 'success', '2026-11-14 02:31:00'), "
                        "(902, 'success', '2026-11-15 02:31:00'), (903, 'failed', '2026-11-15 07:00:00')"))
        db.execute(text("INSERT INTO risk_assessments (student_id, class_subject_id, status, predicted_final, "
                        "predicted_low, predicted_high, fail_probability, computed_at, model_version) VALUES "
                        "(9001, 7, 'undecided', 5.1, 4.3, 8.4, 0.41, '2026-11-15 02:31:00', 'v')"))
        db.execute(text("INSERT INTO grade_forecasts (run_id, student_id, class_subject_id, predicted_grade, "
                        "predicted_low, predicted_high, model_version) VALUES "
                        "(901, 9001, 7, 6.0, 5.0, 7.0, 'old'), (902, 9001, 7, 5.4, 4.6, 6.5, 'p')"))
        teacher = _forecasts(db, 9001, show_probability=True)[7]
        student = _forecasts(db, 9001, show_probability=False)[7]
    finally:
        db.rollback()
        db.close()
    assert teacher["fail_probability"] == 0.41 and "fail_probability" not in student
    assert student["likely"] == {"predicted": 5.4, "low": 4.6, "high": 6.5, "model_version": "p"}  # Lauf 902


# ---------------------------------------------------------------- Trimester je Schuljahr

def test_trimester_nur_aus_dem_eigenen_schuljahr():
    from app.routers.statistics import _windows_of_year, _year_now
    windows = [{"year": 1, "number": 1, "start": date(2025, 9, 8), "end": date(2025, 12, 5)},
               {"year": 1, "number": 2, "start": date(2025, 12, 9), "end": date(2026, 3, 20)},
               {"year": 2, "number": 1, "start": date(2026, 9, 7), "end": date(2026, 12, 4)},
               {"year": 2, "number": 2, "start": date(2026, 12, 7), "end": date(2027, 3, 19)}]
    assert _windows_of_year(windows, 2) == [(date(2026, 9, 7), date(2026, 12, 4)),
                                            (date(2026, 12, 7), date(2027, 3, 19))]
    assert _year_now(windows, date(2026, 11, 27)) == 2          # das zuletzt begonnene
    assert _year_now(windows, date(2026, 7, 10)) == 1           # Sommerferien: noch das alte
    assert _year_now(windows, date(2025, 1, 1)) == 1            # vor allem: das erste
    assert _year_now([], date(2026, 11, 27)) is None


def test_fach_bekommt_die_trimester_seines_schuljahres():
    """Mathe 4A (class_subject 1) gehoert zum Schuljahr 1; Schuljahr 99 darf nicht mitzaehlen."""
    from app.core.database import SessionLocal
    from app.routers.statistics import _trimesters_per_subject
    windows = [{"year": 99, "number": 1, "start": date(2025, 9, 8), "end": date(2025, 12, 5)},
               {"year": 1, "number": 1, "start": date(2026, 9, 7), "end": date(2026, 12, 4)},
               {"year": 1, "number": 2, "start": date(2026, 12, 7), "end": date(2027, 3, 19)}]
    db = SessionLocal()
    try:
        tris = _trimesters_per_subject(db, [1], windows)
    finally:
        db.close()
    assert [start for start, _ in tris[1]] == [date(2026, 9, 7), date(2026, 12, 7)]

# ---------------------------------------------------------------- Uebersicht fuer die Lehrkraft

def test_uebersicht_fuer_die_lehrkraft(client, teacher):
    r = client.get("/statistics/class-subject/1", headers=teacher)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["summary"]["n_students"] == len(o["students"]) >= 1
    me = next(s for s in o["students"] if s["student_id"] == 3)        # tschueler, Mathe 4A
    assert me["n_marks"] >= 1 and me["current"]["raw"] is not None
    assert me["possible"]["status"] in ("secured_pass", "undecided", "fail_unavoidable")
    assert {"likely", "fail_probability", "absence", "last_mark", "standing"} <= me.keys()


def test_uebersicht_nicht_fuer_schueler(client, student):
    assert client.get("/statistics/class-subject/1", headers=student).status_code == 403


def test_uebersicht_unbekanntes_fach(client, teacher):
    assert client.get("/statistics/class-subject/9999", headers=teacher).status_code == 404


def test_reihenfolge_wer_zuerst_hilfe_braucht():
    from app.routers.statistics import _risk_order

    def row(name, raw, p=None, status="undecided", absence=None):
        return {"name": name, "current": {"raw": raw}, "fail_probability": p, "possible": {"status": status},
                "absence": absence and {"rate": 0.35, "status": absence}}

    rows = [row("ok", 8.0, 0.02), row("keine Noten", None), row("riskant", 5.1, 0.6),
            row("verloren", 4.1, 0.9, "fail_unavoidable"), row("knapp", 5.0, 0.6),
            row("zu oft gefehlt", 9.0, 0.05, absence="not_assessable")]
    assert [r["name"] for r in sorted(rows, key=_risk_order)] == [
        "verloren", "zu oft gefehlt", "knapp", "riskant", "ok", "keine Noten"]