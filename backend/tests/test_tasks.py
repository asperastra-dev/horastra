from sqlalchemy import StaticPool, create_engine, text

from app.db.database import add_missing_columns
from app.models.task import Task

from .helpers import FORMAT, at, create_task


def test_overlapping_task_is_rejected(client):
    create_task(client, "A", at(1, 10))
    detail = create_task(client, "B", at(1, 10, 30), expected=409)["detail"]
    assert detail == {
        "message": 'This time is taken by "A"',
        "start_time": at(1, 10).strftime(FORMAT),
        "end_time": at(1, 11).strftime(FORMAT),
    }
    create_task(client, "C", at(1, 11))


def test_changing_duration_moves_end_time(client):
    task = create_task(client, "A", at(1, 10))
    updated = client.put(f"/api/tasks/{task['id']}", json={"duration_minutes": 120}).json()
    assert updated["end_time"] == at(1, 12).strftime(FORMAT)


def test_changing_duration_checks_overlap(client):
    task = create_task(client, "A", at(1, 10))
    create_task(client, "B", at(1, 11))
    response = client.put(f"/api/tasks/{task['id']}", json={"duration_minutes": 90})
    assert response.status_code == 409


def test_done_and_back_keeps_the_slot(client):
    task = create_task(client, "A", at(1, 10))
    url = f"/api/tasks/{task['id']}"
    done = client.put(url, json={"status": "done"}).json()
    assert (done["status"], done["start_time"]) == ("done", task["start_time"])
    restored = client.put(url, json={"status": "scheduled"}).json()
    assert (restored["status"], restored["end_time"]) == ("scheduled", task["end_time"])


def test_moving_to_backlog_clears_times(client):
    task = create_task(client, "A", at(1, 10))
    updated = client.put(f"/api/tasks/{task['id']}", json={"status": "backlog"}).json()
    assert updated["start_time"] is None and updated["end_time"] is None


def test_description_can_be_cleared(client):
    task = create_task(client, "A", description="text")
    updated = client.put(f"/api/tasks/{task['id']}", json={"description": ""}).json()
    assert updated["description"] == ""


def test_older_database_gets_the_new_columns():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE tasks (id INTEGER PRIMARY KEY, title VARCHAR)"))
        connection.execute(text("INSERT INTO tasks (title) VALUES ('Old')"))
    add_missing_columns(engine, Task.__table__)
    add_missing_columns(engine, Task.__table__)
    with engine.begin() as connection:
        rows = connection.execute(text("SELECT title, not_before, deadline FROM tasks")).all()
    assert rows == [("Old", None, None)]
