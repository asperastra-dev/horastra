from datetime import date, datetime, time, timedelta

import pytest

from app.models.settings import Settings
from app.models.task import Task, TaskStatus
from app.services.reminders import ReminderClock

DAY = date(2030, 1, 15)


def at(hour, minute=0, day=DAY):
    return datetime.combine(day, time(hour, minute))


@pytest.fixture
def settings(db):
    settings = Settings(id=1, weekend_days=[])
    db.add(settings)
    db.commit()
    return settings


def add(db, title, start=None, **fields):
    status = TaskStatus.SCHEDULED if start else TaskStatus.BACKLOG
    task = Task(title=title, duration_minutes=60, status=status, start_time=start,
                end_time=start and start + timedelta(hours=1))
    for name, value in fields.items():
        setattr(task, name, value)
    db.add(task)
    db.commit()


def look(clock, db, now):
    return [(reminder.title, reminder.text) for reminder in clock.look(db, now)]


def test_one_reminder_before_a_task(db, settings):
    add(db, "Report", at(14))
    add(db, "Done one", at(14), status=TaskStatus.DONE)
    clock = ReminderClock()
    assert look(clock, db, at(13, 49)) == []
    assert look(clock, db, at(13, 50)) == [("Report", "Starts at 14:00, in 10 min. Takes 1 h")]
    assert look(clock, db, at(13, 51)) == []


def test_app_opened_shortly_before_a_task(db, settings):
    add(db, "Running", at(13))
    add(db, "Next", at(14))
    assert look(ReminderClock(), db, at(13, 55)) == [("Next", "Starts at 14:00, in 5 min. Takes 1 h")]


def test_moved_task_is_reminded_of_again(db, settings):
    add(db, "Report", at(14))
    clock = ReminderClock()
    look(clock, db, at(13, 50))
    db.query(Task).one().start_time = at(16)
    db.commit()
    assert look(clock, db, at(15, 50))[0][0] == "Report"


def test_one_summary_after_sleep(db, settings):
    clock = ReminderClock()
    look(clock, db, at(20, 0, DAY - timedelta(days=1)))
    add(db, "Yesterday", at(22, 0, DAY - timedelta(days=1)))
    for hour in range(9, 15):
        add(db, f"Task {hour}", at(hour))
    assert look(clock, db, at(14, 30)) == [
        ("6 tasks", "09:00 Task 9\n10:00 Task 10\n11:00 Task 11\nand 3 more")
    ]


def test_reminders_can_be_moved_and_switched_off(db, settings):
    add(db, "Report", at(14))
    add(db, "Tax", deadline=DAY)
    settings.reminder_minutes = -1
    assert look(ReminderClock(), db, at(13, 55)) == []
    settings.reminder_minutes = 0
    settings.deadlines_reminded_on = DAY
    clock = ReminderClock()
    assert look(clock, db, at(13, 59)) == []
    assert look(clock, db, at(14)) == [("Report", "Starts now. Takes 1 h")]


def test_deadlines_once_a_day_in_working_hours(db, settings):
    add(db, "Tax", deadline=DAY)
    add(db, "Form", deadline=DAY + timedelta(days=1))
    add(db, "Later", deadline=DAY + timedelta(days=2))
    add(db, "Planned", at(20), deadline=DAY)
    assert look(ReminderClock(), db, at(8)) == []
    expected = ("Due soon and not planned yet", "Today: Tax\nTomorrow: Form")
    assert look(ReminderClock(), db, at(10)) == [expected]
    assert look(ReminderClock(), db, at(11)) == []


def test_reminder_settings(client):
    saved = client.get("/api/settings/").json()
    assert (saved["reminder_minutes"], saved["stays_in_tray"]) == (10, True)
    changes = {"reminder_minutes": -1, "stays_in_tray": False}
    saved = client.put("/api/settings/", json={**saved, **changes}).json()
    assert (saved["reminder_minutes"], saved["stays_in_tray"]) == (-1, False)


def test_task_with_its_own_time_and_again_at_the_start(db, settings):
    add(db, "Trip to the city", at(14), reminder_minutes=120)
    add(db, "Quiet", at(16), reminder_minutes=-1)
    clock = ReminderClock()
    assert look(clock, db, at(11, 59)) == []
    assert look(clock, db, at(12)) == [("Trip to the city", "Starts at 14:00, in 2 h. Takes 1 h")]
    assert look(clock, db, at(13, 50)) == []
    assert look(clock, db, at(14)) == [("Trip to the city", "Starts now. Takes 1 h")]
    assert look(clock, db, at(16)) == []


def test_own_time_works_with_the_usual_reminder_off(db, settings):
    settings.reminder_minutes = -1
    settings.reminds_at_start = False
    add(db, "Usual", at(14))
    add(db, "Flight", at(15, 0, DAY + timedelta(days=1)), reminder_minutes=1440)
    clock = ReminderClock()
    look(clock, db, at(13))
    assert look(clock, db, at(15)) == [("Flight", "Starts at Wed, Jan 16 15:00. Takes 1 h")]


def test_restart_does_not_repeat_a_reminder(db, settings):
    add(db, "Trip", at(14), reminder_minutes=120)
    assert look(ReminderClock(), db, at(12))
    assert look(ReminderClock(), db, at(12, 30)) == []
    add(db, "While closed", at(13), reminder_minutes=20)
    assert look(ReminderClock(), db, at(12, 45))[0][0] == "While closed"


def test_reminder_is_saved_with_the_task(client):
    task = client.post("/api/tasks/", json={"title": "Trip", "duration_minutes": 60, "reminder_minutes": 120}).json()
    assert task["reminder_minutes"] == 120
    task = client.put(f"/api/tasks/{task['id']}", json={"reminder_minutes": None}).json()
    assert task["reminder_minutes"] is None


def test_repeats_take_over_the_reminder(client):
    template = {"title": "Gym", "duration_minutes": 60, "time": "23:00", "recurrence_type": "daily"}
    client.post("/api/recurring-templates/", json={**template, "reminder_minutes": 60})
    week = client.get("/api/calendar/week").json()
    assert {task["reminder_minutes"] for task in week} == {60}
    exported = client.get("/api/data/export").json()
    assert exported["recurring"][0]["reminder_minutes"] == 60


def test_repeats_go_on_while_the_window_stays_closed(client, db):
    client.get("/api/settings/")
    template = {"title": "Gym", "duration_minutes": 60, "time": "18:00", "recurrence_type": "daily"}
    client.post("/api/recurring-templates/", json=template)
    client.get("/api/calendar/week")
    clock = ReminderClock()
    today = date.today()
    for offset in range(1, 40):
        moment = at(17, 50, today + timedelta(days=offset))
        assert [title for title, _ in look(clock, db, moment)] == ["Gym"], offset
    days = [task.start_time.date() for task in db.query(Task).all()]
    assert len(days) == len(set(days))


def test_deadlines_when_work_ends_at_midnight(db, settings):
    settings.work_end_time = time(0, 0)
    add(db, "Tax form", deadline=DAY)
    assert look(ReminderClock(), db, at(8, 59)) == []
    assert look(ReminderClock(), db, at(23, 30)) == [("Due soon and not planned yet", "Today: Tax form")]


def test_reminder_off_also_silences_the_deadline(db, settings):
    add(db, "Silent", deadline=DAY, reminder_minutes=-1)
    clock = ReminderClock()
    assert look(clock, db, at(12)) == []
    add(db, "Loud", deadline=DAY)
    assert look(clock, db, at(12, 1)) == [("Due soon and not planned yet", "Today: Loud")]
