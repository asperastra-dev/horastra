from datetime import date, datetime, time, timedelta

FORMAT = "%Y-%m-%d %H:%M:%S"


def day(offset: int) -> date:
    return date.today() + timedelta(days=offset)


def at(offset: int, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day(offset), time(hour, minute))


def create_task(client, title, start=None, minutes=60, expected=201, **extra):
    body = {"title": title, "duration_minutes": minutes, **extra}
    if start is not None:
        body.update(
            status="scheduled",
            start_time=start.strftime(FORMAT),
            end_time=(start + timedelta(minutes=minutes)).strftime(FORMAT),
        )
    response = client.post("/api/tasks/", json=body)
    assert response.status_code == expected, response.text
    return response.json()


def create_template(client, title="Gym", time="10:00", minutes=60, **extra):
    body = {
        "title": title,
        "time": time,
        "duration_minutes": minutes,
        "recurrence_type": "daily",
        **extra,
    }
    response = client.post("/api/recurring-templates/", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def get_week(client, start):
    response = client.get("/api/calendar/week", params={"start_date": start.isoformat()})
    assert response.status_code == 200, response.text
    return response.json()
