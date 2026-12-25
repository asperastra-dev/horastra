import json
from datetime import date, datetime, time, timedelta

import pytest

from app.schemas.ai_commands import SchedulePlan
from app.services import ai_service
from app.services.ai_service import AIAgent, AIValidator

from .helpers import at, create_task, create_template, day, get_week


@pytest.fixture
def llm(monkeypatch):
    """Replace the LLM with canned replies; returns the messages it was sent."""
    calls = []
    ai_service._limit_replies.clear()

    def install(*replies):
        queue = list(replies)

        async def fake(self, messages):
            calls.append(messages)
            reply = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(reply, Exception):
                raise reply
            return reply if isinstance(reply, str) else json.dumps(reply)

        monkeypatch.setattr(AIAgent, "_call_llm", fake)
        return calls

    return install


def plan(*actions, **fields):
    return {"response_type": "plan", "actions": list(actions), **fields}


def create(title, start, minutes=60):
    return {
        "type": "create_task",
        "task": {
            "title": title,
            "duration_minutes": minutes,
            "status": "scheduled",
            "start_time": start.isoformat(),
        },
    }


def update(task, **changes):
    return {"type": "update_task", "task_id": task["id"], "set": changes}


def ask(client):
    return client.post("/api/ai/plan", json={"prompt": "do it"}).json()


def apply(client, *actions):
    return client.post("/api/ai/apply", json={"plan": plan(*actions)}).json()


def explain_to_model(db, *actions):
    result = AIValidator(db).validate_plan(SchedulePlan.model_validate(plan(*actions)))
    return "; ".join(error.message for error in result.errors)


def test_plan_and_apply(client, llm):
    llm(plan(create("X", at(1, 18))))
    response = ask(client)
    assert response["success"], response["error"]
    assert client.post("/api/ai/apply", json={"plan": response["plan"]}).json()["success"]
    assert [t["title"] for t in get_week(client, day(1))] == ["X"]


def test_model_gets_a_chance_to_fix_its_plan(client, llm):
    calls = llm("not json", plan(create("X", at(1, 18))))
    assert ask(client)["success"]
    assert len(calls) == 2


def test_two_new_tasks_cannot_share_a_slot(client):
    response = apply(client, create("X", at(1, 18)), create("Y", at(1, 18, 30)))
    assert not response["success"]
    assert response["error"].startswith('The time of "Y" is taken by "X" (')


def test_failed_plan_is_explained_without_technical_words(client, llm):
    create_task(client, "Meeting", at(1, 10))
    calls = llm(plan(create("X", at(1, 10))))
    error = ask(client)["error"]
    assert 'The time of "X" is taken by "Meeting"' in error and "start_time" not in error
    assert "Nearest free start_time" in calls[-1][-1]["content"]


def test_provider_error_is_shown_without_retries(client, llm):
    calls = llm(Exception("OpenAI API error: invalid key"))
    assert ask(client)["error"] == "OpenAI API error: invalid key"
    assert len(calls) == 1


def test_plan_may_swap_tasks(client):
    a = create_task(client, "A", at(1, 10))
    b = create_task(client, "B", at(1, 11))
    result = apply(client, update(a, start_time=at(1, 11).isoformat()),
                   update(b, start_time=at(1, 10).isoformat()))
    assert result["success"], result["error"]


def test_plan_may_reuse_a_freed_slot(client):
    a = create_task(client, "A", at(1, 10))
    result = apply(client, {"type": "delete_task", "task_id": a["id"]}, create("B", at(1, 10)))
    assert result["success"], result["error"]


def test_apply_rechecks_the_schedule(client):
    create_task(client, "Taken", at(1, 10))
    result = apply(client, create("X", at(1, 10)))
    assert not result["success"] and "Taken" in result["error"]
    assert "start_time" not in result["error"] and "new plan" in result["error"]
    assert len(client.get("/api/tasks/").json()) == 1


def test_fixed_task_cannot_be_moved(client):
    task = create_task(client, "Meeting", at(1, 10), is_fixed=True)
    assert "fixed" in apply(client, update(task, start_time=at(2, 10).isoformat()))["error"]
    assert "fixed" in apply(client, update(task, status="backlog"))["error"]
    assert apply(client, update(task, title="Standup"))["success"]


def test_past_task_can_be_renamed_and_finished_but_not_moved_back(client):
    task = create_task(client, "Old", at(-1, 10))
    assert apply(client, update(task, title="New"))["success"]
    assert not apply(client, update(task, start_time=at(-2, 10).isoformat()))["success"]
    assert apply(client, update(task, status="done"))["success"]


def test_recurring_template_can_be_replaced(client):
    template = create_template(client)
    get_week(client, day(1))
    result = apply(client, {"type": "delete_recurring", "template_id": template["id"]},
                   create("X", at(1, 10)))
    assert result["success"], result["error"]


def test_overlap_error_suggests_free_times(client, db):
    create_task(client, "Meeting", at(1, 10))
    error = explain_to_model(
        db,
        create("Report", at(1, 9), minutes=90),
        create("Shopping", at(1, 10), minutes=30),
    )
    # Report moves behind the meeting, and Shopping behind the moved report
    assert f"Nearest free start_time: {day(1)}T11:00:00" in error
    assert f"Nearest free start_time: {day(1)}T12:30:00" in error


def test_overlap_error_says_when_the_day_is_full(client, db):
    create_task(client, "Hackathon", at(1, 9), minutes=840)
    error = explain_to_model(db, create("Report", at(1, 9)))
    assert "No room for it left" in error


def choose(action, who):
    return {**action, "time_choice": who}


def test_taken_time_named_by_the_user_becomes_a_question(client, llm):
    create_task(client, "Meeting", at(1, 10))
    calls = llm(plan(choose(create("Gym", at(1, 10, 30)), "user")))
    answer = ask(client)["plan"]
    assert answer["response_type"] == "clarify" and answer["actions"] == []
    assert "'Meeting' takes 10:00-11:00. The nearest free time that day is 11:00" in answer["questions"][0]
    assert len(calls) == 1


def test_assistant_moves_its_own_choice_and_not_the_users(client, llm):
    llm(plan(create("Gym", at(1, 10)), create("Call", at(1, 10))), wishes({}, {"clock_words": "at 10"}))
    assert ask_starts(client, "gym, and a call at 10") == expect(at(1, 11, 15), at(1, 10))


def test_model_sees_the_free_time(client, llm):
    create_task(client, "Meeting", at(1, 10))
    calls = llm(plan(create("X", at(1, 18))))
    ask(client)
    assert f"tomorrow = {day(1)}, room for 4h of tasks, free: 09:00-10:00, 11:00-23:00" in calls[0][0]["content"]


def test_backlog_task_is_scheduled_and_not_copied(client):
    task = client.post("/api/tasks/", json={"title": "Report", "duration_minutes": 60}).json()
    error = apply(client, create("report", at(1, 9)))["error"]
    assert f"Use update_task with task_id {task['id']}" in error


def test_model_sees_tasks_and_dates_far_ahead(client, llm):
    create_task(client, "Conference", at(60, 10))
    create_template(client)
    calls = llm(plan(create("X", at(90, 18))))
    assert ask(client)["success"]
    prompt = calls[0][0]["content"]
    assert f"Conference [scheduled] 60m, {day(60)}T10:00" in prompt
    dates = prompt[prompt.index("This week:"):]
    assert dates.count("free:") >= 15
    assert f"= {day(13)}, room for 5h of tasks, free: " in dates


def snapshot(client):
    keys = ("title", "status", "start_time", "end_time", "duration_minutes", "recurring_template_id")
    tasks = client.get("/api/tasks/").json()
    return sorted([[task[key] for key in keys] for task in tasks], key=str)


def undo(client, reply, expected=204):
    response = client.post("/api/ai/undo", json={"undo_id": reply["undo_id"]})
    assert response.status_code == expected, response.text
    return response


def test_undo_restores_everything(client):
    moved = create_task(client, "Moved", at(1, 10))
    deleted = create_task(client, "Deleted", at(1, 12))
    gym = create_template(client, time="18:00")
    get_week(client, day(0))
    before = snapshot(client)
    template_names = lambda: [t["title"] for t in client.get("/api/recurring-templates/").json()]

    reply = apply(
        client,
        update(moved, start_time=at(2, 9).isoformat(), title="Renamed"),
        {"type": "delete_task", "task_id": deleted["id"]},
        {"type": "delete_recurring", "template_id": gym["id"]},
        {
            "type": "create_recurring",
            "template": {"title": "Yoga", "time": "07:00", "duration_minutes": 30, "days": ["Daily"]},
        },
        create("New", at(1, 15)),
    )
    assert reply["success"], reply["error"]
    get_week(client, day(0))  # Creates the yoga tasks
    assert snapshot(client) != before

    undo(client, reply)
    assert snapshot(client) == before
    assert template_names() == ["Gym"]
    undo(client, reply, expected=409)  # Only once


def test_undo_does_not_overwrite_later_changes(client):
    task = create_task(client, "Report", at(1, 10))
    reply = apply(client, update(task, start_time=at(1, 14).isoformat()))
    client.put(f"/api/tasks/{task['id']}", json={"title": "Edited"})
    assert "changed after" in undo(client, reply, expected=409).json()["detail"]
    assert client.get(f"/api/tasks/{task['id']}").json()["title"] == "Edited"


def test_undo_needs_the_old_slot(client):
    task = create_task(client, "Report", at(1, 10))
    reply = apply(client, update(task, start_time=at(1, 14).isoformat()))
    create_task(client, "Call", at(1, 10))
    assert "'Call' now takes" in undo(client, reply, expected=409).json()["detail"]


def test_undo_takes_the_slot_back_from_a_recurring_task(client):
    task = create_task(client, "Report", at(1, 10))
    create_template(client, time="10:00")
    reply = apply(client, update(task, start_time=at(1, 14).isoformat()))
    get_week(client, day(1))  # The free slot gets its occurrence
    undo(client, reply)
    at_ten = [t["title"] for t in client.get("/api/tasks/").json() if (t["start_time"] or "")[:16].replace("T", " ") == at(1, 10).strftime("%Y-%m-%d %H:%M")]
    assert at_ten == ["Report"]


def test_model_gets_the_conversation(client, llm):
    calls = llm(plan(create("Report", at(1, 18))))
    first = ask(client)["plan"]
    history = [{"prompt": "do it", "plan": first}]
    client.post("/api/ai/plan", json={"prompt": "later", "history": history})
    system, request, reply, follow_up = calls[1]
    assert request["content"] == "do it"
    assert json.loads(reply["content"])["actions"][0]["task"]["title"] == "Report"
    assert "not applied" in follow_up["content"] and follow_up["content"].endswith("later")

    history[0]["applied"] = True
    client.post("/api/ai/plan", json={"prompt": "later", "history": history})
    assert "was applied" in calls[2][3]["content"]


def move_to_day(task, when):
    return choose(update(task, start_time=when.isoformat()), "same")


def test_task_moved_to_another_day_keeps_its_time(client, llm):
    report = create_task(client, "Report", at(1, 18), minutes=90)
    llm(plan(move_to_day(report, at(2, 9))))  # The model made up another time
    action = ask(client)["plan"]["actions"][0]
    assert action["set"]["start_time"] == at(2, 18).isoformat()

    create_task(client, "Call", at(2, 17, 30), minutes=90)
    action = ask(client)["plan"]["actions"][0]
    assert action["set"]["start_time"] == at(2, 19).isoformat()
    assert action["reason"] == "18:00 is taken that day"


def test_two_tasks_moved_to_one_day_do_not_clash(client, llm):
    first = create_task(client, "First", at(1, 18))
    second = create_task(client, "Second", at(2, 18))
    llm(plan(move_to_day(first, at(3, 9)), move_to_day(second, at(3, 9))))
    actions = ask(client)["plan"]["actions"]
    assert [a["set"]["start_time"] for a in actions] == [at(3, 18).isoformat(), at(3, 19).isoformat()]


def test_summary_with_a_time_the_app_changed_is_dropped(client, llm):
    report = create_task(client, "Report", at(1, 18))
    llm(plan(move_to_day(report, at(2, 9)), summary="Moved Report to 09:00"))
    assert ask(client)["plan"]["summary"] is None


def test_date_must_match_the_named_weekday(client, llm):
    monday = date.today() + timedelta(days=7 - date.today().weekday())
    wrong, right = (
        {**create("Report", datetime.combine(day, time(10))), "weekday": "Monday"}
        for day in (monday + timedelta(days=8), monday)
    )
    calls = llm(plan(wrong), plan(right))
    assert ask(client)["plan"]["actions"][0]["task"]["start_time"].startswith(monday.isoformat())
    assert "is a Tuesday, not a Monday" in calls[1][-1]["content"]


def test_shift_within_the_day_is_left_alone(client, llm):
    report = create_task(client, "Report", at(1, 18))
    llm(plan(move_to_day(report, at(1, 17))))
    assert ask(client)["plan"]["actions"][0]["set"]["start_time"] == at(1, 17).isoformat()


def test_task_stays_in_the_backlog_until_its_first_day(client, llm):
    task = create_task(client, "Pick up the prize", not_before=day(12).isoformat())
    calls = llm(plan(choose(update(task, status="scheduled", start_time=at(2, 14).isoformat()), "user")))
    answer = ask(client)["plan"]
    assert f"not_before {day(12)}" in calls[0][0]["content"]
    assert "stays in the backlog" in answer["warnings"][0]
    assert client.post("/api/ai/apply", json={"plan": answer}).json()["success"]
    saved = client.get(f"/api/tasks/{task['id']}").json()
    assert (saved["status"], saved["not_before"]) == ("backlog", day(12).isoformat())

    in_time = choose(update(task, status="scheduled", start_time=at(12, 14).isoformat()), "assistant")
    llm(plan(in_time))
    assert ask(client)["plan"]["warnings"] == []
    assert apply(client, in_time)["success"]


def test_model_must_keep_the_deadline(client, llm):
    task = create_task(client, "Exam form", deadline=day(3).isoformat())
    late, early = (
        choose(update(task, status="scheduled", start_time=at(n, 14).isoformat()), "assistant")
        for n in (4, 2)
    )
    calls = llm(plan(late), plan(early))
    assert ask(client)["plan"]["actions"][0]["set"]["start_time"] == at(2, 14).isoformat()
    assert f"must be done by {day(3)}" in calls[1][-1]["content"]


def test_user_hears_about_skipped_backlog_tasks(client, llm):
    tasks = [create_task(client, name) for name in "ABCD"]
    llm(plan(*(
        choose(update(task, status="scheduled", start_time=at(1, 10 + i).isoformat()), "assistant")
        for i, task in enumerate(tasks[:3])
    )))
    assert ask(client)["plan"]["warnings"] == ["Not planned: D."]


def test_wrong_weekday_does_not_fail_the_plan(client, llm):
    wrong = {**create("Report", at(1, 18)), "weekday": day(3).strftime("%A")}
    calls = llm(plan(wrong))
    assert ask(client)["success"]
    assert len(calls) == 3


def test_schema_errors_are_short(client, llm):
    calls = llm({"response_type": "plan", "actions": [{"type": "update_task", "task_id": 1, "task": {}}] * 9})
    ask(client)
    assert "actions.0.update_task.set: Field required" in calls[1][-1]["content"]
    assert len(calls[1][-1]["content"]) < 700


def test_limits_written_in_the_same_action_count(client):
    action = choose(create("Exam form", at(5, 10)), "assistant")
    action["task"]["deadline"] = day(3).isoformat()
    assert "must be done by" in apply(client, action)["error"]
    action["task"]["deadline"] = day(-300).isoformat()
    assert "is in the past" in apply(client, action)["error"]


def test_assistant_remembers_and_forgets(client, llm):
    calls = llm(plan({"type": "remember", "note": "Studies in the morning"}))
    reply = client.post("/api/ai/apply", json={"plan": ask(client)["plan"]}).json()
    assert reply["success"], reply["error"]
    [note] = client.get("/api/notes/").json()
    assert note["text"] == "Studies in the morning"

    assert "Already remembered" in ask(client)["error"]
    assert f"ID {note['id']}: Studies in the morning" in calls[1][0]["content"]

    forget = {"type": "forget", "note_id": note["id"]}
    llm(plan(forget))
    assert ask(client)["plan"]["actions"][0]["note"] == "Studies in the morning"
    forgotten = apply(client, forget)
    assert client.get("/api/notes/").json() == []
    undo(client, forgotten)
    assert client.get("/api/notes/").json() == [note]
    undo(client, reply)
    assert client.get("/api/notes/").json() == []


def test_limits_in_a_title_are_found_before_planning(client, llm):
    task = create_task(client, "Pick up the prize after the 4th")
    found = {"tasks": [{"id": task["id"], "not_before": day(12).isoformat(), "deadline": "null"}]}
    early = choose(update(task, status="scheduled", start_time=at(2, 14).isoformat()), "assistant")
    calls = llm(found, plan(early))
    answer = ask(client)["plan"]
    assert len(calls) == 2
    assert f"not_before {day(12)}" in calls[1][0]["content"]
    assert answer["actions"][0]["set"]["not_before"] == day(12).isoformat()
    assert "stays in the backlog" in answer["warnings"][0]

    ask(client)
    assert len(calls) == 3  # The texts did not change, so the limits are still known


def test_unusable_reply_about_limits_is_ignored(client, llm):
    create_task(client, "Read 10 pages")
    llm("nonsense", plan(create("X", at(1, 18))))
    assert ask(client)["success"]


def test_left_out_task_keeps_the_limits_from_its_title(client, llm):
    tasks = [create_task(client, name) for name in "ABC"]
    prize = create_task(client, "Prize after the 4th")
    limits = {"tasks": [{"id": prize["id"], "not_before": day(12).isoformat()}]}
    llm(limits, plan(*(
        choose(update(task, status="scheduled", start_time=at(1, 10 + i).isoformat()), "assistant")
        for i, task in enumerate(tasks)
    )))
    answer = ask(client)["plan"]
    assert len(answer["warnings"]) == 1 and "stays in the backlog" in answer["warnings"][0]
    assert client.post("/api/ai/apply", json={"plan": answer}).json()["success"]
    assert client.get(f"/api/tasks/{prize['id']}").json()["not_before"] == day(12).isoformat()


def test_full_day_names_are_accepted(client):
    template = {"title": "Gym", "time": "09:00", "duration_minutes": 60, "days": ["Monday", "wednesday"]}
    assert apply(client, {"type": "create_recurring", "template": template})["success"]
    [saved] = client.get("/api/recurring-templates/").json()
    assert saved["recurrence_pattern"] == {"days": [0, 2]}


def tasks_at(*starts, minutes=60):
    return [choose(create(f"Task {n}", start, minutes), "user") for n, start in enumerate(starts, 1)]


def wishes(*tasks, later="from tomorrow"):
    return {"tasks": [{"n": n, **wish} for n, wish in enumerate(tasks, 1)], "later_start_words": later}


def ask_starts(client, prompt="plan my backlog"):
    answer = client.post("/api/ai/plan", json={"prompt": f"{prompt} from tomorrow"}).json()["plan"]
    return [action["task"]["start_time"][:16] for action in answer["actions"]]


def expect(*starts):
    return [f"{start:%Y-%m-%dT%H:%M}" for start in starts]


def test_days_are_filled_one_after_another(client, llm):
    calls = llm(plan(*tasks_at(at(1, 9), at(2, 9), at(3, 9), at(4, 9), minutes=120), summary="One a day"),
                wishes({}, {}, {}, {}))
    # 5 hours a day: two tasks of 2 hours, with a break in between
    assert ask_starts(client) == expect(at(1, 9), at(1, 11, 15), at(2, 9), at(2, 11, 15))
    assert len(calls) == 2


def test_packing_goes_around_lunch_and_other_tasks(client, llm):
    template = {"title": "Lunch", "duration_minutes": 60, "time": "13:00", "recurrence_type": "daily"}
    client.post("/api/recurring-templates/", json={**template, "is_fixed": True})
    create_task(client, "Meeting", at(1, 9))
    llm(plan(*tasks_at(at(1, 9), at(1, 9), at(1, 13))), wishes({}, {}, {}))
    # The hour before lunch needs no break, the meeting does
    assert ask_starts(client) == expect(at(1, 10, 15), at(1, 11, 30), at(1, 14))


def test_words_of_the_user_are_followed(client, llm):
    llm(plan(*tasks_at(at(1, 9), at(2, 15), at(3, 9), at(3, 9))), wishes(
        {}, {"clock_words": "at 15:00"}, {"day_words": "on Friday"}, {"part_words": "in the evening", "part_of_day": "evening"},
    ))
    starts = ask_starts(client, "A, B at 15:00, C on Friday, D in the evening")
    assert starts == expect(at(1, 9), at(2, 15), at(3, 9), at(1, 17))


def test_invented_words_do_not_count(client, llm):
    llm(plan(*tasks_at(at(1, 9), at(2, 9))), wishes({"day_words": "on Monday"}, {"clock_words": "09:00"}))
    assert ask_starts(client) == expect(at(1, 9), at(1, 10, 15))


def test_days_off_and_date_limits_are_respected(client, llm):
    client.put("/api/settings/", json={
        "work_start_time": "09:00", "work_end_time": "23:00", "weekend_days": [day(2).weekday()],
    })
    actions = tasks_at(at(1, 9), at(1, 9), at(5, 9), at(6, 9), minutes=180)
    actions[2]["task"]["not_before"] = day(5).isoformat()
    actions[3]["task"]["deadline"] = day(1).isoformat()
    llm(plan(*actions), wishes({}, {}, {}, {}))
    # The last one has to be done tomorrow, so the others wait
    assert ask_starts(client) == expect(at(3, 9), at(4, 9), at(5, 9), at(1, 9))


def test_unusable_wishes_leave_named_times_alone(client, llm):
    llm(plan(*tasks_at(at(1, 9), at(2, 9))), "not json")
    assert ask_starts(client) == expect(at(1, 9), at(2, 9))


def test_plan_starts_today_unless_told_otherwise(client, llm):
    client.put("/api/settings/", json={
        "work_start_time": "00:00", "work_end_time": "23:59", "weekend_days": [],
    })
    llm(plan(*tasks_at(at(3, 9), at(4, 9), minutes=1)), wishes({}, {}, later="this week"))
    earliest = datetime.now() + timedelta(minutes=30)
    assert datetime.fromisoformat(ask_starts(client)[0]) <= earliest


def test_habits_choose_the_part_of_the_day(client, llm):
    client.post("/api/notes/", json={"text": "Errands after lunch"})
    habits = {"habits": [{"type": "wish", "part_of_day": "afternoon", "tasks": [2]}]}
    calls = llm(plan(*tasks_at(at(1, 9), at(1, 10))), wishes({}, {}), habits)
    assert ask_starts(client) == expect(at(1, 9), at(1, 13))
    assert "Errands after lunch" in calls[2][-1]["content"]


def test_habit_gives_way_when_its_part_of_the_day_is_full(client, llm):
    client.post("/api/notes/", json={"text": "Hard work in the morning, nothing before 10:00"})
    habits = {"habits": [
        {"type": "wish", "part_of_day": "morning", "tasks": [1, 2]},
        {"type": "rule", "tasks": [], "earliest_time": "10:00", "latest_time": "null"},
    ]}
    llm(plan(*tasks_at(at(1, 9), at(2, 9), minutes=150)), wishes({}, {}), habits)
    assert ask_starts(client) == expect(at(1, 10), at(1, 12, 45))


def reminders(client):
    return {task["title"]: task["reminder_minutes"] for task in client.get("/api/tasks/").json()}


def test_assistant_sets_and_resets_reminders(client, llm):
    trip = create_task(client, "Trip", at(1, 10))
    action = create("Dentist", at(1, 14))
    action["task"]["reminder_minutes"] = 120
    calls = llm(plan(update(trip, reminder_minutes=1440), action))
    reply = client.post("/api/ai/apply", json={"plan": ask(client)["plan"]}).json()
    assert reminders(client) == {"Trip": 1440, "Dentist": 120}

    ask(client)
    assert "Trip [scheduled] 60m" in calls[1][0]["content"] and "reminder_minutes 1440" in calls[1][0]["content"]
    second = apply(client, update(trip, reminder_minutes="usual"))
    assert reminders(client)["Trip"] is None
    undo(client, second)
    assert reminders(client)["Trip"] == 1440
    undo(client, reply)
    assert reminders(client) == {"Trip": None}


def test_reminder_of_a_recurring_task(client):
    gym = create_template(client, time="18:00")
    get_week(client, day(1))
    template = lambda: client.get(f"/api/recurring-templates/{gym['id']}").json()["reminder_minutes"]
    reply = apply(client, {"type": "update_recurring", "template_id": gym["id"], "set": {"reminder_minutes": 60}})
    assert reply["success"], reply["error"]
    assert template() == 60
    tomorrow = [t for t in client.get("/api/tasks/").json() if t["start_time"][:10] == day(1).isoformat()]
    assert [task["reminder_minutes"] for task in tomorrow] == [60]
    undo(client, reply)
    assert template() is None
    assert set(reminders(client).values()) == {None}
    missing = {"type": "update_recurring", "template_id": 999, "set": {"reminder_minutes": 60}}
    assert "does not exist" in apply(client, missing)["error"]


def remind_gym(client, gym, minutes=60):
    action = {"type": "update_recurring", "template_id": gym["id"], "set": {"reminder_minutes": minutes}}
    return apply(client, action)


def test_undo_reaches_repeats_created_later(client):
    gym = create_template(client, time="18:00", reminder_minutes=10)
    get_week(client, day(0))
    reply = remind_gym(client, gym)
    get_week(client, day(35))
    assert 60 in {task["reminder_minutes"] for task in get_week(client, day(35))}
    undo(client, reply)
    assert {task["reminder_minutes"] for task in client.get("/api/tasks/").json()} == {10}


def test_undo_of_a_reminder_keeps_what_the_user_did_with_the_repeats(client):
    gym = create_template(client, time="00:00", minutes=5, reminder_minutes=10)
    today, first, second, third, *_ = get_week(client, day(0))
    reply = remind_gym(client, gym)
    client.put(f"/api/tasks/{today['id']}", json={"status": "done"})
    client.put(f"/api/tasks/{first['id']}", json={"status": "done"})
    client.delete(f"/api/tasks/{second['id']}")
    client.put(f"/api/tasks/{third['id']}", json={"reminder_minutes": 30})
    undo(client, reply)
    tasks = {task["id"]: task for task in client.get("/api/tasks/").json()}
    assert [(tasks[t["id"]]["status"], tasks[t["id"]]["reminder_minutes"]) for t in (today, first, third)] == [
        ("done", 10), ("done", 10), ("scheduled", 30)]
    assert second["id"] not in tasks

    reply = remind_gym(client, gym)
    remind_gym(client, gym, 120)
    undo(client, reply, expected=409)


def test_undo_of_a_deleted_recurring_task_after_finishing_one(client):
    gym = create_template(client, time="00:00", minutes=5)
    today = get_week(client, day(0))[0]
    reply = apply(client, {"type": "delete_recurring", "template_id": gym["id"]})
    client.put(f"/api/tasks/{today['id']}", json={"status": "done"})
    undo(client, reply)
    tasks = client.get("/api/tasks/").json()
    assert len(tasks) == 28
    assert [task["status"] for task in tasks].count("done") == 1
    assert None not in {task["recurring_template_id"] for task in tasks}
