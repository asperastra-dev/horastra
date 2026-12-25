from .helpers import at, create_task, create_template, day, get_week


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
