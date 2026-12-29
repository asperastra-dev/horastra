import json
from datetime import date, datetime, time, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.main import app
from app.models.recurring_template import RecurringTemplate
from app.models.task import Task, TaskStatus

from .helpers import at, create_task, create_template, day, get_week


def import_file(client, **sections):
    data = {"version": 1, "exported_at": datetime.now().isoformat(), **sections}
    return client.post("/api/data/import", json=data)


def fill(client):
    create_task(client, "Later")
    done = create_task(client, "Finished", at(1, 14))
    client.put(f"/api/tasks/{done['id']}", json={"status": "done"})
    create_task(client, "Meeting", at(1, 16), is_fixed=True)
    create_template(client, recurrence_type="weekly",
                    recurrence_pattern={"days": [day(1).weekday()]})
    client.put("/api/settings/", json={
        "work_start_time": "08:00", "work_end_time": "17:30", "weekend_days": [5, 6]})
    client.post("/api/notes/", json={"text": "Studies in the morning"})
    get_week(client, day(1))


def snapshot(client):
    week = [(t["title"], t["status"], t["start_time"], t["is_fixed"],
             t["recurring_template_id"] is not None) for t in get_week(client, day(1))]
    backlog = [t["title"] for t in client.get("/api/tasks/?status=backlog").json()]
    templates = [t["title"] for t in client.get("/api/recurring-templates/").json()]
    settings = client.get("/api/settings/").json()
    notes = [n["text"] for n in client.get("/api/notes/").json()]
    return week, backlog, templates, settings, notes


def test_round_trip_restores_everything(client):
    fill(client)
    before = snapshot(client)
    exported = client.get("/api/data/export").json()

    for task in client.get("/api/tasks/").json():
        client.delete(f"/api/tasks/{task['id']}")
    create_task(client, "Junk")
    client.post("/api/notes/", json={"text": "Junk"})
    client.put("/api/settings/", json={
        "work_start_time": "01:00", "work_end_time": "02:00", "weekend_days": []})

    response = client.post("/api/data/import", json=exported)
    assert response.status_code == 200, response.text
    assert snapshot(client) == before


def test_only_sections_in_the_file_are_replaced(client):
    fill(client)
    exported = client.get("/api/data/export", params={
        "scheduled": False, "recurring": False, "settings": False}).json()
    assert set(exported) == {"version", "exported_at", "backlog"}

    before = snapshot(client)
    exported["backlog"][0]["title"] = "Changed"
    client.post("/api/data/import", json=exported)
    after = snapshot(client)
    assert after[1] == ["Changed"]
    assert (after[0], after[2], after[3]) == (before[0], before[2], before[3])


def test_bad_file_changes_nothing(client):
    fill(client)
    before = snapshot(client)
    exported = client.get("/api/data/export").json()
    exported["scheduled"][0]["duration_minutes"] = -5
    assert client.post("/api/data/import", json=exported).status_code == 422
    assert client.post("/api/data/import", json={"hello": 1}).status_code == 422
    assert snapshot(client) == before


def test_repeats_from_a_file_do_not_double_today(client):
    create_template(client, "Meds", "00:00", 5)
    create_template(client, "Meds", "23:50", 5)
    today = [task for task in get_week(client, day(0)) if task["start_time"][:10] == day(0).isoformat()]
    for task in today:
        client.put(f"/api/tasks/{task['id']}", json={"status": "done"})
    exported = client.get("/api/data/export", params={
        "backlog": False, "scheduled": False, "settings": False}).json()
    assert client.post("/api/data/import", json=exported).status_code == 200

    get_week(client, day(0))
    starts = [task["start_time"] for task in client.get("/api/tasks/").json()]
    assert len(starts) == len(set(starts))
    assert len(starts) == 2 * 28


def test_repeats_of_the_same_name_find_their_own_schedule(client):
    other = {"recurrence_type": "weekly", "recurrence_pattern": {"days": [day(1).weekday()]}}
    create_template(client, "Class", "09:00", **other)
    create_template(client, "Class", "09:00", recurrence_type="weekly",
                    recurrence_pattern={"days": [day(0).weekday()]})
    task = get_week(client, day(0))[0]
    client.put(f"/api/tasks/{task['id']}", json={"status": "done"})
    exported = client.get("/api/data/export", params={
        "backlog": False, "scheduled": False, "settings": False}).json()
    client.post("/api/data/import", json=exported)
    assert [t["status"] for t in get_week(client, day(0)) if t["start_time"][:10] == day(0).isoformat()] == ["done"]


@pytest.mark.parametrize("kind, pattern", [
    ("weekly", None), ("weekly", {"days": None}), ("weekly", {"days": []}), ("weekly", {"days": [7]}),
    ("weekly", {"days": [1, 1]}), ("weekly", {"days": ["Mon"]}), ("monthly", {"dates": [0]}),
])
def test_wrong_days_of_a_recurring_task_are_refused(client, kind, pattern):
    good = create_template(client, "Good")
    wrong = {"title": "Wrong", "time": "10:00", "duration_minutes": 30,
             "recurrence_type": kind, "recurrence_pattern": pattern}
    assert client.post("/api/recurring-templates/", json=wrong).status_code == 400
    assert client.put(f"/api/recurring-templates/{good['id']}", json=wrong).status_code == 400
    reply = import_file(client, recurring=[{"id": 1, **wrong}])
    assert reply.status_code == 422
    assert '"Wrong"' in reply.json()["detail"]
    assert [t["title"] for t in client.get("/api/recurring-templates/").json()] == ["Good"]


def test_calendar_loads_with_a_wrong_template_of_an_older_version(client, db):
    db.add(RecurringTemplate(title="Wrong", time=time(10), duration_minutes=30,
                             recurrence_type="weekly", recurrence_pattern={"days": None}))
    db.commit()
    assert get_week(client, day(0)) == []
    assert client.get("/api/data/export").status_code == 200
    [template] = client.get("/api/recurring-templates/").json()
    path = f"/api/recurring-templates/{template['id']}"
    assert client.put(path, json={"title": "Renamed"}).status_code == 200
    fixed = {"recurrence_type": "weekly", "recurrence_pattern": {"days": [day(1).weekday()]}}
    assert client.put(path, json=fixed).status_code == 200
    assert "Renamed" in [task["title"] for task in get_week(client, day(1))]


def record(title, hour, **extra):
    return {"title": title, "duration_minutes": 60, "status": "scheduled",
            "start_time": at(1, hour).isoformat(), "end_time": at(1, hour + 1).isoformat(), **extra}


def named(date, has_year):
    """As the messages write it: with the year only around New Year."""
    return f"{date:%b} {date.day}, {date.year}" if has_year else f"{date:%b} {date.day}"


def test_overlapping_tasks_of_a_file_go_to_the_backlog(client):
    template = {"id": 7, "title": "Lunch", "time": "12:00", "duration_minutes": 60, "recurrence_type": "daily"}
    reply = import_file(client, recurring=[template], scheduled=[
        record("Lunch", 12, recurring_template_id=7), record("Call", 12),
        record("First", 10), record("Second", 10), record("Fixed", 10, is_fixed=True),
    ]).json()
    moved, left_out = [message.split("\n") for message in reply["messages"]]
    slot = f"({day(1):%a}, {named(day(1), day(1).year != day(0).year)}, 10:00)"
    assert (moved[0].split(",")[0], moved[1:]) == ("Moved to the backlog", [f"First {slot}", f"Second {slot}"])
    assert (left_out[0].split(",")[0], left_out[1:]) == ("Left out", [f"Lunch {slot.replace('10:', '12:')}"])
    assert [t["title"] for t in get_week(client, day(1)) if t["start_time"][:10] == day(1).isoformat()] == [
        "Fixed", "Call"]
    backlog = client.get("/api/tasks/", params={"status": "backlog"}).json()
    assert {t["title"] for t in backlog} == {"First", "Second"}


def test_wrong_working_hours_of_a_file_are_left_out(client):
    client.put("/api/settings/", json={"work_start_time": "08:00", "work_end_time": "16:00"})
    wrong = {"work_start_time": "17:00", "work_end_time": "09:00", "weekend_days": [6]}
    [message] = import_file(client, settings=wrong).json()["messages"]
    assert "working hours" in message
    saved = client.get("/api/settings/").json()
    assert (saved["work_start_time"], saved["work_end_time"], saved["weekend_days"]) == ("08:00", "16:00", [6])


def test_moved_task_keeps_everything_but_its_time(client):
    details = {"description": "Bring papers", "not_before": day(1).isoformat(), "deadline": day(3).isoformat(),
               "reminder_minutes": 30}
    import_file(client, scheduled=[record("Fixed", 10, is_fixed=True), record("Visa", 10, **details)])
    [task] = client.get("/api/tasks/", params={"status": "backlog"}).json()
    assert {key: task[key] for key in details} == details
    assert (task["title"], task["duration_minutes"], task["start_time"]) == ("Visa", 60, None)


def test_same_file_twice_gives_the_same_data(client):
    fill(client)
    create_task(client, "Trip", at(2, 9), description="By train", not_before=day(1).isoformat(),
                deadline=day(4).isoformat(), reminder_minutes=45)
    exported = client.get("/api/data/export").json()
    exported["scheduled"].append(record("Clash", 16))

    def contents():
        data = client.get("/api/data/export").json()
        [template] = data["recurring"]
        for task in data["scheduled"]:
            assert task["recurring_template_id"] in (None, template["id"])
            task["recurring_template_id"] = task["recurring_template_id"] and "Gym"
        del template["id"], data["exported_at"]
        return data

    for sections in (["scheduled"], [key for key in exported if key != "version" and key != "exported_at"]):
        import_file(client, **{key: exported[key] for key in sections})
        first = contents()
        import_file(client, **{key: exported[key] for key in sections})
        assert contents() == first
    assert "Trip" in [task["title"] for task in first["scheduled"]]


def test_import_first_saves_what_it_replaces(client, backup_dir):
    fill(client)
    before = snapshot(client)
    reply = import_file(client, backlog=[], scheduled=[], recurring=[], notes=[]).json()
    assert client.get("/api/tasks/").json() == []
    [path] = backup_dir.iterdir()
    assert str(path) == reply["backup"]
    assert client.post("/api/data/import", json=json.loads(path.read_text(encoding="utf-8"))).status_code == 200
    assert snapshot(client) == before

    for _ in range(12):
        import_file(client, backlog=[])
    assert len(list(backup_dir.iterdir())) == 10


def test_nothing_is_imported_without_a_backup(client, backup_dir):
    create_task(client, "Mine")
    backup_dir.write_text("A file in the place of the folder")
    reply = import_file(client, backlog=[])
    assert reply.status_code == 500
    assert "Nothing was imported" in reply.json()["detail"]
    assert [task["title"] for task in client.get("/api/tasks/").json()] == ["Mine"]


def test_failure_in_the_middle_changes_nothing(db, monkeypatch):
    db.add(Task(title="Mine", duration_minutes=30, status=TaskStatus.BACKLOG))
    db.commit()
    engine = db.get_bind()

    def get_session():
        with Session(engine) as session:
            yield session

    def fail(session):
        session.flush()  # Everything is written, only the end is missing
        raise RuntimeError("The disk is full")

    monkeypatch.setitem(app.dependency_overrides, get_db, get_session)
    monkeypatch.setattr(Session, "commit", fail)
    client = TestClient(app, raise_server_exceptions=False)
    assert import_file(client, backlog=[], notes=["New"]).status_code == 500
    db.expire_all()
    assert [task.title for task in db.query(Task).all()] == ["Mine"]


@pytest.mark.parametrize("pattern, days, is_active", [(None, [0], False), ({"days": [9, 2, 2]}, [2], True)])
def test_copy_with_wrong_days_can_be_restored(client, db, pattern, days, is_active):
    db.add(RecurringTemplate(title="Wrong", time=time(10), duration_minutes=30, recurrence_type="weekly",
                             recurrence_pattern=pattern))
    db.commit()
    backup = import_file(client, recurring=[]).json()["backup"]
    with open(backup, encoding="utf-8") as file:
        assert client.post("/api/data/import", json=json.load(file)).status_code == 200
    [saved] = client.get("/api/recurring-templates/").json()
    assert (saved["title"], saved["recurrence_pattern"], saved["is_active"]) == ("Wrong", {"days": days}, is_active)


def test_odd_records_of_older_versions_are_put_right(client):
    template = {"id": 1, "title": "  ", "time": "18:00", "duration_minutes": 30, "recurrence_type": "daily"}
    reply = import_file(client, scheduled=[{**record(" Trip ", 10), "duration_minutes": 15}, record("   ", 14)],
                        recurring=[template])
    assert reply.status_code == 200, reply.text
    tasks = {task["title"]: task for task in get_week(client, day(1)) if not task["recurring_template_id"]}
    assert tasks["Trip"]["duration_minutes"] == 60  # As long as the calendar shows it
    assert "Untitled" in tasks
    [saved] = client.get("/api/recurring-templates/").json()
    assert saved["title"] == "Untitled"


LUNCH = {"id": 7, "title": "Lunch", "time": "12:00", "duration_minutes": 60, "recurrence_type": "daily"}


def get_backlog(client):
    return client.get("/api/tasks/", params={"status": "backlog"}).json()


@pytest.mark.parametrize("change, is_active", [
    ({"description": "With Eva"}, True), ({"reminder_minutes": 30}, True), ({"title": "Brunch"}, True),
    ({"deadline": day(2).isoformat()}, True), ({}, False),
])
def test_occurrence_that_would_not_come_back_goes_to_the_backlog(client, change, is_active):
    own = record("Lunch", 12, recurring_template_id=7, **{key: value for key, value in change.items() if key != "title"})
    own["title"] = change.get("title", "Lunch")
    file = {"recurring": [{**LUNCH, "is_active": is_active}], "backlog": [], "scheduled": [own, record("Call", 12)]}
    for _ in range(2):
        [message] = import_file(client, **file).json()["messages"]
        assert message.startswith("Moved to the backlog") and own["title"] in message
        [task] = get_backlog(client)
        assert {key: task[key] for key in change} == change

    # On its day again, it takes the place of the usual one and outlives an edit of the recurring task
    [call] = [t for t in get_week(client, day(1)) if t["title"] == "Call"]
    client.delete(f"/api/tasks/{call['id']}")
    [template] = client.get("/api/recurring-templates/").json()
    slot = {"status": "scheduled", "start_time": str(at(1, 12)), "end_time": str(at(1, 13))}
    assert client.put(f"/api/tasks/{task['id']}", json=slot).status_code == 200
    client.put(f"/api/recurring-templates/{template['id']}", json={"is_active": True})
    assert [t["id"] for t in get_week(client, day(1)) if t["start_time"][:10] == str(day(1))] == [task["id"]]


def test_task_of_a_file_is_not_taken_for_one_of_yours(client):
    create_task(client, "Call", minutes=60)
    file = [record("Meeting", 10, is_fixed=True), record("Call", 10), record("Call", 10)]
    [message] = import_file(client, scheduled=file).json()["messages"]
    assert (message.split(",")[0], message.count("Call (")) == ("Moved to the backlog", 2)
    [message] = import_file(client, scheduled=file).json()["messages"]
    assert message.startswith("Already in the backlog")
    assert [task["title"] for task in get_backlog(client)] == ["Call"] * 3

    changed = [file[0], {**file[1], "description": "About the car"}]
    import_file(client, scheduled=changed)
    assert len(get_backlog(client)) == 4  # Another version of the file, so nothing of it is lost


def test_times_in_the_messages_follow_the_chosen_format(client):
    file = {"version": 1, "exported_at": "2026-01-01T00:00:00",
            "scheduled": [record("A", 16, is_fixed=True), record("B", 16)]}
    for query, clock in (("", "16:00)"), ("?time_format=24h", "16:00)"), ("?time_format=12h", "04:00 PM)")):
        [message] = client.post(f"/api/data/import{query}", json={**file, "backlog": []}).json()["messages"]
        assert message.endswith(clock)


def test_impossible_dates_of_a_file_are_kept_and_named(client):
    limits = {"not_before": day(3).isoformat(), "deadline": day(2).isoformat()}
    done = {**record("Done", 8, **limits), "status": "done"}
    [message] = import_file(client, scheduled=[record("Visa", 10, **limits), record("Fine", 12), done]).json()["messages"]
    has_year = {day(2).year, day(3).year} != {day(0).year}
    dates = f"(from {named(day(3), has_year)}, due {named(day(2), has_year)})"
    assert message.split("\n")[1:] == [f"Visa {dates}"]
    [visa] = [task for task in client.get("/api/tasks/").json() if task["title"] == "Visa"]
    assert {key: visa[key] for key in limits} == limits


def test_empty_title_of_a_file_becomes_untitled(client):
    assert import_file(client, backlog=[{"title": "", "duration_minutes": 30, "status": "backlog"}]).status_code == 200
    assert [task["title"] for task in get_backlog(client)] == ["Untitled"]


def test_moved_task_is_known_after_a_restore_and_after_undo_of_a_delete(client):
    file = {"scheduled": [record("Meeting", 10, is_fixed=True), record("Call", 10)]}
    import_file(client, **file)
    exported = client.get("/api/data/export").json()
    assert client.post("/api/data/import", json=exported).status_code == 200
    [call] = get_backlog(client)
    client.delete(f"/api/tasks/{call['id']}")
    assert client.post("/api/tasks/", json=call).status_code == 201  # What Undo in the page does
    [message] = import_file(client, **file).json()["messages"]
    assert message.startswith("Already in the backlog")
    assert len(get_backlog(client)) == 1
    assert "import_key" not in client.get("/api/data/export").json()["scheduled"][0]


def test_template_ids_of_a_file_must_differ(client):
    create_task(client, "Mine")
    before = snapshot(client)
    reply = import_file(client, backlog=[], recurring=[{**LUNCH, "title": "First"}, {**LUNCH, "title": "Second"}])
    assert reply.status_code == 422
    assert all(part in reply.json()["detail"] for part in ("Nothing was imported", '"First"', '"Second"'))
    assert snapshot(client) == before


def test_tasks_without_their_template_in_the_file_are_named(client):
    done = {**record("Old", 8, recurring_template_id=9), "status": "done"}
    tasks = [record("Lunch", 12, recurring_template_id=7), record("Stray", 15, recurring_template_id=8), done]
    [message] = import_file(client, recurring=[LUNCH], scheduled=tasks).json()["messages"]
    lines = message.split("\n")
    assert lines[0].startswith("Imported as single tasks") and [line.split(" (")[0] for line in lines[1:]] == ["Stray", "Old"]
    assert import_file(client, scheduled=tasks[1:]).json()["messages"] == []  # A file with only a part is on purpose


@pytest.mark.parametrize("first, last", [("Z", "Z"), ("", "Z"), ("+05:00", "Z")])
def test_times_with_a_zone_become_local(client, first, last):
    start = datetime.combine(day(2), time(12)).astimezone()
    end = start + timedelta(hours=1)

    def write(moment, zone):
        if zone == "":
            return moment.strftime("%Y-%m-%dT%H:%M:%S")
        zones = {"Z": timezone.utc, "+05:00": timezone(timedelta(hours=5))}
        return moment.astimezone(zones[zone]).strftime("%Y-%m-%dT%H:%M:%S") + zone

    task = {**record("Trip", 1), "start_time": write(start, first), "end_time": write(end, last)}
    assert import_file(client, scheduled=[task, record("Other", 9)]).status_code == 200
    [trip] = [t for t in client.get("/api/tasks/").json() if t["title"] == "Trip"]
    assert (trip["start_time"], trip["end_time"], trip["duration_minutes"]) == (str(at(2, 12)), str(at(2, 13)), 60)


def test_odd_zones_are_refused_before_anything_is_replaced(client):
    create_task(client, "Mine")
    before = snapshot(client)
    far = {**record("Far", 1), "start_time": "0001-01-01T00:00:00+14:00", "end_time": "9999-12-31T23:59:59-12:00"}
    hours = {"work_start_time": "09:00Z", "work_end_time": "17:00", "weekend_days": []}
    for sections in ({"scheduled": [far]}, {"settings": hours}, {"recurring": [{**LUNCH, "time": "12:00+02:00"}]}):
        assert import_file(client, backlog=[], **sections).status_code == 422
    assert snapshot(client) == before


def test_year_is_named_when_it_is_not_this_one(client):
    this_year = date.today().year
    limits = {"not_before": f"{this_year + 1}-01-03", "deadline": f"{this_year}-12-31"}
    later = {**record("A", 10), "start_time": f"{this_year + 2}-03-04T10:00:00", "end_time": f"{this_year + 2}-03-04T11:00:00"}
    messages = import_file(client, backlog=[], scheduled=[
        record("Trip", 8, **limits), {**later, "is_fixed": True}, {**later, "title": "B"}]).json()["messages"]
    assert f", Mar 4, {this_year + 2}, 10:00)" in messages[0]
    assert messages[1].endswith(f"Trip (from Jan 3, {this_year + 1}, due Dec 31, {this_year})")


def import_scheduled_again(client, change_task=None):
    """Export only the scheduled and done tasks of a daily Gym at 10:00, import them, and return the day of the task."""
    template = create_template(client, "Gym", time="10:00")
    task = get_week(client, day(2))[0]
    for changes in (change_task, {"status": "done"}):
        assert not changes or client.put(f"/api/tasks/{task['id']}", json=changes).is_success
    params = {"backlog": False, "recurring": False, "settings": False}
    exported = client.get("/api/data/export", params=params).json()
    return template, exported["scheduled"]


@pytest.mark.parametrize("change", [{}, {"title": "Swimming"}, {"start_time": str(at(2, 7)), "end_time": str(at(2, 8))}])
def test_done_occurrence_is_not_created_again_after_importing_only_tasks(client, change):
    template, scheduled = import_scheduled_again(client, change)
    before = get_week(client, day(2))
    for _ in range(2):
        assert import_file(client, scheduled=scheduled).json()["messages"] == []
        after = get_week(client, day(2))
        assert [(t["title"], t["status"], t["start_time"]) for t in after] == [
            (t["title"], t["status"], t["start_time"]) for t in before]
        assert {t["recurring_template_id"] for t in after} == {template["id"]}


def test_tasks_of_another_calendar_do_not_join_a_recurring_task_by_its_number(client):
    template = create_template(client, "Gym", time="10:00")
    foreign = record("Dentist", 12, recurring_template_id=template["id"])
    [message] = import_file(client, scheduled=[foreign]).json()["messages"]
    assert message.startswith("Imported as single tasks") and "Dentist" in message
    [dentist] = [t for t in get_week(client, day(1)) if t["title"] == "Dentist"]
    assert dentist["recurring_template_id"] is None


def test_same_recurring_task_with_another_number_is_found(client):
    template = create_template(client, "Gym", time="12:00")
    done = {**record("Gym", 12, recurring_template_id=template["id"] + 5), "status": "done"}
    assert import_file(client, scheduled=[done]).json()["messages"] == []
    [gym] = [t for t in get_week(client, day(1)) if t["start_time"][:10] == str(day(1))]
    assert (gym["status"], gym["recurring_template_id"]) == ("done", template["id"])


def test_renamed_done_occurrence_stays_alone_when_the_recurring_tasks_are_imported(client):
    import_scheduled_again(client, {"title": "Swimming"})
    recurring = client.get("/api/data/export").json()["recurring"]
    import_file(client, recurring=recurring)
    assert [t["title"] for t in get_week(client, day(2)) if t["start_time"][:10] == str(day(2))] == ["Swimming"]


@pytest.mark.parametrize("status", ["scheduled", "done"])
def test_recurring_task_of_another_calendar_does_not_join_one_at_another_time(client, status):
    template = create_template(client, "Gym", time="10:00")
    foreign = {**record("Gym", 12, recurring_template_id=template["id"]), "status": status}
    [message] = import_file(client, scheduled=[foreign]).json()["messages"]
    assert message.startswith("Imported as single tasks") and "Gym" in message

    def get_day():
        week = get_week(client, day(1))
        return [(t["start_time"][11:16], t["recurring_template_id"]) for t in week if t["start_time"][:10] == str(day(1))]

    assert get_day() == [("10:00", template["id"]), ("12:00", None)]
    client.put(f"/api/recurring-templates/{template['id']}", json={"is_active": False})
    assert get_day() == [("12:00", None)]


def test_task_with_something_of_the_user_stays_single_without_proof(client):
    template = create_template(client, "Gym", time="12:00")
    own = record("Gym", 12, recurring_template_id=template["id"] + 5, description="Only address")
    assert import_file(client, scheduled=[own]).json()["messages"]
    client.put(f"/api/recurring-templates/{template['id']}", json={"is_active": False})
    assert [t["description"] for t in get_week(client, day(1))] == ["Only address"]


def test_renamed_done_task_is_found_after_the_recurring_tasks_got_new_numbers(client):
    _, scheduled = import_scheduled_again(client, {"title": "Swimming"})
    import_file(client, **{key: value for key, value in client.get("/api/data/export").json().items()
                           if key in ("scheduled", "recurring")})
    assert import_file(client, scheduled=scheduled).json()["messages"] == []
    assert [t["title"] for t in get_week(client, day(2)) if t["start_time"][:10] == str(day(2))] == ["Swimming"]
