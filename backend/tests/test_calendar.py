from datetime import time

import pytest

from app.models.settings import Settings

from .helpers import at, create_task, create_template, day, get_week


def titles(tasks):
    return [task["title"] for task in tasks]


def test_current_week_starts_at_monday_midnight(client):
    monday = -day(0).weekday()
    create_task(client, "Monday early", at(monday, 0))
    create_task(client, "Next monday early", at(monday + 7, 0))
    assert titles(client.get("/api/calendar/week").json()) == ["Monday early"]


def test_week_starts_with_the_end_of_a_sunday_task(client):
    monday = 7 - day(0).weekday()
    create_task(client, "Late", at(monday - 1, 23), 120)
    assert titles(get_week(client, day(monday))) == ["Late"]


def test_done_tasks_stay_in_the_week(client):
    task = create_task(client, "A", at(1, 10))
    client.put(f"/api/tasks/{task['id']}", json={"status": "done"})
    assert [t["status"] for t in get_week(client, day(1))] == ["done"]


def test_daily_template_fills_each_day_once(client):
    create_template(client)
    assert len(get_week(client, day(1))) == 7
    assert len(get_week(client, day(1))) == 7


def test_weekly_and_monthly_patterns(client):
    target = day(3)
    create_template(client, "W", "08:00", recurrence_type="weekly",
                    recurrence_pattern={"days": [target.weekday()]})
    create_template(client, "M", "12:00", recurrence_type="monthly",
                    recurrence_pattern={"dates": [target.day]})
    week = get_week(client, day(1))
    assert titles(week) == ["W", "M"]
    assert {t["start_time"][:10] for t in week} == {target.isoformat()}


def test_recurring_task_skips_a_taken_slot(client):
    busy = create_task(client, "Busy", at(2, 10, 30))
    template = create_template(client)
    assert template["conflict_dates"] == [day(2).isoformat()]

    gym_days = {t["start_time"][:10] for t in get_week(client, day(1)) if t["title"] == "Gym"}
    assert len(gym_days) == 6 and day(2).isoformat() not in gym_days

    client.delete(f"/api/tasks/{busy['id']}")
    assert titles(get_week(client, day(1))) == ["Gym"] * 7


def test_two_templates_do_not_overlap(client):
    create_template(client, "First")
    create_template(client, "Second", "10:30")
    assert set(titles(get_week(client, day(1)))) == {"First"}


def test_changing_template_time_does_not_duplicate_today(client):
    template = create_template(client, time="10:00")
    get_week(client, day(0))
    client.put(f"/api/recurring-templates/{template['id']}", json={"time": "15:00"})
    starts = [t["start_time"] for t in get_week(client, day(0))]
    assert len(starts) == 7
    assert starts[0].endswith("10:00:00") and starts[1].endswith("15:00:00")


def test_deleting_template_keeps_today(client):
    template = create_template(client)
    get_week(client, day(0))
    assert client.delete(f"/api/recurring-templates/{template['id']}").status_code == 204
    assert [t["start_time"][:10] for t in get_week(client, day(0))] == [day(0).isoformat()]


def test_changed_tasks_are_named_before_a_deletion(client):
    template = create_template(client)
    path = f"/api/recurring-templates/{template['id']}"
    today, moved, renamed, done, *_ = get_week(client, day(0))
    assert client.get(f"{path}/changed-tasks").json() == []

    new_time = {"start_time": f"{at(1, 12)}", "end_time": f"{at(1, 13)}"}
    client.put(f"/api/tasks/{moved['id']}", json=new_time)
    client.put(f"/api/tasks/{renamed['id']}", json={"title": "Gym with Sam"})
    client.put(f"/api/tasks/{done['id']}", json={"title": "Ran", "status": "done"})
    client.put(f"/api/tasks/{today['id']}", json={"title": "Stays"})  # Today is never deleted
    changed = client.get(f"{path}/changed-tasks").json()
    assert [(t["title"], t["start_time"]) for t in changed] == [("Gym", f"{at(1, 12)}"), ("Gym with Sam", f"{at(2, 10)}")]

    client.post(f"{path}/toggle")
    left = {task["id"] for task in client.get("/api/tasks/").json()}
    assert not left & {task["id"] for task in changed}
    assert client.get(f"{path}/changed-tasks").json() == []


def test_changed_tasks_of_a_missing_template(client):
    assert client.get("/api/recurring-templates/99/changed-tasks").status_code == 404


def test_settings_left_out_are_kept(client):
    settings = client.get("/api/settings/").json()
    assert (settings["daily_task_hours"], settings["is_set_up"]) == (5, False)
    hours = {"work_start_time": "08:00", "work_end_time": "20:00", "weekend_days": [6]}
    client.put("/api/settings/", json={**hours, "daily_task_hours": 3, "is_set_up": True})
    saved = client.put("/api/settings/", json=hours).json()
    assert (saved["daily_task_hours"], saved["is_set_up"]) == (3, True)


def test_task_until_midnight_stays_in_its_week(client):
    monday = 7 - day(0).weekday()
    create_task(client, "Exact", at(monday - 1, 23), 60)
    assert get_week(client, day(monday)) == []


@pytest.mark.parametrize("start, end, expected", [
    ("09:00", "17:30", 200), ("09:00", "00:00", 200), ("17:00", "09:00", 400), ("09:00", "09:00", 400),
])
def test_working_hours_end_after_they_start(client, start, end, expected):
    hours = {"work_start_time": start, "work_end_time": end}
    assert client.put("/api/settings/", json=hours).status_code == expected


def test_wrong_hours_of_an_older_version_do_not_block_other_settings(client, db):
    db.add(Settings(id=1, work_start_time=time(17, 0), work_end_time=time(9, 0)))
    db.commit()
    hours = {"work_start_time": "17:00", "work_end_time": "09:00"}
    assert client.put("/api/settings/", json={**hours, "stays_in_tray": False}).status_code == 200


def test_editing_a_paused_template_keeps_the_pause(client):
    template = create_template(client, description="Take water")
    client.post(f"/api/recurring-templates/{template['id']}/toggle")
    client.put(f"/api/recurring-templates/{template['id']}", json={"title": "Run", "description": ""})
    [saved] = client.get("/api/recurring-templates/").json()
    assert (saved["title"], saved["description"], saved["is_active"]) == ("Run", "", False)


def test_template_needs_a_real_title(client):
    template = create_template(client, title="  Gym ")
    assert template["title"] == "Gym"
    path = f"/api/recurring-templates/{template['id']}"
    assert client.put(path, json={"title": "   "}).status_code == 422
