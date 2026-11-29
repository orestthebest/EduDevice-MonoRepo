"""Tests for score_job.write: alerts come only once - and a seen alert stays quiet."""

from datetime import date

import pytest

sa = pytest.importorskip("sqlalchemy")
score_job = pytest.importorskip("score_job")


def test_seen_alerts_do_not_come_back_unless_worse():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as con:
        con.execute(sa.text("CREATE TABLE alerts (id INTEGER PRIMARY KEY, student_id INT, class_subject_id INT, "
                            "type TEXT, severity TEXT, message TEXT, params TEXT, "
                            "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, acknowledged_at TIMESTAMP)"))

        def run(severity):
            result = {"assessments": [], "forecasts": [], "insights": [], "alerts": [
                {"student_id": 1, "class_subject_id": 2, "type": "fail_risk", "severity": severity,
                 "message": "m", "params": "{}"}]}
            score_job.write(con, 1, result, date(2026, 9, 1), date.today(), None)
            return result["new_alerts"]

        assert run("warning") == 1
        con.execute(sa.text("UPDATE alerts SET acknowledged_at = CURRENT_TIMESTAMP"))   # teacher: "seen"
        assert run("warning") == 0           # nothing changed: stays quiet
        assert run("critical") == 1          # got worse: a new alert
        assert run("warning") == 0