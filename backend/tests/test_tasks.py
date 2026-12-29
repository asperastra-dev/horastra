from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import StaticPool, create_engine, text
from sqlalchemy.orm import Session

from app.db.database import Base, add_missing_columns, get_db
from app.main import app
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


def test_simultaneous_requests_cannot_take_one_slot_twice(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)

    def get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = get_session
    try:
        client = TestClient(app)
        movable = [create_task(client, f"Move {n}")["id"] for n in range(1, 9)]
        with ThreadPoolExecutor(max_workers=3) as pool:
            for offset, task_id in enumerate(movable, 1):
                slot = {"status": "scheduled", "start_time": str(at(offset, 9)), "end_time": str(at(offset, 10))}
                new = {"title": "New", "duration_minutes": 60, **slot}
                planned = {"type": "create_task", "task": {**new, "title": "AI", "start_time": at(offset, 9).isoformat()}}
                del planned["task"]["end_time"]
                start = Barrier(3)

                def send(method, path, body):
                    start.wait(timeout=5)
                    return client.request(method, path, json=body)

                created, moved, applied = pool.map(send, *zip(
                    ("POST", "/api/tasks/", new),
                    ("PUT", f"/api/tasks/{task_id}", slot),
                    ("POST", "/api/ai/apply", {"plan": {"actions": [planned]}}),
                ))
                done = [created.status_code == 201, moved.status_code == 200, applied.json()["success"]]
                assert done.count(True) == 1, (offset, done)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_length_and_end_agree(client):
    task = create_task(client, "A", at(1, 10))
    body = {"title": "B", "duration_minutes": 120, "status": "scheduled",
            "start_time": str(at(1, 11)), "end_time": str(at(1, 12))}
    assert client.post("/api/tasks/", json=body).json()["end_time"] == str(at(1, 13))
    moved = client.put(f"/api/tasks/{task['id']}", json={"start_time": str(at(2, 9)), "end_time": str(at(2, 12))})
    assert moved.json()["end_time"] == str(at(2, 10))
    longer = client.put(f"/api/tasks/{task['id']}", json={"end_time": str(at(2, 11))})
    assert longer.json()["duration_minutes"] == 120


@pytest.mark.parametrize("change", [
    {"title": None}, {"title": "  "}, {"duration_minutes": None}, {"status": None}, {"is_fixed": None}])
def test_required_fields_cannot_be_emptied(client, change):
    task = create_task(client, "A")
    assert client.put(f"/api/tasks/{task['id']}", json=change).status_code == 422
    assert client.get(f"/api/tasks/{task['id']}").json()["title"] == "A"


def test_length_of_a_done_task_matches_its_times(client):
    task = create_task(client, "A", at(1, 11), status="done")
    create_task(client, "B", at(1, 12))  # A done task may cover it
    url = f"/api/tasks/{task['id']}"

    def change(**fields):
        saved = client.put(url, json=fields).json()
        return saved["duration_minutes"], saved["start_time"], saved["end_time"]

    assert change(status="done", duration_minutes=80, end_time=str(at(1, 12))) == (80, str(at(1, 11)), str(at(1, 12, 20)))
    assert change(end_time=str(at(1, 11, 45))) == (45, str(at(1, 11)), str(at(1, 11, 45)))
    assert change(title="C") == (45, str(at(1, 11)), str(at(1, 11, 45)))
    assert client.put(url, json={"end_time": str(at(1, 10))}).status_code == 400
