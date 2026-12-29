import json
from datetime import date, datetime, time, timedelta

import pytest

from app.models.recurring_template import RecurringTemplate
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


def ask(client, prompt="do it"):
    return client.post("/api/ai/plan", json={"prompt": prompt}).json()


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


def test_a_weekday_changed_to_fit_a_doubtful_date_is_named(client, llm):
    action = create("Report", at(3, 14))
    first, second = ({**action, "weekday": f"{named:%A}"} for named in (day(1), day(3)))
    llm(plan(first), plan(second))
    [warning] = ask(client)["plan"]["warnings"]
    assert warning == f"Check the day of 'Report': it is planned for {day(3):%A}, but the assistant spoke of {day(1):%A}."

    llm(plan(first), plan({**create("Report", at(1, 14)), "weekday": f"{day(1):%A}"}))
    assert ask(client)["plan"]["warnings"] == []


def test_wrong_weekday_does_not_fail_the_plan(client, llm):
    wrong = {**create("Report", at(1, 18)), "weekday": day(3).strftime("%A")}
    calls = llm(plan(wrong))
    answer = ask(client)
    assert answer["success"]
    assert len(calls) == 3
    [warning] = answer["plan"]["warnings"]
    assert warning.startswith("Check the day of 'Report'") and day(3).strftime("%A") in warning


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


def test_tasks_stay_spread_as_the_user_asked(client, llm):
    replies = plan(*tasks_at(at(1, 10), at(2, 10), at(3, 10))), {**wishes({}, {}, {}), "spread_words": "one a day"}
    llm(*replies)
    assert ask_starts(client, "plan A, B and C, one a day") == expect(at(1, 9), at(2, 9), at(3, 9))
    llm(*replies)  # Nobody said it, so the days are filled as usual
    assert ask_starts(client) == expect(at(1, 9), at(1, 10, 15), at(1, 11, 30))


def test_one_a_day_leaves_days_off_free(client, llm):
    client.put("/api/settings/", json={
        "work_start_time": "09:00", "work_end_time": "23:00", "weekend_days": [day(2).weekday(), day(3).weekday()],
    })
    llm(plan(*tasks_at(at(1, 10), at(2, 10), at(3, 10))), {**wishes({}, {}, {}), "spread_words": "one a day"})
    assert ask_starts(client, "one a day") == expect(at(1, 9), at(4, 9), at(5, 9))


def test_one_a_day_counts_tasks_with_a_named_time(client, llm):
    said = wishes({}, {"clock_words": "at 15:00", "day_words": "on Friday"}, {})
    llm(plan(*tasks_at(at(1, 10), at(2, 15), at(3, 10))), {**said, "spread_words": "one a day"})
    starts = ask_starts(client, "A, B on Friday at 15:00, C, one a day")
    assert starts == expect(at(1, 9), at(2, 15), at(3, 9))


@pytest.mark.parametrize("words, minutes, second, warnings", [
    ("an hour between them", 60, (11, 0), 0), ("without breaks", 0, (10, 0), 0),
    ("a nap between them", "a nap", (10, 15), 1), ("a year between them", 999, (10, 15), 1),
    ("invented", 60, (10, 15), 0),
])
def test_breaks_of_the_user_are_followed(client, llm, words, minutes, second, warnings):
    llm(plan(*tasks_at(at(1, 9), at(1, 10))), {**wishes({}, {}), "break_words": words, "break_minutes": minutes})
    message = "A and B from tomorrow" + (f", {words}" if words != "invented" else "")
    answer = ask(client, message)["plan"]
    assert [a["task"]["start_time"][:16] for a in answer["actions"]] == expect(at(1, 9), at(1, *second))
    assert len(answer["warnings"]) == warnings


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


def test_tasks_after_something_else_keep_their_time(client, llm):
    # A small model finds the words, but not for every task that they are about
    said = {**wishes({"clock_words": "at 15:00"}, {}, {}), "order_words": "then"}
    replies = plan(*tasks_at(at(1, 15), at(1, 17), at(1, 18, 15))), said
    llm(*replies)
    assert ask_starts(client, "A at 15:00, then B and C") == expect(at(1, 15), at(1, 17), at(1, 18, 15))
    llm(*replies)  # Invented words change nothing
    assert ask_starts(client, "A at 15:00, B and C") == expect(at(1, 15), at(1, 9), at(1, 10, 15))


def test_a_taken_time_after_something_else_goes_back_to_the_model(client, llm):
    create_task(client, "Meeting", at(1, 17))
    words = {**wishes({"clock_words": "at 15:00"}, {}), "order_words": "then"}
    calls = llm(plan(*tasks_at(at(1, 15), at(1, 17))), words, plan(*tasks_at(at(1, 15), at(1, 18))), words)
    assert ask_starts(client, "A at 15:00, then B") == expect(at(1, 15), at(1, 18))
    assert len(calls) == 4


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


def test_old_plan_leaves_a_new_task_alone(client):
    """SQLite would give the new task the number of the deleted one."""
    old = create_task(client, "Old")
    client.delete(f"/api/tasks/{old['id']}")
    create_task(client, "New")
    assert not apply(client, {"type": "delete_task", "task_id": old["id"]})["success"]
    assert [task["title"] for task in client.get("/api/tasks/").json()] == ["New"]


def test_old_plan_leaves_imported_tasks_alone(client):
    old = create_task(client, "Old")
    exported = client.get("/api/data/export").json()
    client.post("/api/data/import", json=exported)
    assert not apply(client, update(old, title="Changed"))["success"]
    assert [task["title"] for task in client.get("/api/tasks/").json()] == ["Old"]


def test_undo_leaves_a_new_note_alone(client):
    applied = apply(client, {"type": "remember", "note": "Morning"})
    [note] = client.get("/api/notes/").json()
    client.delete(f"/api/notes/{note['id']}")
    new = client.post("/api/notes/", json={"text": "Evening"}).json()
    client.post("/api/ai/undo", json={"undo_id": applied["undo_id"]})
    assert client.get("/api/notes/").json() == [new]


def test_free_time_when_work_ends_at_midnight(client, db, llm):
    hours = {"work_start_time": "09:00", "work_end_time": "00:00"}
    assert client.put("/api/settings/", json=hours).status_code == 200
    assert AIValidator(db).find_free_gaps(day(1)) == [(at(1, 9), at(2, 0))]
    calls = llm(plan(create("X", at(1, 23))))
    assert ask(client)["success"]
    assert "free: 09:00-24:00" in calls[0][0]["content"]


def test_two_updates_of_one_task_are_checked_together(client):
    task = create_task(client, "A", minutes=30)
    create_task(client, "B", at(2, 11))
    longer, moved = update(task, duration_minutes=120), update(task, start_time=at(2, 10).isoformat())
    assert not apply(client, longer, moved)["success"]
    saved = client.get(f"/api/tasks/{task['id']}").json()
    assert (saved["duration_minutes"], saved["start_time"]) == (30, None)

    assert apply(client, longer, update(task, start_time=at(2, 9).isoformat()))["success"]
    assert [t["title"] for t in get_week(client, day(2))] == ["A", "B"]


def test_later_update_of_a_task_wins(client):
    task = create_task(client, "A", at(1, 9))
    to_backlog = update(task, status="backlog", title="A2")
    move = update(task, start_time=at(2, 9).isoformat())
    assert apply(client, to_backlog, move)["success"]
    saved = client.get(f"/api/tasks/{task['id']}").json()
    assert (saved["title"], saved["status"], saved["start_time"]) == ("A2", "scheduled", str(at(2, 9)))
    assert apply(client, move, to_backlog)["success"]
    assert client.get(f"/api/tasks/{task['id']}").json()["status"] == "backlog"


def test_new_limits_count_for_the_time_a_task_has(client):
    task = create_task(client, "Course", at(2, 10))
    assert not apply(client, update(task, not_before=day(3).isoformat()))["success"]
    assert not apply(client, update(task, deadline=day(1).isoformat()))["success"]
    assert apply(client, update(task, deadline=day(2).isoformat()))["success"]
    # Both at once are fine
    assert apply(client, update(task, not_before=day(4).isoformat(), deadline=day(5).isoformat(),
                                start_time=at(4, 10).isoformat()))["success"]


def test_first_day_after_the_deadline_is_refused(client):
    limits = {"not_before": day(4).isoformat(), "deadline": day(2).isoformat()}
    action = {"type": "create_task", "task": {"title": "X", "duration_minutes": 20, **limits}}
    result = apply(client, action)
    assert not result["success"]
    assert "first day after its deadline" in result["error"]


def test_impossible_limits_from_a_title_do_not_block_the_plan(client, llm):
    task = create_task(client, "Report 5")
    found = {"tasks": [{"id": task["id"], "not_before": day(5).isoformat(), "deadline": day(2).isoformat()}]}
    llm(found, plan(update(task, start_time=at(1, 10).isoformat())))
    reply = ask(client)
    assert reply["success"], reply
    assert reply["plan"]["actions"][0]["set"]["not_before"] is None


def test_single_task_leaves_a_day_off_unless_the_user_named_it(client, llm):
    client.put("/api/settings/", json={
        "work_start_time": "09:00", "work_end_time": "17:00", "weekend_days": [day(2).weekday()]})
    llm(plan(create("Reading", at(2, 11))), wishes({}))
    start = ask(client)["plan"]["actions"][0]["task"]["start_time"]
    assert datetime.fromisoformat(start).weekday() != day(2).weekday()

    llm(plan(create("Reading", at(2, 11))), wishes({"day_words": "do it"}))
    start = ask(client)["plan"]["actions"][0]["task"]["start_time"]
    assert datetime.fromisoformat(start).date() == day(2)


def test_undo_keeps_a_note_the_user_changed(client):
    applied = apply(client, {"type": "remember", "note": "Morning"})
    [note] = client.get("/api/notes/").json()
    client.put(f"/api/notes/{note['id']}", json={"text": "Evening"})
    assert client.post("/api/ai/undo", json={"undo_id": applied["undo_id"]}).status_code == 204
    assert [n["text"] for n in client.get("/api/notes/").json()] == ["Evening"]


def test_undo_of_a_part_of_a_plan_works_once(client):
    keep, change = create_task(client, "Keep", at(1, 9)), create_task(client, "Change")
    applied = apply(client, update(change, start_time=at(1, 10).isoformat()))  # The page leaves out unticked changes
    assert client.post("/api/ai/undo", json={"undo_id": applied["undo_id"]}).status_code == 204
    again = client.post("/api/ai/undo", json={"undo_id": applied["undo_id"]})
    assert (again.status_code, again.json()["detail"]) == (409, "This plan can no longer be undone")
    assert client.get(f"/api/tasks/{change['id']}").json()["status"] == "backlog"
    assert client.get(f"/api/tasks/{keep['id']}").json()["start_time"] == str(at(1, 9))


def test_undo_joined_updates(client):
    task = create_task(client, "A", at(1, 9), minutes=30)
    applied = apply(client, update(task, duration_minutes=90), update(task, start_time=at(2, 9).isoformat()))
    client.post("/api/ai/undo", json={"undo_id": applied["undo_id"]})
    saved = client.get(f"/api/tasks/{task['id']}").json()
    assert (saved["duration_minutes"], saved["start_time"]) == (30, str(at(1, 9)))


def test_task_until_midnight_leaves_the_next_day_free(client, llm):
    client.put("/api/settings/", json={"work_start_time": "09:00", "work_end_time": "00:00"})
    llm(plan({**create("Late", at(1, 23, 30), 30), "time_choice": "user"}))
    reply = ask(client)
    assert reply["success"], reply
    assert apply(client, *reply["plan"]["actions"])["success"]
    [late] = get_week(client, day(1))
    assert (late["start_time"], late["end_time"]) == (str(at(1, 23, 30)), str(at(2, 0)))
    assert apply(client, create("Early", at(2, 0), 30))["success"]
    assert not apply(client, create("Clash", at(1, 23, 45), 30))["success"]


def test_day_off_named_by_the_user_stays(client, llm):
    client.put("/api/settings/", json={
        "work_start_time": "09:00", "work_end_time": "17:00", "weekend_days": [day(2).weekday()]})
    calls = llm(plan({**create("Reading", at(2, 11)), "time_choice": "user"}))
    start = ask(client)["plan"]["actions"][0]["task"]["start_time"]
    assert datetime.fromisoformat(start) == at(2, 11)
    assert len(calls) == 1  # A named time needs no second question


def test_plan_names_the_taken_days_of_a_new_recurring_task(client, llm):
    create_template(client, "Lunch", time="13:00")
    get_week(client, day(0))
    training = {"type": "create_recurring", "template": {
        "title": "Training", "time": "13:00", "duration_minutes": 30, "days": ["Daily"]}}
    llm(plan(training))
    [warning] = ask(client)["plan"]["warnings"]
    assert warning.startswith("'Training' will be skipped on 28 of its 28 days")

    [lunch] = client.get("/api/recurring-templates/").json()
    llm(plan({"type": "delete_recurring", "template_id": lunch["id"]}, training))
    [warning] = ask(client)["plan"]["warnings"]
    assert "on 1 of its 28 days" in warning  # Today's lunch stays

    training["template"]["time"] = "15:00"
    llm(plan(training))
    assert ask(client)["plan"]["warnings"] == []


def test_plan_names_changed_tasks_of_a_deleted_recurring_task(client, llm):
    gym = create_template(client)
    task = get_week(client, day(1))[0]
    llm(plan({"type": "delete_recurring", "template_id": gym["id"]}))
    assert ask(client)["plan"]["warnings"] == []

    client.put(f"/api/tasks/{task['id']}", json={"title": "Gym with Sam"})
    llm(plan({"type": "delete_recurring", "template_id": gym["id"]}))
    [warning] = ask(client)["plan"]["warnings"]
    assert warning == (
        "Deleting 'Gym' also deletes tasks that you have changed: "
        f"Gym with Sam ({day(1):%a, %b} {day(1).day})."
    )


def test_move_to_another_day_keeps_the_time_nobody_named(client, llm):
    task = create_task(client, "Reading", at(1, 18))
    move = {**update(task, start_time=at(2, 9).isoformat()), "time_choice": "user"}

    def get_start(*replies):
        calls = llm(plan(move), *replies)
        return datetime.fromisoformat(ask(client)["plan"]["actions"][0]["set"]["start_time"]), len(calls)

    assert get_start(wishes({}))[0] == at(2, 18)
    assert get_start(wishes({"clock_words": "do it"}))[0] == at(2, 9)  # The words are in the message
    assert get_start(wishes({"part_words": "do it"}))[0] == at(2, 9)
    assert get_start(wishes({"shift_words": "do it", "shift_minutes": -120}))[0] == at(2, 16)  # From 18:00
    assert get_start(wishes({"shift_words": "earlier", "shift_minutes": -120}))[0] == at(2, 18)
    assert get_start(wishes({"clock_words": "at nine"}))[0] == at(2, 18)  # Made up
    assert get_start("no answer")[0] == at(2, 9)  # In doubt the plan stays, the user sees it before applying


def move_reading(client, llm, start, *replies, prompt="Move it, an hour earlier", choice="user"):
    """Move a task from the first start to the second and return what the plan makes of it, and the warnings."""
    task = create_task(client, "Reading", start[0])
    llm(plan({**update(task, start_time=start[1].isoformat()), "time_choice": choice}), *replies)
    reply = ask(client, prompt)
    assert reply["success"], reply
    return datetime.fromisoformat(reply["plan"]["actions"][0]["set"]["start_time"]), reply["plan"]["warnings"]


SHIFT = {"shift_words": "an hour earlier", "shift_minutes": -60}


@pytest.mark.parametrize("number", [1, "1", "Reading", "reading ", None])
def test_shift_counts_when_the_model_names_the_task_in_another_way(client, llm, number):
    reply = {"tasks": [{"n": number, **SHIFT}]}
    assert move_reading(client, llm, (at(1, 18), at(2, 8)), reply) == (at(2, 17), [])


def test_row_about_another_task_does_not_count(client, llm):
    reply = {"tasks": [{"n": 1, **SHIFT}, {"n": 2, "clock_words": "Move it"}]}
    assert move_reading(client, llm, (at(1, 18), at(2, 8)), reply) == (at(2, 17), [])


def test_shift_counts_when_the_model_left_the_old_time(client, llm):
    assert move_reading(client, llm, (at(1, 18), at(2, 18)), wishes(SHIFT)) == (at(2, 17), [])


def test_question_about_a_move_is_asked_again(client, llm):
    bad = {"tasks": [{"n": 1, "shift_words": "an hour earlier", "shift_minutes": "an hour"}]}
    assert move_reading(client, llm, (at(1, 18), at(2, 8)), bad, wishes(SHIFT)) == (at(2, 17), [])


def test_doubt_about_the_time_of_a_move_is_shown(client, llm):
    start, [warning] = move_reading(client, llm, (at(1, 18), at(2, 8)), "no answer")
    assert start == at(2, 8)
    assert warning.startswith("Check the time of 'Reading'")


def test_titles_tell_two_moves_apart(client, llm):
    other = create_task(client, "Sport", at(1, 15))
    second = {**update(other, start_time=at(2, 6).isoformat()), "time_choice": "user"}
    reply = {"tasks": [{"n": "Sport", **SHIFT}, {"n": "Something", **SHIFT}]}
    task = create_task(client, "Reading", at(1, 18))
    llm(plan({**update(task, start_time=at(2, 8).isoformat()), "time_choice": "user"}, second), reply)
    answer = ask(client, "Move them, Sport an hour earlier")["plan"]
    assert [action["set"]["start_time"] for action in answer["actions"]] == [
        at(2, 8).isoformat(), at(2, 14).isoformat()]
    [warning] = answer["warnings"]
    assert "'Reading'" in warning


@pytest.mark.parametrize("old, planned, minutes, expected", [
    (at(1, 0, 30), at(3, 23, 30), -60, at(3, 23, 30)),  # The model did the sum, the named day stays
    (at(1, 0, 30), at(3, 8), -60, at(2, 23, 30)),
    (at(1, 23, 30), at(4, 0, 30), 60, at(4, 0, 30)),
    (at(1, 23, 30), at(3, 9), 60, at(4, 0, 30)),
])
def test_shift_past_midnight_is_named(client, llm, old, planned, minutes, expected):
    words = "an hour later" if minutes > 0 else "an hour earlier"
    shift = {"shift_words": words, "shift_minutes": minutes}
    start, [warning] = move_reading(client, llm, (old, planned), wishes(shift), prompt=f"Move it, {words}")
    assert start == expected
    assert warning.startswith("Check the day of 'Reading'")
    assert f"{expected:%a, %b} {expected.day}" in warning


@pytest.mark.parametrize("pattern", [{"days": 3}, {"days": None}, {}, None, [1], "Mon"])
def test_wrong_template_of_an_older_version_does_not_stop_the_assistant(client, db, llm, pattern):
    db.add(RecurringTemplate(title="Wrong", time=time(12, 30), duration_minutes=30,
                             recurrence_type="weekly", recurrence_pattern=pattern))
    db.commit()
    llm(plan(create("A", at(1, 9))))
    reply = ask(client)
    assert reply["success"], reply


@pytest.mark.parametrize("number", [0, 7, "Sport"])
def test_row_about_an_unknown_task_leaves_a_warning(client, llm, number):
    start, [warning] = move_reading(client, llm, (at(1, 18), at(2, 18)), {"tasks": [{"n": number, **SHIFT}]})
    assert start == at(2, 18)
    assert warning.startswith("Check the time of 'Reading'")


LONGER = "на шесть с половиной часов позже"


@pytest.mark.parametrize("row", [
    {"shift_words": LONGER, "shift_minutes": 195}, {"shift_words": LONGER}, {"shift_minutes": 390},
    {"shift_words": "половиной часов позже", "shift_minutes": 30}, {"shift_words": "позже"}, {"clock_words": LONGER},
    {"clock_words": LONGER, "shift_words": LONGER, "shift_minutes": -390},
    {"shift_words": "six and a half hours later", "shift_minutes": 390},
])
@pytest.mark.parametrize("planned, choice", [((2, 12, 30), "user"), ((2, 9), "user"), ((2, 9), "same"), ((1, 11), "user")])
def test_the_app_does_the_sum_of_a_shift(client, llm, row, planned, choice):
    start, warnings = move_reading(
        client, llm, (at(1, 9), at(*planned)), wishes(row), prompt=f"Перенеси Reading {LONGER}", choice=choice)
    assert (start, warnings) == (at(planned[0], 15, 30), [])


@pytest.mark.parametrize("row", [{"shift_minutes": 45}, {}])
def test_incomplete_answer_about_a_shift_is_shown(client, llm, row):
    start, [warning] = move_reading(
        client, llm, (at(1, 9), at(2, 15, 30)), wishes(row), prompt=f"Перенеси Reading {LONGER}")
    assert start == at(2, 15, 30)
    assert "not sure" in warning


def test_shift_in_a_language_the_app_cannot_read_is_shown(client, llm):
    words = "o tri hodiny neskôr"
    start, [warning] = move_reading(
        client, llm, (at(1, 9), at(2, 9)), wishes({"shift_words": words, "shift_minutes": 95}), prompt=words)
    assert start == at(2, 10, 35)
    assert warning == "Check the time of 'Reading': the assistant took the shift for 1 h 35 min later."


@pytest.mark.parametrize("words, minutes", [
    ("на день позже", None), ("на день позже", 1440), ("на день позже", 0), ("a week later", 10080), (None, 0), (None, None),
])
def test_days_do_not_shift_the_clock(client, llm, words, minutes):
    row = {"shift_words": words, "shift_minutes": minutes}
    prompt = f"Reading {words or 'to Friday'}"
    assert move_reading(client, llm, (at(1, 18), at(2, 9)), wishes(row), prompt=prompt) == (at(2, 18), [])


def test_shift_of_one_task_does_not_touch_another(client, llm):
    sport, call = create_task(client, "Sport", at(1, 18)), create_task(client, "Call", at(1, 12))
    llm(plan({**update(sport, start_time=at(3, 18).isoformat()), "time_choice": "same"},
             {**update(call, start_time=at(1, 9).isoformat()), "time_choice": "user"}),
        {"tasks": [{"n": 1}, {"n": 2, **SHIFT}]})
    answer = ask(client, "Sport to another day at the same time, Call an hour earlier")["plan"]
    assert [a["set"]["start_time"] for a in answer["actions"]] == [at(3, 18).isoformat(), at(1, 11).isoformat()]
    assert answer["warnings"] == []


@pytest.mark.parametrize("planned, day_text, expected", [
    ((4, 23, 30), 4, (3, 23, 30)), ((3, 23, 30), 4, (3, 23, 30)), ((4, 8), 4, (3, 23, 30)),  # The named day decides
    ((1, 8), None, (0, 23, 30)),  # Stays on its day
])
@pytest.mark.parametrize("is_iso", [True, False])
def test_named_day_decides_about_a_shift_past_midnight(client, llm, planned, day_text, expected, is_iso):
    if expected[0] == 0 and datetime.now() > at(0, 23, 0):
        pytest.skip("The time would be in the past")
    name = "" if day_text is None else str(day(day_text)) if is_iso else f"{day(day_text).day} числа"
    start, [warning] = move_reading(
        client, llm, (at(1, 0, 30), at(*planned)), wishes({"shift_words": "на час раньше", "shift_minutes": -60}),
        prompt=f"Перенеси Reading {name} на час раньше")
    assert start == at(*expected)
    first, last = day(expected[0]), day(expected[0] + 1)
    assert f"from {first:%a, %b} {first.day} to {last:%a, %b} {last.day}" in warning


def delete_report(client):
    task = create_task(client, "Report", at(2, 11))
    return apply(client, {"type": "delete_task", "task_id": task["id"]})["undo_id"]


def undo_by_id(client, undo_id):
    return client.post("/api/ai/undo", json={"undo_id": undo_id})


def test_undo_ends_with_an_import_but_not_with_a_failed_one(client):
    file = {"version": 1, "exported_at": "2026-01-01T00:00:00", "scheduled": []}
    undo_id = delete_report(client)
    assert client.post("/api/data/import", json={**file, "scheduled": [{}]}).status_code == 422
    assert undo_by_id(client, undo_id).status_code == 204
    undo_id = delete_report(client) if not get_week(client, day(2)) else apply(
        client, {"type": "delete_task", "task_id": get_week(client, day(2))[0]["id"]})["undo_id"]
    assert client.post("/api/data/import", json=file).status_code == 200
    assert undo_by_id(client, undo_id).status_code == 409


def test_undo_takes_only_an_unchanged_occurrence_out_of_the_way(client):
    undo_id = delete_report(client)
    create_template(client, "Meeting", time="11:00")
    [meeting] = [t for t in get_week(client, day(2)) if t["start_time"] == str(at(2, 11))]
    client.put(f"/api/tasks/{meeting['id']}", json={"description": "Only address"})
    reply = undo_by_id(client, undo_id)
    assert (reply.status_code, "'Meeting' now takes the time" in reply.json()["detail"]) == (409, True)
    client.put(f"/api/tasks/{meeting['id']}", json={"description": ""})
    assert undo_by_id(client, undo_id).status_code == 204
    assert [t["title"] for t in get_week(client, day(2)) if t["start_time"] == str(at(2, 11))] == ["Report"]


def test_undo_of_a_new_recurring_task_keeps_what_the_user_wrote_into_it(client):
    applied = apply(client, {"type": "create_recurring", "template": {
        "title": "Gym", "time": "11:00", "duration_minutes": 60, "days": ["Daily"]}})
    task = get_week(client, day(2))[-1]
    client.put(f"/api/tasks/{task['id']}", json={"description": "Bring shoes"})
    assert undo_by_id(client, applied["undo_id"]).status_code == 409
    assert client.get(f"/api/tasks/{task['id']}").json()["description"] == "Bring shoes"
    client.put(f"/api/tasks/{task['id']}", json={"description": None})
    assert undo_by_id(client, applied["undo_id"]).status_code == 204
    assert get_week(client, day(2)) == []


HOUR_EARLIER = {"shift_words": "на час раньше", "shift_minutes": -60}
TWO_HOURS_LATER = {"shift_words": "на два часа позже", "shift_minutes": 120}


def plan_moves(client, llm, message, tasks, *replies, history=()):
    """Move tasks from the first start to the second. Returns the new starts, the warnings and the number of questions."""
    created = [create_task(client, title, old) for title, old, *_ in tasks]
    calls = llm(plan(*[
        {**update(task, start_time=new.isoformat()), "time_choice": (*choice, "user")[0]}
        for task, (_, _, new, *choice) in zip(created, tasks)
    ]), *replies)
    earlier = [
        {"prompt": text, "applied": False, "plan": plan(update(created[0], start_time=start.isoformat()))}
        for text, start in history
    ]
    reply = client.post("/api/ai/plan", json={"prompt": message, "history": earlier}).json()
    assert reply["success"], reply
    starts = [datetime.fromisoformat(action["set"]["start_time"]) for action in reply["plan"]["actions"]]
    return starts, reply["plan"]["warnings"], len(calls) - 1


GYM_AND_CALL = [("Gym", at(1, 18), at(3, 17)), ("Call", at(1, 10), at(2, 12))]
BOTH_SHIFTS = f"Перенеси Gym на {day(3)} на час раньше, а Call на {day(2)} на два часа позже"


@pytest.mark.parametrize("gym_rows", [
    [], [{"n": 1}], [{"n": 1, **HOUR_EARLIER}, {"n": "Gym", **TWO_HOURS_LATER}],
    [{"n": 1, **HOUR_EARLIER}, {"n": 1, "clock_words": "Gym"}],
])
@pytest.mark.parametrize("choice", ["user", "same"])
def test_shift_that_no_row_explains_is_asked_about_and_shown(client, llm, gym_rows, choice):
    tasks = [(*GYM_AND_CALL[0], choice), GYM_AND_CALL[1]]
    reply = {"tasks": [*gym_rows, {"n": 2, **TWO_HOURS_LATER}]}
    starts, [warning], questions = plan_moves(client, llm, BOTH_SHIFTS, tasks, reply)
    assert (starts, questions) == ([at(3, 17), at(2, 12)], 2)
    assert "'Gym'" in warning


def test_second_answer_about_a_missing_shift_counts(client, llm):
    tasks = [("Gym", at(1, 18), at(3, 9)), GYM_AND_CALL[1]]
    second = {"n": 2, **TWO_HOURS_LATER}
    replies = {"tasks": [{"n": 1}, second]}, {"tasks": [{"n": 1, **HOUR_EARLIER}, second]}
    assert plan_moves(client, llm, BOTH_SHIFTS, tasks, *replies) == ([at(3, 17), at(2, 12)], [], 2)


def test_equal_rows_about_a_task_are_one(client, llm):
    rows = [{"n": 1, **HOUR_EARLIER}, {"n": "Gym", **HOUR_EARLIER}, {"n": 1}, {"n": 2, **TWO_HOURS_LATER}]
    assert plan_moves(client, llm, BOTH_SHIFTS, GYM_AND_CALL, {"tasks": rows}) == ([at(3, 17), at(2, 12)], [], 1)


def test_shifts_of_two_tasks_mixed_up_are_shown(client, llm):
    reply = {"tasks": [{"n": 1, **TWO_HOURS_LATER}, {"n": 2, **HOUR_EARLIER}]}
    starts, warnings, questions = plan_moves(client, llm, BOTH_SHIFTS, GYM_AND_CALL, reply)
    assert (len(warnings), questions) == (2, 2)


def test_task_that_only_changes_its_day_needs_no_warning_beside_a_shift(client, llm):
    tasks = [("Gym", at(1, 18), at(3, 9)), GYM_AND_CALL[1]]
    message = f"Gym на {day(3)}, а Call на {day(2)} на два часа позже"
    reply = {"tasks": [{"n": 1}, {"n": 2, **TWO_HOURS_LATER}]}
    assert plan_moves(client, llm, message, tasks, reply) == ([at(3, 18), at(2, 12)], [], 1)


@pytest.mark.parametrize("day_words, start", [
    (None, (3, 23, 30)), (f"на {day(3)}", (2, 23, 30)),  # The model says that the date is about the train
])
@pytest.mark.parametrize("is_first", [True, False])
def test_date_of_another_task_does_not_move_a_shift_past_midnight(client, llm, day_words, start, is_first):
    tasks = [("Train", at(4, 0, 30), at(3, 23, 30)), ("Call", at(1, 12), at(3, 14))]
    rows = [{**HOUR_EARLIER, "day_words": day_words}, {"clock_words": "в 14:00"}]
    message = [f"Train {day_words or ''} на час раньше", f"Call на {day(3)} в 14:00"]
    if not is_first:
        tasks, rows, message = tasks[::-1], rows[::-1], message[::-1]
    reply = {"tasks": [{"n": n, **row} for n, row in enumerate(rows, 1)]}
    starts, [warning], _ = plan_moves(client, llm, ", а ".join(message), tasks, reply)
    assert starts[0 if is_first else 1] == at(*start)
    assert "'Train'" in warning


def test_same_day_words_for_two_tasks_do_not_move_a_right_plan(client, llm):
    tasks = [("Train", at(4, 0, 30), at(3, 23, 30)), ("Call", at(1, 12), at(3, 14))]
    words = {"day_words": f"на {day(3)}"}
    reply = {"tasks": [{"n": 1, **HOUR_EARLIER, **words}, {"n": 2, "clock_words": "в 14:00", **words}]}
    starts, warnings, _ = plan_moves(client, llm, f"Train на час раньше, а Call на {day(3)} в 14:00", tasks, reply)
    assert starts[0] == at(3, 23, 30) and len(warnings) == 1


FIRST = f"Перенеси Sport на {day(3)} на час раньше"


@pytest.mark.parametrize("message, planned, row, expected, warnings", [
    ("Нет, оставь 18:00", (3, 18), HOUR_EARLIER, (3, 18), 0),
    ("No, keep the original time", (3, 18), HOUR_EARLIER, (3, 18), 1),
    (f"Лучше на {day(4)}", (4, 9), HOUR_EARLIER, (4, 17), 0),  # The shift still holds
    ("Нет, на два часа раньше", (3, 16), HOUR_EARLIER, (3, 16), 1),
    ("Нет, на два часа раньше", (3, 9), {"shift_words": "на два часа раньше", "shift_minutes": -120}, (3, 16), 1),
    ("Нет, на два часа раньше", (3, 16), {"shift_words": "на два часа раньше", "shift_minutes": -120}, (3, 16), 0),
    ("Ещё на полчаса раньше", (3, 16, 30), {"shift_words": "на полчаса раньше", "shift_minutes": -30}, (3, 16, 30), 0),
])
def test_last_message_goes_before_the_earlier_ones(client, llm, message, planned, row, expected, warnings):
    starts, found, _ = plan_moves(
        client, llm, message, [("Sport", at(1, 18), at(*planned))], wishes(row), history=[(FIRST, at(3, 17))])
    assert (starts, len(found)) == ([at(*expected)], warnings)


@pytest.mark.parametrize("compared_with, expected", [("the call", 11), ("now", 17)])
def test_time_compared_with_another_task_is_not_a_shift_of_the_old_time(client, llm, compared_with, expected):
    message = f"Move Gym to {day(3)}, an hour earlier than {compared_with}"
    create_task(client, "Call", at(3, 12))
    assert plan_moves(client, llm, message, [("Gym", at(1, 18), at(3, 11))], wishes(SHIFT)) == ([at(3, expected)], [], 1)


def test_sum_that_the_plan_and_the_answer_see_in_another_way_is_shown(client, llm):
    row = {"shift_words": LONGER, "shift_minutes": 195}
    starts, [warning], _ = plan_moves(client, llm, f"Gym {LONGER}", [("Gym", at(1, 9), at(2, 12, 15))], wishes(row))
    assert starts == [at(2, 15, 30)]
    assert "6 h 30 min later" in warning


@pytest.mark.parametrize("row", [{"shift_words": "на 1 час, 30 минут позже", "shift_minutes": 90}, {}])
@pytest.mark.parametrize("new", [at(1, 12, 30), at(3, 12, 30)])
def test_shift_that_is_not_clear_leaves_the_plan_and_a_warning(client, llm, row, new):
    message = f"Перенеси Call на {new.date()} на 1 час, 30 минут позже"
    starts, warnings, _ = plan_moves(client, llm, message, [("Call", at(1, 11), new)], wishes(row))
    assert (starts, len(warnings)) == ([new], 1)


CALL_ROW = {"shift_words": "на час раньше", "shift_minutes": -60}


@pytest.mark.parametrize("words, planned, expected, warnings", [
    ("на час раньше звонка", 13, 13, 0),
    ("на час раньше начала звонка", 13, 13, 0),
    ("на час раньше, чем звонок", 13, 13, 0),
    ("на час раньше звонка в 14:00", 13, 13, 0),
    ("на час раньше 14:00", 13, 13, 0),
    ("на час раньше звонка", 11, 11, 1),  # Not a time the app can explain, so the user looks at it
    ("на час раньше обеда", 12, 12, 1),
    ("на час раньше", 11, 17, 0),
    ("на час раньше", 13, 17, 0),  # Nothing in the message is about the call
    ("на час раньше, звонок не трогай", 13, 17, 0),
])
def test_shift_counts_from_what_the_message_says(client, llm, words, planned, expected, warnings):
    create_task(client, "Звонок", at(1, 14))
    starts, found, _ = plan_moves(
        client, llm, f"Перенеси тренировку {words}", [("Тренировка", at(1, 18), at(1, planned))], wishes(CALL_ROW))
    assert (starts, len(found)) == ([at(1, expected)], warnings)


@pytest.mark.parametrize("message, words", [
    ("Move gym to one hour before the call", "one hour before"), ("Presuň gym hodinu pred call", "hodinu pred"),
    ("Перенеси gym за час до call", "за час до"),
])
def test_shift_the_app_cannot_read_leaves_a_plan_that_fits_another_task(client, llm, message, words):
    create_task(client, "Call", at(2, 14))
    row = {"shift_words": words, "shift_minutes": -60}
    starts, warnings, _ = plan_moves(client, llm, message, [("Gym", at(1, 18), at(2, 13))], wishes(row))
    assert starts == [at(2, 13)] and len(warnings) <= 1


@pytest.mark.parametrize("row", [{"shift_minutes": -60}, HOUR_EARLIER])
@pytest.mark.parametrize("message, warnings", [("Оставь 18:00", 0), ("Перенеси без сдвига", 1)])
def test_shift_of_an_earlier_message_does_not_come_back(client, llm, row, message, warnings):
    starts, found, _ = plan_moves(
        client, llm, message, [("Sport", at(1, 18), at(3, 18))], wishes(row), history=[(FIRST, at(3, 17))])
    assert (starts, len(found)) == ([at(3, 18)], warnings)


@pytest.mark.parametrize("gym_row", [TWO_HOURS_LATER, {"shift_minutes": 120}])
def test_shift_beside_the_name_of_another_task_belongs_to_that_task(client, llm, gym_row):
    tasks = [("Gym", at(1, 18), at(3, 18)), GYM_AND_CALL[1]]
    message = f"Gym на {day(3)} без изменения времени, а Call на {day(2)} на два часа позже"
    starts, [warning], questions = plan_moves(
        client, llm, message, tasks, {"tasks": [{"n": 1, **gym_row}, {"n": 2, **TWO_HOURS_LATER}]})
    assert (starts, questions) == ([at(3, 18), at(2, 12)], 2)
    assert "'Gym'" in warning


@pytest.mark.parametrize("message", ["Gym и Call на {} на два часа позже", "Перенеси обе задачи на {} на два часа позже"])
def test_one_shift_may_be_about_two_tasks(client, llm, message):
    tasks = [("Gym", at(1, 18), at(2, 9)), ("Call", at(1, 10), at(2, 12))]
    rows = {"tasks": [{"n": 1, **TWO_HOURS_LATER}, {"n": 2, **TWO_HOURS_LATER}]}
    assert plan_moves(client, llm, message.format(day(2)), tasks, rows) == ([at(2, 20), at(2, 12)], [], 1)


def test_same_shift_counted_from_two_times_needs_no_warning(client, llm):
    create_task(client, "Звонок", at(1, 14))
    tasks = [("Обед", at(1, 12), at(3, 11)), ("Тренировка", at(1, 18), at(1, 13))]
    message = f"Обед на {day(3)} на час раньше, а тренировку на час раньше звонка"
    reply = {"tasks": [{"n": 1, **HOUR_EARLIER}, {"n": 2, **HOUR_EARLIER}]}
    assert plan_moves(client, llm, message, tasks, reply) == ([at(3, 11), at(1, 13)], [], 1)


@pytest.mark.parametrize("message, planned, warnings", [
    ("Gym на {} в 21:00", at(3, 21), 0), ("Gym на {} на час раньше звонка", at(3, 13), 1),
])
def test_plan_stays_when_the_answer_says_nothing_about_a_named_time(client, llm, message, planned, warnings):
    create_task(client, "Звонок", at(3, 14))
    starts, found, _ = plan_moves(client, llm, message.format(day(3)), [("Gym", at(1, 18), planned)], wishes({}))
    assert (starts, len(found)) == ([planned], warnings)
