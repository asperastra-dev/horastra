"""
AI planning service with strict JSON validation and transactional execution.
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, time as time_type
from typing import Dict, Iterable, List, Optional

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.orm import Session

from app.models.note import Note
from app.models.recurring_template import RecurringTemplate
from app.models.settings import DEFAULT_DAILY_TASK_HOURS, Settings, get_working_hours
from app.models.task import Task, TaskStatus
from app.schemas.ai_commands import (
    AIResponseType,
    CreateRecurringAction,
    CreateTaskAction,
    DateLimits,
    DeleteRecurringAction,
    DeleteTaskAction,
    ForgetAction,
    FoundHabits,
    FoundLimits,
    FoundMove,
    FoundMoves,
    FoundWishes,
    Habit,
    RememberAction,
    SchedulePlan,
    TaskUpdateSet,
    TimeWish,
    UpdateRecurringAction,
    UpdateTaskAction,
    ValidationResult,
)
from app.services.day_packer import BREAK_MINUTES, Busy, DayPacker, FlexibleTask
from app.services.llm import complete_json, get_selection, get_server_path
from app.services.recurring_tasks import (
    GENERATION_DAYS,
    delete_template,
    find_changed_tasks,
    find_conflict_dates,
    occurs_on,
)
from app.services.time_shift import (
    Shift,
    count_unclear_shifts,
    find_quoted_shifts,
    find_shifts,
    format_shift,
    get_clause,
    mentions,
    starts_elsewhere,
)

logger = logging.getLogger(__name__)

_limit_replies: Dict[tuple[str, str], str] = {}  # The backlog rarely changes between two requests

LIMITS_PROMPT = """You find date limits in the texts of tasks. The texts can be in any language. Today is {weekday}, {today}. Dates without a year are the next ones from today.
- not_before: the first day the task may be done. "After January 4" gives January 5, "from January 4" gives January 4.
- deadline: the last day the task may be done. "By January 4", "until January 4" and "before January 4" give January 4.
Other numbers and dates are not limits. "After" is never a deadline. Use null where the text sets no limit.
Return one JSON object with every task and nothing else:
{{"tasks": [{{"id": 1, "words": "the words that set the limit, or null", "not_before": "YYYY-MM-DD or null", "deadline": "YYYY-MM-DD or null"}}]}}"""


# These two list only the hits. Asked for a row per task, a small model fills it with nulls
WISHES_PROMPT = """You read a message to a planner and a list of tasks. Both can be in any language. Find everything the message says about time.
- later_start_words: the words that say to start later than today, such as "next week", "from Monday" or "in March". "This week", "the coming week", "my week" and "my backlog" do not say that.
- spread_words: the words that say how to spread the tasks over several days, such as "one a day", "two per day", "every other day" or "evenly over the week". "This week", "plan my week" and "my backlog" do not say that.
- order_words: the words that put a task before or after something else or a clock time, such as "after the meeting", "and then", "before the call", "not before 14:00" or "between 10 and 12".
- break_words: the words that say how much free time goes between the tasks, such as "with an hour between them" or "without breaks".
- break_minutes: break_words in minutes. "With an hour between them" is 60, "without breaks" is 0.
- tasks: only the tasks for which the message or their own title names a time. The message may shorten a title or name only one word of it. One phrase can belong to several tasks: "put A and B on Friday" names the day for both. For each of them:
  - n and title: copied from the list of tasks.
  - clock_words: the words that name its clock time, such as "at 15:00".
  - day_words: the words that name one single day for it, such as "tomorrow" or "on Friday". A week, a month or another period is not a day. "After" or "by" a date is not a day.
  - part_words: the words that name a part of the day for it, such as "in the evening" or "after lunch".
  - part_of_day: what part_words mean: "morning", "afternoon" or "evening".
Copy the words exactly. Use null for everything that is not said. If the message names no time for any task, tasks is an empty list.
Return one JSON object and nothing else:
{"later_start_words": null, "spread_words": null, "order_words": null, "break_words": null, "break_minutes": null, "tasks": [{"n": 1, "title": "...", "clock_words": null, "day_words": null, "part_words": null, "part_of_day": null}]}"""

MOVES_PROMPT = """You read a message that asks to move tasks of a planner. It can be in any language. For each task in the list find what the message says about its clock time:
- n: copied from the list of tasks.
- day_words: the words that name the new day of this task, such as "to Friday" or "on 2026-05-20". Not the day of another task.
- clock_words: the words that name the new clock time, such as "at 15:00".
- part_words: the words that name a part of the day, such as "in the evening".
- shift_words: the words that shift the clock time by some hours or minutes, such as "an hour later" or "30 minutes earlier". Days and weeks do not shift the clock time.
- shift_minutes: shift_words in minutes, below zero for earlier. "An hour later" is 60, "30 minutes earlier" is -30.
Copy the words exactly. Use null for everything that is not said. A day alone, such as "to Friday" or "a day later", says nothing about the clock time.
Return one JSON object and nothing else:
{"tasks": [{"n": 1, "day_words": null, "clock_words": null, "part_words": null, "shift_words": null, "shift_minutes": null}]}"""

HABITS_PROMPT = """You get the habits of a person and a list of tasks with their length. Both can be in any language. Split the habits into single statements and go through them one by one. For each statement write:
- habit: its words, copied.
- type: one of these:
  - "wish": it says in which part of the day some kind of task goes, such as "small errands after lunch" or "I focus best in the morning".
  - "routine": it only says what the person does at that time, such as "I study in the mornings" or "I go to the gym in the evening". It does not say where other tasks go.
  - "rule": anything else, such as "nothing before 11:00" or "no work on Sunday".
- part_of_day: only for a wish: "morning", "afternoon" or "evening". "After lunch" is "afternoon". Otherwise null.
- tasks: only for a wish: the numbers of the tasks that are clearly of its kind. Otherwise an empty list. Focus or hard work: only tasks that need an hour or more of deep thinking or writing. Small errands: only short practical things of 30 minutes or less, such as fetching, checking, paying or repairing something.
- earliest_time: only for a rule that forbids to start any task before a clock time: that time as "HH:MM". Otherwise null.
- latest_time: only for a rule that forbids any task after a clock time: that time as "HH:MM". Otherwise null.
When you are not sure, leave the task out. Most tasks fit no habit.
Return one JSON object and nothing else:
{"habits": [{"habit": "...", "type": "...", "part_of_day": null, "tasks": [], "earliest_time": null, "latest_time": null}]}"""


DAY_NAME_TO_INDEX = {
    "Mon": 0,
    "Tue": 1,
    "Wed": 2,
    "Thu": 3,
    "Fri": 4,
    "Sat": 5,
    "Sun": 6,
}


# How far the prompt spells out dates. Planning itself has no limit
DETAILED_WEEKS = 3  # Including the current one
LATER_WEEKS = 12

# Older turns only slow down a local model
MAX_HISTORY_TURNS = 6
MAX_SCHEMA_ERRORS = 8
MAX_BREAK_MINUTES = 8 * 60
MINUTES_PER_DAY = 24 * 60
HOUR_WORDS = re.compile(r"\b(hours?|minutes?|mins?|час\w*|минут\w*|мин)\b", re.IGNORECASE)
DAY_WORDS = re.compile(r"\b(days?|weeks?|months?|день|дня|дней|недел\w*|месяц\w*)\b", re.IGNORECASE)
CLOCK_TIME = re.compile(r"(?<![\d.:])([01]?\d|2[0-4])(?::([0-5]\d)|\.(00|15|30|45))(?![.:]?\d)")
TIME_WORDS = re.compile(r"\b(time|врем\w*|shift\w*|сдвиг\w*|(at|в) \d{1,2}(?![.:/-]?\d)|\d{1,2} ?[ap]m)\b", re.IGNORECASE)
PLAN_APPLIED_NOTE = (
    "[The plan above was applied, its changes are already in the schedule. "
    "Do not repeat them.]\n"
)
PLAN_PENDING_NOTE = (
    "[The plan above was not applied, nothing has changed yet. If I ask to change it, "
    "return the whole corrected plan.]\n"
)

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def parse_llm_datetime(value: str) -> datetime:
    """Parse an LLM datetime and normalize timezone-aware values to local naive datetimes."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def format_end(moment: datetime | time_type) -> str:
    """The end of a day as 24:00, because models take 00:00 for its start."""
    text = moment.strftime("%H:%M")
    return "24:00" if text == "00:00" else text


def parse_llm_time(value: str) -> time_type:
    return datetime.strptime(value, "%H:%M").time()


def build_recurrence(days: List[str]) -> tuple[str, dict]:
    normalized_days = list(dict.fromkeys(days))
    if "Daily" in normalized_days:
        return "daily", {}

    weekday_indexes = sorted(DAY_NAME_TO_INDEX[day] for day in normalized_days)
    return "weekly", {"days": weekday_indexes}


def _is_said(words: Optional[str], *texts: str) -> bool:
    """Small models also name words that nobody has written."""
    return bool(words) and words.casefold() in "\n".join(texts).casefold()


def _put_numbers_right(rows: list, titles: List[str]) -> list:
    """Find the task of a numbered list that each row is about, also when the model wrote its title.

    Leaves out the rows that are about none, such as another task of the same message.
    """
    known = []
    for row in rows:
        text = str(row.n).strip().casefold()
        numbers = [n for n, title in enumerate(titles, 1) if text in (str(n), title.strip().casefold())]
        if row.n is None and len(rows) == len(titles) == 1:
            numbers = [1]
        if len(numbers) == 1:
            row.n = numbers[0]
            known.append(row)
    return known


def _find_clock_times(text: str) -> List[tuple[int, int]]:
    return [(int(hour) % 24, int(minute or after_dot)) for hour, minute, after_dot in CLOCK_TIME.findall(text)]


@dataclass
class ClockChange:
    """What the user said about the clock time of a task that moves."""

    is_named: bool = False  # Such as "at 15:00"
    is_plan_right: bool = False  # The app has checked the time of the plan
    is_unsure: bool = False  # The time of the plan stays, but the user should look at it
    is_same: bool = False  # Only the day moves
    shift: Optional[int] = None  # Minutes, below zero for earlier
    doubt: str = ""  # For the model, if its reply does not make sense
    is_made_up: bool = False  # The words are not in the message
    is_checked: bool = True  # Whether the app could work out the shift itself
    day_words: Optional[str] = None


@dataclass
class MoveRequest:
    """What the app itself knows about a move that the model is asked about."""

    messages: List[str]  # The last one goes on from the others
    is_only_task: bool
    planned: datetime
    planned_shift: int  # By how many minutes the plan moves the clock time
    proposed_shift: int = 0  # The same for the earlier plan that the last message changes
    title: str = ""
    other_tasks: List[tuple[str, List[datetime]]] = field(default_factory=list)  # Titles, starts and ends around the move

    @property
    def text(self) -> str:
        return "\n".join(self.messages)

    @property
    def shifts(self) -> List[Shift]:
        """Those of the last message, if it has any. They go before the earlier ones."""
        return find_shifts(self.messages[-1]) or find_shifts(self.text)

    def is_planned(self, shift: int) -> bool:
        return (self.planned_shift - shift) % MINUTES_PER_DAY == 0

    def is_planned_from_another_time(self, shift: int, clause: str) -> bool:
        """Whether the plan counts the shift from another task or from a clock time that the clause names."""
        moments = [moment for title, times in self.other_tasks if mentions(clause, title) for moment in times]
        times = [(moment.hour, moment.minute) for moment in moments] + _find_clock_times(clause)
        planned = self.planned.hour * 60 + self.planned.minute
        return any((planned - shift - hour * 60 - minute) % MINUTES_PER_DAY == 0 for hour, minute in times)

    def is_about(self, clause: str) -> bool:
        """Whether a part of the message may be about this task, and not only about another one."""
        return mentions(clause, self.title) or not any(mentions(clause, title) for title, _ in self.other_tasks)

    def names_planned_time(self) -> bool:
        """Whether the last message has the very clock time of the plan, and not for another task."""
        last = self.messages[-1]
        return any(
            _find_clock_times(match.group()) == [(self.planned.hour, self.planned.minute)]
            and self.is_about(get_clause(last, *match.span()))
            for match in CLOCK_TIME.finditer(last)
        )

    def names_own_shift(self) -> bool:
        """Whether the last message has a shift beside the title of this task."""
        last = self.messages[-1]
        clauses = (get_clause(last, shift.start, shift.end) for shift in find_shifts(last))
        return any(mentions(clause, self.title) for clause in clauses)

    def changes_the_time(self) -> bool:
        last = self.messages[-1]
        return any(pattern.search(last) for pattern in (CLOCK_TIME, HOUR_WORDS, TIME_WORDS)) or bool(find_shifts(last))


def _read_clock_change(move: FoundMove, request: MoveRequest) -> ClockChange:
    """Trust the model with finding the words, and the app with the sum wherever it can read them."""
    text, last = request.text, request.messages[-1]
    if find_quoted_shifts(move.clock_words, text) and not re.search(r"\d:\d\d", move.clock_words):
        move.clock_words, move.shift_words = None, move.shift_words or move.clock_words
    if _is_said(move.clock_words, text) or _is_said(move.part_words, text):
        return ClockChange(is_named=True)

    minutes = move.shift_minutes
    if minutes is not None and minutes % MINUTES_PER_DAY == 0:
        minutes = None if move.shift_words is None else 0  # "A day later" leaves the clock time alone
    is_said = _is_said(move.shift_words, text)
    source = last if find_shifts(last) else text
    if is_said:
        source = last if _is_said(move.shift_words, last) else text
        quoted = find_quoted_shifts(move.shift_words, source)
        values = {shift.minutes for shift in quoted}
        is_about_days = DAY_WORDS.search(move.shift_words) and not HOUR_WORDS.search(move.shift_words)
        if not values and (minutes == 0 or is_about_days):
            return ClockChange(is_same=True)
    elif minutes:
        values = {shift.minutes for shift in request.shifts} & {minutes}
        if not values and move.shift_words:
            return ClockChange(doubt="has shift_words that are not in the message", is_made_up=True)
    elif request.is_only_task and (find_shifts(last) or count_unclear_shifts(last)):
        return ClockChange(doubt="says nothing about the shift in the message")
    else:
        return ClockChange()

    if source is not last and request.changes_the_time():
        if request.names_planned_time():
            return ClockChange(is_plan_right=True)
        return ClockChange(doubt="has the shift of an earlier message, but the last message changes the time")
    if len(values) > 1:
        values &= {minutes}
    shift = next(iter(values), minutes if is_said else None)
    if not shift or abs(shift) >= MINUTES_PER_DAY:
        return ClockChange(doubt="needs both shift_words and shift_minutes")
    if source is not last and request.planned_shift == 0:
        return ClockChange(shift=shift, is_checked=False)  # The new plan has dropped the shift
    is_doubted = minutes is not None and minutes != shift and request.is_planned(minutes)
    if request.proposed_shift and find_shifts(last):
        if request.is_planned(request.proposed_shift + shift):
            return ClockChange(is_plan_right=True)  # It goes on from the time of the earlier plan
        is_doubted = is_doubted or not request.is_planned(shift)
    # "An hour earlier than the call" does not start from the old time of the task
    places = [(found.start, found.end) for found in find_shifts(source) if found.minutes == shift]
    if is_said:
        quote_start = source.casefold().index(move.shift_words.casefold())
        places = [(found.start, found.end) for found in quoted] or [(quote_start, quote_start + len(move.shift_words))]
    clauses = [get_clause(source, *place) for place in places]
    # The same words may be there for another task too
    clauses = [clause for clause in clauses if mentions(clause, request.title)] or clauses
    is_elsewhere = any(starts_elsewhere(clause, request.title) for clause in clauses)
    is_explained = not request.is_planned(shift) and any(
        request.is_planned_from_another_time(shift, clause) for clause in clauses
    )
    is_of_another = clauses and not request.is_planned(shift) and not any(map(request.is_about, clauses))
    if is_elsewhere or is_explained:
        return ClockChange(is_plan_right=True, is_unsure=not (is_elsewhere and is_explained))
    if is_of_another:
        return ClockChange(doubt="has the shift of another task")
    return ClockChange(shift=shift, is_checked=bool(values) and not is_doubted)


def _join_clock_changes(changes: List[ClockChange]) -> ClockChange:
    """One answer from all the rows about a task."""
    telling = [change for change in changes if change != ClockChange()]
    if any(change != telling[0] for change in telling):
        return ClockChange(doubt="has several rows that do not agree")
    return telling[0] if telling else ClockChange()


def merge_updates(plan: SchedulePlan) -> None:
    """Join the updates of one task, so that the checks see the task as it will be."""
    first_by_task: Dict[int, UpdateTaskAction] = {}
    actions = []
    for action in plan.actions:
        first = first_by_task.get(action.task_id) if action.type == "update_task" else None
        if first is None:
            actions.append(action)
            if action.type == "update_task":
                first_by_task[action.task_id] = action
            continue
        values = first.set.model_dump(exclude_none=True)
        changes = action.set.model_dump(exclude_none=True)
        if "start_time" in changes:
            values.pop("status", None)  # A new time schedules the task again
            first.weekday, first.time_choice, first.reason = action.weekday, action.time_choice, action.reason
        if changes.get("status") == "backlog":
            values.pop("start_time", None)
            first.weekday = first.time_choice = first.reason = None
        first.set = TaskUpdateSet(**{**values, **changes})
    plan.actions = actions


def is_possible_window(not_before: Optional[date], deadline: Optional[date]) -> bool:
    return not (not_before and deadline and not_before > deadline)


@dataclass
class PlannedSlot:
    """A scheduled task as it will be once the plan is applied."""

    title: str
    start: datetime
    end: datetime
    action_index: Optional[int] = None  # Set when the plan itself placed the task
    is_user_choice: bool = False  # The user named this time, so do not move it silently


class AIValidator:
    """Validate AI-generated responses before execution."""

    def __init__(self, db: Session):
        self.db = db

    def validate_plan(self, plan: SchedulePlan, check_weekdays: bool = False) -> ValidationResult:
        """
        Check every action, then check the resulting schedule for overlaps.

        Weekdays only show if the model meant another date. A plan must not fail over them,
        so the last attempt and applying go without this check.

        Overlaps are checked on the final state, so a plan may swap two tasks
        or reuse a slot it frees, but may not put two of its own tasks together.
        """
        result = ValidationResult(is_valid=True)

        if plan.response_type != AIResponseType.PLAN:
            return result

        slots = self._load_slots()
        if check_weekdays:
            self._validate_weekdays(plan, result)

        for idx, action in enumerate(plan.actions):
            if action.type == "create_task":
                self._validate_create_task(action, idx, result, slots)
            elif action.type == "update_task":
                self._validate_update_task(action, idx, result, slots)
            elif action.type == "delete_task":
                self._validate_delete_task(action, idx, result, slots)
            elif action.type == "create_recurring":
                self._validate_create_recurring(action, idx, result)
            elif action.type == "update_recurring":
                self._find_template(action.template_id, idx, result)
            elif action.type == "delete_recurring":
                self._validate_delete_recurring(action, idx, result, slots)
            elif action.type == "remember":
                self._validate_remember(action, idx, result)
            elif action.type == "forget":
                self._validate_forget(action, idx, result)

        self._validate_overlaps(slots, result)
        return result

    def get_doubtful_moves(self, plan: SchedulePlan, has_shift: bool) -> List[UpdateTaskAction]:
        """Moves whose new clock time may not be what the user said.

        Small models sometimes take a time that they have chosen themselves for the user's, and
        get the sum wrong if the message has a shift such as "an hour earlier".
        """
        moves = []
        for action in plan.actions:
            if action.type != "update_task" or not action.set.start_time:
                continue
            task = self.db.get(Task, action.task_id)
            if not task or not task.start_time:
                continue
            is_new_day = parse_llm_datetime(action.set.start_time).date() != task.start_time.date()
            if has_shift or is_new_day and action.time_choice == "user":
                moves.append(action)
        return moves

    def is_on_another_day(self, action: UpdateTaskAction) -> bool:
        task = self.db.get(Task, action.task_id)
        return parse_llm_datetime(action.set.start_time).date() != task.start_time.date()

    def get_clock_shift(self, action: UpdateTaskAction) -> int:
        """By how many minutes the action moves the clock time, the short way around midnight."""
        old, new = self.db.get(Task, action.task_id).start_time, parse_llm_datetime(action.set.start_time)
        minutes = new.hour * 60 + new.minute - old.hour * 60 - old.minute
        return (minutes + MINUTES_PER_DAY // 2) % MINUTES_PER_DAY - MINUTES_PER_DAY // 2

    def shift_clock_time(self, plan: SchedulePlan, action: UpdateTaskAction, minutes: int, day_texts: List[str]) -> List[str]:
        """Work out "an hour earlier". Small models get the sum wrong.

        The day texts are what the user has written about the day of this very task, the newest first.

        Returns a warning if the shift goes past midnight, because then the day is not certain.
        """
        task = self.db.get(Task, action.task_id)
        model_start = parse_llm_datetime(action.set.start_time)
        old_clock, shift = task.start_time.time(), timedelta(minutes=minutes)
        day = model_start.date()
        warnings = []
        if (datetime.combine(day, old_clock) + shift).date() != day:
            direction = 1 if minutes > 0 else -1
            named_days = (self._find_named_day(text, day, direction) for text in day_texts)
            named_day = next(filter(None, named_days), None)
            if named_day is None and day == task.start_time.date():
                named_day = day  # The task stays on its day, but for the shift
            if named_day is not None:
                start = datetime.combine(named_day, old_clock) + shift
                first, last = sorted([start.date(), named_day])
                days = f", from {first:%a, %b} {first.day} to {last:%a, %b} {last.day}"
            else:
                # If the model did the sum, its day may be the one after midnight already
                start = datetime.combine(day, old_clock) + shift
                if start.time() == model_start.time():
                    start = model_start
                days = f", and it is planned for {start:%a, %b} {start.day}"
            warnings.append(f"Check the day of '{task.title}': the shift goes past midnight{days}.")
        else:
            start = datetime.combine(day, old_clock) + shift
        action.set.start_time = start.isoformat()
        action.time_choice = "user"
        if start.date() != model_start.date():
            action.weekday = None
        if start != model_start and f"{model_start:%H:%M}" in (plan.summary or ""):
            plan.summary = None  # It names the wrong time
        return warnings

    @staticmethod
    def _find_named_day(request: str, planned: date, direction: int) -> Optional[date]:
        """The day that the message names, if it is the planned one or the one that the shift started from."""
        for shift in reversed(find_shifts(request)):  # "30 minutes" is not the 30th
            request = f"{request[:shift.start]} {request[shift.end:]}"
        days = [planned, planned - timedelta(days=direction)]
        named = [day for day in days if day.isoformat() in request]
        if not named:
            text = re.sub(r"\d{4}-\d\d-\d\d|\d{1,2}:\d\d", " ", request)
            named = [day for day in days if re.search(rf"(?<![\d.,:/-])0?{day.day}(?![\d:])", text)]
        return named[0] if len(named) == 1 else None

    def keep_clock_times(self, plan: SchedulePlan) -> None:
        """Fill in the time of tasks that only move to another day.

        Small models agree to keep the time and then write another one. If the time is
        taken on the new day, the task gets the first free time after it.
        """
        slots = self._load_slots()
        moves = []
        for idx, action in enumerate(plan.actions):
            if action.type == "delete_task":
                slots.pop(action.task_id, None)
            elif action.type == "create_task" and action.task.start_time:
                start = parse_llm_datetime(action.task.start_time)
                end = start + timedelta(minutes=action.task.duration_minutes)
                slots[f"new-{idx}"] = PlannedSlot(action.task.title, start, end)
            elif action.type == "update_task" and action.set.start_time:
                task = self.db.get(Task, action.task_id)
                if task is None:
                    continue
                start = parse_llm_datetime(action.set.start_time)
                length = timedelta(minutes=action.set.duration_minutes or task.duration_minutes)
                slots[task.id] = PlannedSlot(task.title, start, start + length)
                is_move = task.start_time is not None and task.start_time.date() != start.date()
                if action.time_choice == "same" and is_move:
                    moves.append((action, task))

        for action, task in moves:
            slot = slots[task.id]
            length = slot.end - slot.start
            model_start = slot.start
            slot.start = datetime.combine(slot.start.date(), task.start_time.time())
            slot.end = slot.start + length
            action.reason = "Same time as before"
            if any(s is not slot and s.start < slot.end and s.end > slot.start for s in slots.values()):
                free_start = self._find_free_start(slot, list(slots.values()))
                if free_start:
                    slot.start, slot.end = free_start, free_start + length
                    action.reason = f"{task.start_time:%H:%M} is taken that day"
            action.set.start_time = slot.start.isoformat()
            if slot.start != model_start and f"{model_start:%H:%M}" in (plan.summary or ""):
                plan.summary = None  # It names the wrong time; the change itself says it all

    def add_known_limits(self, plan: SchedulePlan, limits: Dict[int, DateLimits]) -> None:
        """Put the limits found in the task texts into the plan, so that applying it saves them."""
        for action in plan.actions:
            if action.type == "update_task" and action.task_id in limits:
                found = limits[action.task_id]
                not_before = found.not_before or action.set.not_before
                deadline = found.deadline or action.set.deadline
                if self._leaves_a_day(action.task_id, not_before, deadline):
                    action.set.not_before, action.set.deadline = not_before, deadline

    def _leaves_a_day(self, task_id: int, not_before: Optional[date], deadline: Optional[date]) -> bool:
        """Whether the task can still be done on some day with these limits."""
        task = self.db.get(Task, task_id)
        return is_possible_window(
            not_before or getattr(task, "not_before", None), deadline or getattr(task, "deadline", None)
        )

    def has_day_off_choice(self, plan: SchedulePlan) -> bool:
        """Whether the assistant itself picked a day off for a flexible task."""
        settings = self.db.query(Settings).first()
        days_off = (settings and settings.weekend_days) or []
        return any(
            action.time_choice != "user"
            and parse_llm_datetime(self.get_patch_and_task(action)[0].start_time).weekday() in days_off
            for action in self.get_flexible_actions(plan)
        )

    def hold_back_early_tasks(self, plan: SchedulePlan) -> None:
        """Leave tasks in the backlog that the plan puts before their first day.

        Asked to plan this week, small models squeeze in a task of next month too, and
        keep doing so when they are corrected.
        """
        for action in plan.actions:
            if action.type == "create_task":
                task, patch, title = None, action.task, action.task.title
            elif action.type == "update_task":
                task, patch = self.db.get(Task, action.task_id), action.set
                if task is None or task.status != TaskStatus.BACKLOG:
                    continue
                title = task.title
            else:
                continue
            first_day = patch.not_before or getattr(task, "not_before", None)
            if not first_day or not patch.start_time:
                continue
            if parse_llm_datetime(patch.start_time).date() >= first_day:
                continue
            patch.start_time = None
            patch.status = "backlog"
            patch.not_before = first_day
            action.reason = action.time_choice = None
            plan.warnings.append(self._too_early_warning(title, first_day))

    def name_left_out_tasks(self, plan: SchedulePlan, limits: Dict[int, DateLimits]) -> None:
        """Tell the user when a plan for the backlog skips some of it, and save its limits."""
        backlog = self.db.query(Task).filter(Task.status == TaskStatus.BACKLOG).order_by(Task.id).all()
        used_ids = {a.task_id for a in plan.actions if a.type in ("update_task", "delete_task")}
        left_out = [task for task in backlog if task.id not in used_ids]
        planned = len(backlog) - len(left_out)
        if planned < 3 or len(left_out) >= planned:
            return

        unexplained = []
        for task in left_out:
            found = limits.get(task.id)
            if found and self._leaves_a_day(task.id, found.not_before, found.deadline):
                patch = TaskUpdateSet(not_before=found.not_before, deadline=found.deadline)
                plan.actions.append(UpdateTaskAction(task_id=task.id, set=patch))
            first_day = task.not_before or (found and found.not_before)
            if first_day and first_day > date.today():
                plan.warnings.append(self._too_early_warning(task.title, first_day))
            else:
                unexplained.append(task.title)
        if unexplained:
            plan.warnings.append(f"Not planned: {', '.join(unexplained)}.")

    def name_taken_days(self, plan: SchedulePlan) -> None:
        """Tell the user before they apply it that a new recurring task will be missing on some days."""
        moved_ids = {
            action.task_id
            for action in plan.actions
            if action.type == "delete_task"
            or (action.type == "update_task" and (action.set.start_time or action.set.status in ("backlog", "done")))
        }
        deleted_ids = {action.template_id for action in plan.actions if action.type == "delete_recurring"}

        def is_leaving(task: Task) -> bool:
            # A deleted recurring task keeps today's occurrence
            is_deleted = task.recurring_template_id in deleted_ids and task.start_time.date() > date.today()
            return task.id in moved_ids or is_deleted

        for action in plan.actions:
            if action.type != "create_recurring":
                continue
            recurrence_type, pattern = build_recurrence(action.template.days)
            template = RecurringTemplate(
                time=parse_llm_time(action.template.time),
                duration_minutes=action.template.duration_minutes,
                recurrence_type=recurrence_type,
                recurrence_pattern=pattern,
                is_active=True,
            )
            taken = len(find_conflict_dates(self.db, template, is_leaving))
            days = sum(occurs_on(template, date.today() + timedelta(days=n)) for n in range(GENERATION_DAYS))
            if taken:
                plan.warnings.append(
                    f"'{action.template.title}' will be skipped on {taken} of its {days} days "
                    f"in the next {GENERATION_DAYS // 7} weeks: the time is already taken."
                )

    def name_changed_tasks(self, plan: SchedulePlan) -> None:
        """Tell the user which tasks changed by hand go along with a deleted recurring task."""
        for action in plan.actions:
            template = self.db.get(RecurringTemplate, action.template_id) if action.type == "delete_recurring" else None
            tasks = find_changed_tasks(self.db, template) if template else []
            if tasks:
                names = ", ".join(f"{t.title} ({t.start_time:%a, %b} {t.start_time.day})" for t in tasks[:5])
                more = f" and {len(tasks) - 5} more" if len(tasks) > 5 else ""
                plan.warnings.append(f"Deleting '{template.title}' also deletes tasks that you have changed: {names}{more}.")

    @staticmethod
    def _too_early_warning(title: str, first_day: date) -> str:
        return f"'{title}' stays in the backlog: it cannot be done before {first_day:%B} {first_day.day}."

    def _load_slots(self) -> dict:
        tasks = (
            self.db.query(Task)
            .filter(
                Task.status == TaskStatus.SCHEDULED,
                Task.start_time.isnot(None),
                Task.end_time.isnot(None),
            )
            .all()
        )
        return {task.id: PlannedSlot(task.title, task.start_time, task.end_time) for task in tasks}

    def _validate_overlaps(self, slots: dict, result: ValidationResult):
        ordered = list(slots.values())
        for slot in ordered:
            if slot.action_index is None:
                continue
            for other in ordered:
                if other is slot or other.start >= slot.end or other.end <= slot.start:
                    continue
                if not self._should_yield(slot, other):
                    continue
                message = (
                    f"'{slot.title}' overlaps with task '{other.title}' "
                    f"({other.start.strftime('%Y-%m-%d %H:%M')} - {other.end.strftime('%H:%M')}). "
                )
                user_message = (
                    f'The time of "{slot.title}" is taken by "{other.title}" '
                    f"({other.start:%a, %b} {other.start.day}, {other.start:%H:%M}\u2013{other.end:%H:%M})"
                )
                question = None
                free_start = self._find_free_start(slot, ordered)
                if slot.is_user_choice:
                    question = (
                        f"'{slot.title}' cannot start on {slot.start.strftime('%A, %b %d at %H:%M')}: "
                        f"'{other.title}' takes {other.start.strftime('%H:%M')}-{other.end.strftime('%H:%M')}. "
                    )
                    if free_start:
                        question += f"The nearest free time that day is {free_start.strftime('%H:%M')}. "
                    question += "Which time do you want instead?"
                if free_start:
                    message += f"Nearest free start_time: {free_start.strftime('%Y-%m-%dT%H:%M:%S')}"
                    # Treat the suggested time as taken, so the next clash gets another one
                    slot.start, slot.end = free_start, free_start + (slot.end - slot.start)
                else:
                    message += f"No room for it left on {slot.start.date().isoformat()}"
                result.add_error(slot.action_index, "overlap", message, question, user_message)
                break

    @staticmethod
    def _should_yield(slot: PlannedSlot, other: PlannedSlot) -> bool:
        """Which of two clashing tasks to report: the one that is easier to move."""
        if other.action_index is None:
            return True
        if slot.is_user_choice != other.is_user_choice:
            return other.is_user_choice
        return slot.action_index > other.action_index

    def _get_working_hours(self, day: date) -> tuple[datetime, datetime]:
        settings = self.db.query(Settings).first()
        opening = settings.work_start_time if settings else time_type(9, 0)
        closing = settings.work_end_time if settings else time_type(23, 0)
        return get_working_hours(day, opening, closing)

    def find_free_gaps(self, day: date) -> List[tuple[datetime, datetime]]:
        """Free time within working hours, without the part of today that has passed."""
        cursor, closing = self._get_working_hours(day)
        now = datetime.now().replace(second=0, microsecond=0)
        next_quarter = now + timedelta(minutes=15 - now.minute % 15)
        cursor = max(cursor, next_quarter)
        gaps = []
        for slot in sorted(self._load_slots().values(), key=lambda s: s.start):
            if slot.end <= cursor:
                continue
            if slot.start >= closing:
                break
            if slot.start > cursor:
                gaps.append((cursor, slot.start))
            cursor = slot.end
        if cursor < closing:
            gaps.append((cursor, closing))
        return gaps

    def get_daily_minutes(self) -> int:
        """How much the user wants to do on one day."""
        settings = self.db.query(Settings).first()
        return ((settings and settings.daily_task_hours) or DEFAULT_DAILY_TASK_HOURS) * 60

    def get_task_minutes(self, day: date, skipped_ids: Iterable[int] = ()) -> int:
        """Minutes of tasks on the day. Recurring ones are part of the day anyway."""
        midnight = datetime.combine(day, time_type.min)
        tasks = self.db.query(Task).filter(
            Task.status != TaskStatus.BACKLOG,
            Task.recurring_template_id.is_(None),
            Task.start_time >= midnight,
            Task.start_time < midnight + timedelta(days=1),
        )
        return sum(task.duration_minutes for task in tasks if task.id not in skipped_ids)

    def get_flexible_actions(self, plan: SchedulePlan) -> list:
        """New and backlog tasks that the plan gives a time. Moving scheduled ones is left alone."""
        actions = []
        for action in plan.actions:
            if action.type == "create_task" and action.task.start_time:
                actions.append(action)
            elif action.type == "update_task" and action.set.start_time:
                task = self.db.get(Task, action.task_id)
                if task and task.status == TaskStatus.BACKLOG:
                    actions.append(action)
        return actions

    def pack_days(self, plan: SchedulePlan, wishes: FoundWishes, habits: List[Habit]) -> None:
        """Move the tasks of a plan close together, filling a day before the next one.

        The model decides on the order, and on the first day if the user wants to start
        later than today or says how to spread the tasks. Small models cannot add up the
        hours of a day, so the times are worked out here. Wishes and habits name the flexible actions by number, from 1.
        """
        by_number = {wish.n: wish for wish in wishes.tasks}
        usual_parts = {n: habit.part_of_day for habit in habits if habit.type == "wish" for n in habit.tasks}
        rules = [habit for habit in habits if habit.type == "rule"]
        flexible = []
        for number, action in enumerate(self.get_flexible_actions(plan), 1):
            wish = by_number.get(number) or TimeWish(n=number)
            action.time_choice = "user" if wish.clock_words else "assistant"
            # Only the model knows what comes "after the meeting", so its times stay and are checked as usual
            if not wish.clock_words and not wishes.order_words:
                flexible.append((action, wish, usual_parts.get(number)))
        if not flexible:
            return

        slots = self._load_slots()
        recurring = self.db.query(Task.id).filter(Task.recurring_template_id.isnot(None))
        recurring_ids = {task_id for (task_id,) in recurring}
        placed_minutes: Dict[date, int] = {}  # By the plan itself, at times that stay
        placed: Dict[date, int] = {}  # The same tasks, counted
        flexible_ids = {id(action) for action, *_ in flexible}
        changed_ids = set()
        for idx, action in enumerate(plan.actions):
            if id(action) in flexible_ids:
                continue
            if action.type == "delete_task":
                slots.pop(action.task_id, None)
                changed_ids.add(action.task_id)
            elif action.type in ("create_task", "update_task"):
                patch, task = self.get_patch_and_task(action)
                if not patch.start_time:
                    continue
                start = parse_llm_datetime(patch.start_time)
                minutes = patch.duration_minutes or (task.duration_minutes if task else 60)
                key = task.id if task else f"new-{idx}"
                slots[key] = PlannedSlot("", start, start + timedelta(minutes=minutes))
                changed_ids.add(key)
                placed_minutes[start.date()] = placed_minutes.get(start.date(), 0) + minutes
                placed[start.date()] = placed.get(start.date(), 0) + 1

        # "One a day" is in the days that the model chose, so no task goes to an earlier one
        most_per_day = None
        if wishes.spread_words:
            days = [parse_llm_datetime(self.get_patch_and_task(action)[0].start_time).date() for action, *_ in flexible]
            most_per_day = max(days.count(day) + placed.get(day, 0) for day in days)

        tasks = []
        for action, wish, usual_part in flexible:
            patch, task = self.get_patch_and_task(action)
            start = parse_llm_datetime(patch.start_time)
            tasks.append(
                FlexibleTask(
                    minutes=patch.duration_minutes or task.duration_minutes,
                    start=start,
                    first_day=start.date() if most_per_day else patch.not_before or getattr(task, "not_before", None),
                    deadline=patch.deadline or getattr(task, "deadline", None),
                    keeps_day=bool(wish.day_words),
                    part_of_day=wish.part_of_day,
                    usual_part=usual_part,
                )
            )
        settings = self.db.query(Settings).first()
        packer = DayPacker(
            busy=[Busy(s.start, s.end, key not in recurring_ids) for key, s in slots.items()],
            get_hours=self._get_working_hours,
            get_used_minutes=lambda day: self.get_task_minutes(day, changed_ids) + placed_minutes.get(day, 0),
            daily_minutes=self.get_daily_minutes(),
            days_off=(settings and settings.weekend_days) or [],
            now=datetime.now(),
            starts_later=bool(wishes.later_start_words),
            earliest_time=max((rule.earliest_time for rule in rules if rule.earliest_time), default=None),
            latest_time=min((rule.latest_time for rule in rules if rule.latest_time), default=None),
            pause_minutes=BREAK_MINUTES if wishes.break_minutes is None else wishes.break_minutes,
            most_per_day=most_per_day,
            placed=placed,
        )
        is_changed = False
        for (action, *_), task, start in zip(flexible, tasks, packer.pack(tasks)):
            if start == task.start:
                continue
            is_changed = True
            patch, _ = self.get_patch_and_task(action)
            patch.start_time = start.isoformat()
            action.weekday = WEEKDAYS[start.weekday()]
            action.reason = None  # It explains the other time
        if is_changed:
            plan.summary = None
        if wishes.break_words and wishes.break_minutes is None:
            plan.warnings.append(f"Check the breaks between the tasks: '{wishes.break_words}' is not clear.")

    def get_patch_and_task(self, action) -> tuple:
        """What a create or update action sets, and the task it changes, if any."""
        if action.type == "create_task":
            return action.task, None
        return action.set, self.db.get(Task, action.task_id)

    def _find_free_start(self, slot: PlannedSlot, slots: List[PlannedSlot]) -> datetime | None:
        """First start on the slot's day where it fits: after the requested time, else before."""
        opening, closing = self._get_working_hours(slot.start.date())
        length = slot.end - slot.start
        others = sorted((s for s in slots if s is not slot), key=lambda s: s.start)

        for earliest in (max(slot.start, opening), opening):
            start = earliest
            for other in others:
                if other.start < start + length and other.end > start:
                    start = other.end
            if start + length <= closing and start >= datetime.now():
                return start
        return None

    def name_doubtful_days(self, plan: SchedulePlan, rejected: List[SchedulePlan]) -> None:
        """Tell the user when the model insists on a date that is not the weekday it names or named before."""
        doubts = {}
        for earlier in rejected:
            doubts.update({(title, day): named for title, day, named in self._get_days(earlier) if named is not None})
        for title, day, named in self._get_days(plan):
            if named is None:
                named = doubts.get((title, day))  # It may have put the weekday right instead of the date
            if named is not None:
                plan.warnings.append(
                    f"Check the day of '{title}': it is planned for {WEEKDAYS[day.weekday()]}, "
                    f"but the assistant spoke of {WEEKDAYS[named]}."
                )

    def _get_days(self, plan: SchedulePlan) -> List[tuple[str, date, Optional[int]]]:
        """Title, day and the number of the named weekday, if it is another one, of each planned task."""
        days = []
        for action in plan.actions:
            if action.type not in ("create_task", "update_task"):
                continue
            patch, task = self.get_patch_and_task(action)
            title = patch.title or (task and task.title)
            if patch.start_time and title:
                start = parse_llm_datetime(patch.start_time)
                days.append((title, start.date(), self._get_other_weekday(action.weekday, start)))
        return days

    @staticmethod
    def _get_other_weekday(weekday: Optional[str], start: datetime) -> Optional[int]:
        """The number of the named weekday, if the date is another one."""
        named = next(
            (i for i, name in enumerate(WEEKDAYS) if name.casefold() == (weekday or "").strip().casefold()),
            None,
        )
        return None if named == start.weekday() else named

    def _validate_weekdays(self, plan: SchedulePlan, result: ValidationResult):
        """Not for long plans: there the model spreads tasks by date and only miscounts the days."""
        for idx, action in enumerate(plan.actions):
            if action.type not in ("create_task", "update_task"):
                continue
            start_time = (action.task if action.type == "create_task" else action.set).start_time
            if start_time and (len(plan.actions) == 1 or action.time_choice != "assistant"):
                self._validate_weekday(action.weekday, parse_llm_datetime(start_time), idx, result)

    @staticmethod
    def _validate_weekday(
        weekday: Optional[str], start: datetime, idx: int, result: ValidationResult
    ):
        """Small models name the right day and then write the date of another one."""
        named = AIValidator._get_other_weekday(weekday, start)
        if named is None:
            return
        today = date.today()
        nearest = today + timedelta(days=(named - today.weekday()) % 7)
        result.add_error(
            idx,
            "wrong_date",
            f"{start.date().isoformat()} is a {WEEKDAYS[start.weekday()]}, not a {WEEKDAYS[named]}. "
            f"The nearest {WEEKDAYS[named]} is {nearest.isoformat()}, "
            f"then {(nearest + timedelta(days=7)).isoformat()}. "
            f"If the date is right, write weekday {WEEKDAYS[start.weekday()]}. "
            "Keep everything else as it is, also time_choice",
        )

    @staticmethod
    def _validate_limits(
        action: CreateTaskAction | UpdateTaskAction,
        title: str,
        task: Optional[Task],
        start: Optional[datetime],
        idx: int,
        result: ValidationResult,
    ):
        """Keep the task inside its first and last day."""
        patch = action.task if action.type == "create_task" else action.set
        today = date.today()
        for name in ("not_before", "deadline"):
            limit = getattr(patch, name)
            if limit is not None and limit < today and limit != getattr(task, name, None):
                result.add_error(idx, "invalid_time", f"{name} {limit.isoformat()} is in the past")
                return

        not_before = patch.not_before or getattr(task, "not_before", None)
        deadline = patch.deadline or getattr(task, "deadline", None)
        old_limits = (getattr(task, "not_before", None), getattr(task, "deadline", None))
        has_new_limits = (not_before, deadline) != old_limits
        if has_new_limits and not is_possible_window(not_before, deadline):
            message = f"'{title}' cannot have not_before {not_before.isoformat()} after its deadline {deadline.isoformat()}"
            user_message = f'"{title}" would have its first day after its deadline'
            result.add_error(idx, "invalid_time", message, user_message=user_message)
            return

        # New limits also count for the time that the task keeps
        stays_scheduled = task is not None and task.status == TaskStatus.SCHEDULED and patch.status is None
        if start is None and has_new_limits and stays_scheduled:
            start = task.start_time
        if start is None:
            return
        if not_before and start.date() < not_before:
            message = f"'{title}' may not be done before {not_before.isoformat()}"
            result.add_error(idx, "wrong_date", message)
        elif deadline and today <= deadline < start.date():
            message = f"'{title}' must be done by {deadline.isoformat()}. Choose an earlier day"
            result.add_error(idx, "wrong_date", message)

    def _validate_create_task(
        self, action: CreateTaskAction, idx: int, result: ValidationResult, slots: dict
    ):
        payload = action.task

        # Small models often copy a backlog task instead of scheduling it
        backlog = self.db.query(Task).filter(Task.status == TaskStatus.BACKLOG).all()
        for task in backlog:
            if task.title.strip().casefold() == payload.title.strip().casefold():
                result.add_error(
                    idx,
                    "duplicate",
                    f"'{task.title}' is already in the backlog. "
                    f"Use update_task with task_id {task.id} instead of create_task",
                )
                return

        start_dt = parse_llm_datetime(payload.start_time) if payload.start_time else None
        self._validate_limits(action, payload.title, None, start_dt, idx, result)
        if payload.status != "scheduled" or start_dt is None:
            return

        if start_dt < datetime.now():
            result.add_error(
                idx,
                "invalid_time",
                f"Cannot create task in the past: {payload.start_time}",
                user_message=f'The time planned for "{payload.title}" has already passed',
            )
            return

        end_dt = start_dt + timedelta(minutes=payload.duration_minutes)
        slots[f"new-{idx}"] = PlannedSlot(
            payload.title, start_dt, end_dt, idx, action.time_choice == "user"
        )

    def _validate_update_task(
        self, action: UpdateTaskAction, idx: int, result: ValidationResult, slots: dict
    ):
        task = self.db.query(Task).filter(Task.id == action.task_id).first()
        if not task:
            result.add_error(
                idx,
                "not_found",
                f"Task with ID {action.task_id} not found",
                user_message="A task from the plan does not exist",
            )
            return

        if task.recurring_template_id is not None:
            result.add_error(
                idx,
                "logic_error",
                f"Task ID {action.task_id} was generated from a recurring template. Modify the template instead.",
            )
            return

        patch = action.set
        start_dt = parse_llm_datetime(patch.start_time) if patch.start_time else None
        self._validate_limits(action, task.title, task, start_dt, idx, result)
        current = slots.get(task.id)
        current_start = current.start if current else task.start_time

        next_status = self._resolve_next_status(task, patch)
        next_start = start_dt or current_start
        if next_status == TaskStatus.BACKLOG.value:
            next_start = None

        if task.is_fixed and task.start_time is not None and next_start != task.start_time:
            result.add_error(
                idx,
                "logic_error",
                f"Task ID {action.task_id} is fixed and cannot be moved",
                user_message=f'"{task.title}" is fixed and cannot be moved',
            )
            return

        if next_status != TaskStatus.SCHEDULED.value:
            slots.pop(task.id, None)
            return

        if next_start is None:
            result.add_error(
                idx,
                "logic_error",
                f"Task ID {action.task_id} is being scheduled without a start_time",
            )
            return

        if next_start != current_start and next_start < datetime.now():
            result.add_error(
                idx,
                "invalid_time",
                f"Cannot move task to the past: {next_start.isoformat(timespec='seconds')}",
                user_message=f'The time planned for "{task.title}" has already passed',
            )
            return

        if patch.duration_minutes:
            duration = timedelta(minutes=patch.duration_minutes)
        elif current:
            duration = current.end - current.start
        else:
            duration = timedelta(minutes=task.duration_minutes)

        next_end = next_start + duration
        if current and (current.start, current.end) == (next_start, next_end):
            return  # Only the details change, the slot stays as it was

        slots[task.id] = PlannedSlot(
            patch.title or task.title, next_start, next_end, idx, action.time_choice == "user"
        )

    def _validate_delete_task(
        self, action: DeleteTaskAction, idx: int, result: ValidationResult, slots: dict
    ):
        task = self.db.query(Task).filter(Task.id == action.task_id).first()
        if not task:
            result.add_error(
                idx,
                "not_found",
                f"Task with ID {action.task_id} not found",
                user_message="A task from the plan does not exist",
            )
            return

        if task.recurring_template_id is not None:
            result.add_error(
                idx,
                "logic_error",
                f"Task ID {action.task_id} was generated from a recurring template. Delete the template instead.",
            )
            return

        slots.pop(task.id, None)

    def _validate_create_recurring(
        self,
        action: CreateRecurringAction,
        idx: int,
        result: ValidationResult,
    ):
        payload = action.template
        recurrence_type, recurrence_pattern = build_recurrence(payload.days)
        time_value = parse_llm_time(payload.time)

        existing = (
            self.db.query(RecurringTemplate)
            .filter(
                RecurringTemplate.title == payload.title,
                RecurringTemplate.time == time_value,
                RecurringTemplate.recurrence_type == recurrence_type,
                RecurringTemplate.is_active == True,
            )
            .first()
        )

        if existing and existing.recurrence_pattern == recurrence_pattern:
            result.add_error(
                idx,
                "logic_error",
                f"Recurring template '{payload.title}' at {payload.time} already exists",
            )

    def _find_template(
        self, template_id: int, idx: int, result: ValidationResult
    ) -> Optional[RecurringTemplate]:
        template = self.db.get(RecurringTemplate, template_id)
        if template is None:
            result.add_error(
                idx,
                "not_found",
                f"Recurring template with ID {template_id} not found",
                user_message="A recurring task from the plan does not exist",
            )
        return template

    def _validate_delete_recurring(
        self,
        action: DeleteRecurringAction,
        idx: int,
        result: ValidationResult,
        slots: dict,
    ):
        template = self._find_template(action.template_id, idx, result)
        if template is None:
            return

        # Mirrors delete_future_tasks: today's occurrence stays on the calendar
        tomorrow = datetime.combine(datetime.now().date() + timedelta(days=1), time_type.min)
        for task in template.tasks:
            if task.start_time is not None and task.start_time >= tomorrow:
                slots.pop(task.id, None)

    def _validate_remember(self, action: RememberAction, idx: int, result: ValidationResult):
        for note in self.db.query(Note).all():
            if note.text.casefold() == action.note.casefold():
                result.add_error(idx, "duplicate", f"Already remembered: '{note.text}'. Leave it out")
                return

    def _validate_forget(self, action: ForgetAction, idx: int, result: ValidationResult):
        note = self.db.get(Note, action.note_id)
        if note is None:
            result.add_error(idx, "not_found", f"Note with ID {action.note_id} not found")
        else:
            action.note = note.text

    def _resolve_next_status(self, task: Task, patch) -> str:
        if patch.status is not None:
            return patch.status
        if patch.start_time is not None:
            return TaskStatus.SCHEDULED.value
        return task.status.value if hasattr(task.status, "value") else str(task.status)


class AIExecutor:
    """Execute validated AI actions in a single transaction."""

    def __init__(self, db: Session):
        self.db = db

    def execute_plan(self, plan: SchedulePlan) -> dict:
        summary = {
            "created_tasks": [],
            "updated_tasks": [],
            "deleted_tasks": [],
            "created_recurring": [],
            "updated_recurring": [],
            "deleted_recurring": [],
            "created_notes": [],
            "deleted_notes": [],
        }

        try:
            for action in plan.actions:
                if action.type == "create_task":
                    task_id = self._execute_create_task(action)
                    summary["created_tasks"].append(task_id)
                elif action.type == "update_task":
                    self._execute_update_task(action)
                    summary["updated_tasks"].append(action.task_id)
                elif action.type == "delete_task":
                    self._execute_delete_task(action)
                    summary["deleted_tasks"].append(action.task_id)
                elif action.type == "create_recurring":
                    template_id = self._execute_create_recurring(action)
                    summary["created_recurring"].append(template_id)
                elif action.type == "update_recurring":
                    self._execute_update_recurring(action)
                    summary["updated_recurring"].append(action.template_id)
                elif action.type == "delete_recurring":
                    self._execute_delete_recurring(action)
                    summary["deleted_recurring"].append(action.template_id)
                elif action.type == "remember":
                    note = Note(text=action.note)
                    self.db.add(note)
                    self.db.flush()
                    summary["created_notes"].append(note.id)
                elif action.type == "forget":
                    self.db.delete(self.db.get(Note, action.note_id))
                    summary["deleted_notes"].append(action.note_id)

            self.db.commit()
            return summary
        except Exception as exc:
            self.db.rollback()
            raise Exception(f"Failed to execute plan: {str(exc)}") from exc

    def _execute_create_task(self, action: CreateTaskAction) -> int:
        payload = action.task
        status = TaskStatus.SCHEDULED if payload.status == "scheduled" else TaskStatus.BACKLOG

        start_time = parse_llm_datetime(payload.start_time) if payload.start_time else None
        end_time = (
            start_time + timedelta(minutes=payload.duration_minutes)
            if start_time is not None
            else None
        )

        task = Task(
            title=payload.title,
            description=payload.description,
            duration_minutes=payload.duration_minutes,
            is_fixed=payload.is_fixed,
            status=status,
            start_time=start_time,
            end_time=end_time,
            not_before=payload.not_before,
            deadline=payload.deadline,
            reminder_minutes=self._get_reminder(payload.reminder_minutes),
        )

        self.db.add(task)
        self.db.flush()
        return task.id

    def _execute_update_task(self, action: UpdateTaskAction):
        task = self.db.query(Task).filter(Task.id == action.task_id).first()
        if not task:
            raise Exception(f"Task {action.task_id} not found")

        patch = action.set

        if patch.title is not None:
            task.title = patch.title
        if patch.description is not None:
            task.description = patch.description
        if patch.duration_minutes is not None:
            task.duration_minutes = patch.duration_minutes
        if patch.is_fixed is not None:
            task.is_fixed = patch.is_fixed
        if patch.not_before is not None:
            task.not_before = patch.not_before
        if patch.deadline is not None:
            task.deadline = patch.deadline
        if patch.reminder_minutes is not None:
            task.reminder_minutes = self._get_reminder(patch.reminder_minutes)

        next_status = patch.status
        if next_status is None and patch.start_time is not None:
            next_status = TaskStatus.SCHEDULED.value

        if next_status is not None:
            task.status = TaskStatus(next_status)

        if patch.status == TaskStatus.BACKLOG.value:
            task.start_time = None
            task.end_time = None
            return

        if patch.start_time is not None:
            task.start_time = parse_llm_datetime(patch.start_time)

        if task.start_time is not None and task.status in (TaskStatus.SCHEDULED, TaskStatus.DONE):
            task.end_time = task.start_time + timedelta(minutes=task.duration_minutes)

    def _execute_delete_task(self, action: DeleteTaskAction):
        task = self.db.query(Task).filter(Task.id == action.task_id).first()
        if not task:
            raise Exception(f"Task {action.task_id} not found")

        self.db.delete(task)

    def _execute_create_recurring(self, action: CreateRecurringAction) -> int:
        payload = action.template
        recurrence_type, recurrence_pattern = build_recurrence(payload.days)

        template = RecurringTemplate(
            title=payload.title,
            description=None,
            duration_minutes=payload.duration_minutes,
            is_fixed=False,
            time=parse_llm_time(payload.time),
            recurrence_type=recurrence_type,
            recurrence_pattern=recurrence_pattern,
            reminder_minutes=self._get_reminder(payload.reminder_minutes),
            is_active=True,
        )

        self.db.add(template)
        self.db.flush()
        return template.id

    def _execute_update_recurring(self, action: UpdateRecurringAction):
        template = self.db.get(RecurringTemplate, action.template_id)
        if not template:
            raise Exception(f"Recurring template {action.template_id} not found")

        template.reminder_minutes = self._get_reminder(action.set.reminder_minutes)
        for task in template.tasks:
            if task.status == TaskStatus.SCHEDULED and task.start_time and task.start_time >= datetime.now():
                task.reminder_minutes = template.reminder_minutes

    @staticmethod
    def _get_reminder(value: int | str | None) -> Optional[int]:
        """As the database keeps it: empty means as in the settings."""
        return None if value == "usual" else value

    def _execute_delete_recurring(self, action: DeleteRecurringAction):
        template = self.db.query(RecurringTemplate).filter(RecurringTemplate.id == action.template_id).first()
        if not template:
            raise Exception(f"Recurring template {action.template_id} not found")

        delete_template(self.db, template)


class AIAgent:
    """LLM-backed agent with validation and retry loop."""

    def __init__(self, db: Session):
        self.db = db
        self.validator = AIValidator(db)
        self.max_attempts = 3

    async def generate_plan(
        self,
        user_prompt: str,
        context: dict,
        history: Optional[List[tuple[str, SchedulePlan, bool]]] = None,
    ) -> tuple[SchedulePlan, List[str]]:
        """History holds the earlier turns: the request, the reply, and if it was applied."""
        conversation: List[dict] = []
        limits = await self._find_limits(context.get("backlog_tasks", []))
        system_prompt = self._build_system_prompt(context)
        request_messages = self._build_request(user_prompt, history or [])

        user_problem = ""
        rejected: List[SchedulePlan] = []

        for attempt in range(1, self.max_attempts + 1):
            messages = [
                {"role": "system", "content": system_prompt},
                *request_messages,
            ]
            messages.extend(conversation)

            # Provider failures (no key, no network, unknown model) are not the
            # model's mistake, so they go straight to the user instead of a retry.
            response_text = await self._call_llm(messages)
            normalized_response = self._normalize_json_response(response_text or "")
            conversation.append({"role": "assistant", "content": normalized_response})

            try:
                plan = SchedulePlan.model_validate_json(normalized_response)
            except PydanticValidationError as exc:
                problem = user_problem = "The model did not return a plan in the expected format"
                correction = (
                    "Your JSON did not match the required schema.\n"
                    f"{self._format_schema_errors(exc)}\n"
                    "Return one corrected JSON object only."
                )
            else:
                merge_updates(plan)
                move_warnings = await self._check_moves(plan, user_prompt, history or [])
                self.validator.keep_clock_times(plan)
                self.validator.add_known_limits(plan, limits)
                if len(self.validator.get_flexible_actions(plan)) > 1:
                    plan.warnings = []  # They are about times that do not stay
                self.validator.hold_back_early_tasks(plan)
                is_several = len(self.validator.get_flexible_actions(plan)) > 1
                if is_several or self.validator.has_day_off_choice(plan):
                    titles = [title for title, _ in self._get_flexible_tasks(plan)]
                    wishes = await self._find_time_wishes(titles, user_prompt, history or [])
                    if not wishes and not is_several:
                        wishes = FoundWishes(tasks=[])  # Without a clear answer a single task leaves the day off too
                    if wishes:
                        self.validator.pack_days(plan, wishes, await self._find_habits(plan))
                validation_result = self.validator.validate_plan(plan, check_weekdays=attempt < self.max_attempts)
                if validation_result.is_valid:
                    self.validator.name_left_out_tasks(plan, limits)
                    self.validator.name_taken_days(plan)
                    self.validator.name_changed_tasks(plan)
                    self.validator.name_doubtful_days(plan, rejected)
                    plan.warnings.extend(move_warnings)
                    return plan, [msg["content"] for msg in conversation]

                rejected.append(plan)
                questions = [e.question for e in validation_result.errors if e.question]
                if questions:
                    # The user asked for this very time, so the model must not pick another
                    answer = SchedulePlan(
                        intent=plan.intent,
                        response_type=AIResponseType.CLARIFY,
                        questions=questions,
                    )
                    return answer, [msg["content"] for msg in conversation]

                problem = "; ".join(error.message for error in validation_result.errors)
                user_problem = validation_result.for_user()
                correction = self._format_validation_errors(validation_result)

            logger.info("AI attempt %s/%s rejected: %s", attempt, self.max_attempts, problem)
            conversation.append({"role": "user", "content": correction})

        raise Exception(
            f"The assistant did not find a plan that works. {user_problem}. "
            "Try again or say it in other words."
        )

    async def _check_moves(
        self, plan: SchedulePlan, user_prompt: str, history: List[tuple[str, SchedulePlan, bool]]
    ) -> List[str]:
        """Keep the old clock time of a move for which the user has named none, and work out a shift of it.

        Returns what the user should look at before applying the plan.
        """
        messages = self._get_requests(user_prompt, history)
        text = "\n".join(messages)
        moves = self.validator.get_doubtful_moves(plan, has_shift=bool(find_shifts(text) or count_unclear_shifts(text)))
        if not moves:
            return []
        titles = [self.db.get(Task, action.task_id).title for action in moves]
        is_only_task = sum(action.type == "update_task" for action in plan.actions) == 1
        requests = [
            MoveRequest(
                messages,
                is_only_task,
                planned=parse_llm_datetime(action.set.start_time),
                planned_shift=self.validator.get_clock_shift(action),
                proposed_shift=self._get_proposed_shift(action.task_id, history),
                title=title,
                other_tasks=self._find_mentioned_tasks(plan, action, text),
            )
            for action, title in zip(moves, titles)
        ]

        def read(found: Optional[FoundMoves]) -> List[ClockChange]:
            rows = _put_numbers_right(found.tasks, titles) if found else []
            is_shift_left = self._has_unused_shift(found, requests[0], len(moves))
            day_words = [row.day_words for row in rows if row.day_words]
            is_all_assistant = all(action.time_choice == "assistant" for action in moves)
            changes = []
            for n, (action, request) in enumerate(zip(moves, requests), 1):
                own_rows = [row for row in rows if row.n == n]
                change = _join_clock_changes([_read_clock_change(row, request) for row in own_rows])
                shifts = {shift.minutes for shift in request.shifts}
                if change == ClockChange() and (action.time_choice != "assistant" or is_all_assistant):
                    if request.names_planned_time():
                        change.is_plan_right = True
                    elif is_shift_left or request.planned_shift in shifts or request.names_own_shift():
                        change.doubt = "says nothing about the shift, although the message may have one for it"
                    elif not own_rows and action.time_choice == "user":
                        change.doubt = "is missing"  # But the model may leave out one that the assistant has moved
                elif change.shift in shifts and request.planned_shift in shifts - {change.shift}:
                    change.doubt = "may have the shift of another task"
                # The same words for two tasks may be about only one of them
                own_days = [words for row in own_rows if day_words.count(words := row.day_words) == 1]
                change.day_words = next((words for words in own_days if _is_said(words, text)), None)
                changes.append(change)
            return changes

        def find_problem(found: FoundMoves) -> str:
            return "\n".join(f"- Task {n} {change.doubt}." for n, change in enumerate(read(found), 1) if change.doubt)

        found = await self._ask(
            MOVES_PROMPT,
            "Message:\n" + text + "\n\nTasks:\n" + "\n".join(f"{n}. {title}" for n, title in enumerate(titles, 1)),
            FoundMoves,
            attempts=2,
            find_problem=find_problem,
        )
        warnings = []
        for action, title, request, change in zip(moves, titles, requests, read(found)):
            if change.shift:
                day_texts = [change.day_words] if change.day_words else []
                if len(plan.actions) == 1:
                    day_texts += reversed(messages)  # With more tasks a day may be that of another one
                warnings += self.validator.shift_clock_time(plan, action, change.shift, day_texts)
                if change.doubt or not change.is_checked:
                    warnings.append(
                        f"Check the time of '{title}': the assistant took the shift for {format_shift(change.shift)}."
                    )
                continue
            if change.doubt:
                warnings.append(f"Check the time of '{title}': the assistant is not sure about it.")
                if any(request.is_planned(shift.minutes) for shift in request.shifts):
                    action.time_choice = "user"  # The plan did follow the message, so its time stays
            if change.is_plan_right:
                action.time_choice = "user"
                if change.is_unsure:
                    warnings.append(f"Check the time of '{title}': the assistant is not sure about it.")
            is_kept = change.is_named or change.is_plan_right or change.doubt and not change.is_made_up
            if not is_kept and action.time_choice == "user" and self.validator.is_on_another_day(action):
                action.time_choice = "same"
        return warnings

    @staticmethod
    def _has_unused_shift(found: Optional[FoundMoves], request: MoveRequest, count: int) -> bool:
        """Whether the message has a shift that no row of the reply is about."""
        used = []
        unclear = count_unclear_shifts(request.messages[-1])
        for row in found.tasks if found else []:
            if row.n is None or str(row.n).strip().isdigit() and not 0 < int(row.n) <= count:
                continue  # About no task at all. A title may be that of a task that the plan leaves alone
            words = [words for words in (row.shift_words, row.clock_words, row.part_words) if words]
            used += [shift for text in words for shift in find_quoted_shifts(text, request.messages[-1])]
            used += [shift for text in words for shift in find_quoted_shifts(text, request.text)]
            unclear -= bool(row.shift_words) and not find_quoted_shifts(row.shift_words, request.text)
            used += [shift for shift in request.shifts if not words and shift.minutes == row.shift_minutes]
        return unclear > 0 or any(shift not in used for shift in request.shifts)

    def _find_mentioned_tasks(
        self, plan: SchedulePlan, action: UpdateTaskAction, text: str
    ) -> List[tuple[str, List[datetime]]]:
        """The other tasks that the message mentions, with their starts and ends around the move."""
        new_starts = {
            other.task_id: parse_llm_datetime(other.set.start_time)
            for other in plan.actions if other.type == "update_task" and other.set.start_time
        }
        days = {new_starts[action.task_id].date(), self.db.get(Task, action.task_id).start_time.date()}
        tasks = []
        for task in self.db.query(Task).filter(Task.id != action.task_id):
            if mentions(text, task.title):
                starts = [start for start in (task.start_time, new_starts.get(task.id)) if start]
                near = [start for start in starts if start.date() in days or task.id in new_starts]
                length = timedelta(minutes=task.duration_minutes)
                tasks.append((task.title, [moment for start in near for moment in (start, start + length)]))
        return tasks

    def _get_proposed_shift(self, task_id: int, history: List[tuple[str, SchedulePlan, bool]]) -> int:
        """By how many minutes the last plan that was not applied moves the clock time of the task."""
        for _, plan, is_applied in reversed(history):
            for action in [] if is_applied else plan.actions:
                if action.type == "update_task" and action.task_id == task_id and action.set.start_time:
                    return self.validator.get_clock_shift(action)
        return 0

    @staticmethod
    def _get_requests(user_prompt: str, history: List[tuple[str, SchedulePlan, bool]]) -> List[str]:
        """The message with the earlier ones it goes on from."""
        return [request for request, _, is_applied in history if not is_applied] + [user_prompt]

    async def _find_time_wishes(
        self, titles: List[str], user_prompt: str, history: List[tuple[str, SchedulePlan, bool]]
    ) -> Optional[FoundWishes]:
        """Ask which days and times come from the user, and if the plan starts later than today.

        A small model gets this wrong while it plans.
        """
        requests = self._get_requests(user_prompt, history)
        found = await self._ask(
            WISHES_PROMPT,
            "Message:\n" + "\n".join(requests) + "\n\nTasks:\n"
            + "\n".join(f"{n}. {title}" for n, title in enumerate(titles, 1)),
            FoundWishes,
        )
        if found is None:
            return None

        # Only what the user really wrote counts
        found.tasks = _put_numbers_right(found.tasks, titles)
        for wish in found.tasks:
            texts = (*requests, titles[wish.n - 1])
            wish.clock_words = wish.clock_words if _is_said(wish.clock_words, *texts) else None
            wish.day_words = wish.day_words if _is_said(wish.day_words, *texts) else None
            wish.part_of_day = wish.part_of_day if _is_said(wish.part_words, *texts) else None
        if not _is_said(found.later_start_words, *requests):
            found.later_start_words = None
        if not _is_said(found.spread_words, *requests):
            found.spread_words = None
        if not _is_said(found.order_words, *requests):
            found.order_words = None
        if not _is_said(found.break_words, *requests):
            found.break_words = found.break_minutes = None
        elif (found.break_minutes or 0) > MAX_BREAK_MINUTES:
            found.break_minutes = None
        return found

    async def _find_habits(self, plan: SchedulePlan) -> List[Habit]:
        """Ask which tasks the notes about the user apply to. Next to a message they are overlooked."""
        notes = [note.text for note in self.db.query(Note).order_by(Note.id)]
        if not notes:
            return []
        tasks = (
            f"{n}. {title} ({minutes} min)"
            for n, (title, minutes) in enumerate(self._get_flexible_tasks(plan), 1)
        )
        found = await self._ask(
            HABITS_PROMPT, "Habits:\n" + "\n".join(notes) + "\n\nTasks:\n" + "\n".join(tasks), FoundHabits
        )
        return found.habits if found else []

    def _get_flexible_tasks(self, plan: SchedulePlan) -> List[tuple[str, int]]:
        """Titles and minutes, in the order of the flexible actions."""
        tasks = []
        for action in self.validator.get_flexible_actions(plan):
            patch, task = self.validator.get_patch_and_task(action)
            tasks.append((patch.title or task.title, patch.duration_minutes or task.duration_minutes))
        return tasks

    async def _ask(self, prompt: str, question: str, answer_type, attempts: int = 1, find_problem=None):
        """One short question to the model. None if no reply is usable.

        With more attempts it is asked again about a wrong format and about what find_problem says.
        """
        messages = [{"role": "system", "content": prompt}, {"role": "user", "content": question}]
        answer = None
        for _ in range(attempts):
            reply = self._normalize_json_response(await self._call_llm(messages) or "")
            try:
                answer = answer_type.model_validate_json(reply)
                problem = find_problem(answer) if find_problem else ""
            except PydanticValidationError as exc:
                problem = f"Your JSON did not match the format.\n{self._format_schema_errors(exc)}"
            if not problem:
                return answer
            logger.info("AI reply is not usable as %s: %s", answer_type.__name__, reply)
            messages += [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": f"{problem}\nReturn the whole JSON corrected."},
            ]
        return answer

    async def _find_limits(self, tasks: List[dict]) -> Dict[int, DateLimits]:
        """Read limits such as "after January 4" from the texts of tasks that have none set.

        While it plans, a small model overlooks them or takes "after" for a deadline.
        Asked only about them, it gets them right. The tasks are updated in place.
        """
        unclear = [
            task
            for task in tasks
            if not task.get("not_before")
            and not task.get("deadline")
            and re.search(r"\d", f"{task['title']} {task.get('description') or ''}")
        ]
        if not unclear:
            return {}

        today = date.today()
        texts = "\n".join(
            f"ID {task['id']}: {task['title']}. {task.get('description') or ''}" for task in unclear
        )
        prompt = LIMITS_PROMPT.format(today=today, weekday=WEEKDAYS[today.weekday()])
        reply = _limit_replies.get((prompt, texts))
        if reply is None:
            reply = await self._call_llm(
                [{"role": "system", "content": prompt}, {"role": "user", "content": texts}]
            )
            _limit_replies.clear()  # Only the last one can come up again
            _limit_replies[prompt, texts] = reply
        try:
            found = FoundLimits.model_validate_json(self._normalize_json_response(reply or ""))
        except PydanticValidationError:
            logger.info("AI reply about date limits is not usable: %s", reply)
            return {}

        by_id = {task["id"]: task for task in unclear}
        limits = {}
        for item in found.tasks:
            is_past = any(day and day < today for day in (item.not_before, item.deadline))
            if item.id in by_id and not is_past and (item.not_before or item.deadline):
                limits[item.id] = item
                by_id[item.id].update(not_before=item.not_before, deadline=item.deadline)
        return limits

    @staticmethod
    def _build_request(
        user_prompt: str, history: List[tuple[str, SchedulePlan, bool]]
    ) -> List[dict]:
        messages = []
        note = ""
        for prompt, plan, applied in history[-MAX_HISTORY_TURNS:]:
            reply = plan.model_dump_json(exclude_none=True)
            messages.append({"role": "user", "content": note + prompt})
            messages.append({"role": "assistant", "content": reply})
            note = ""
            if plan.response_type == AIResponseType.PLAN:
                note = PLAN_APPLIED_NOTE if applied else PLAN_PENDING_NOTE
        messages.append({"role": "user", "content": note + user_prompt})
        return messages

    def _build_system_prompt(self, context: dict) -> str:
        settings = context.get("settings", {})
        explanation_mode = "enabled" if context.get("include_explanation", True) else "disabled"

        # The fixed rules go first: servers cache the start of a prompt, which makes
        # repeated requests much faster on a local model.
        return f"""You are a scheduling assistant for a task planner. Understand the user's language and respond with exactly one JSON object that matches the contract below. The rules come first, then the current schedule.

HOW TO WORK
First write the intent: what the user wants, in one sentence. Then handle the time of each task by its intent:
- The user named a clock time ("move it to Friday at 15:00"): use exactly that time and set time_choice to "user", even if the time is taken.
- The user shifts a task ("a day later", "an hour earlier", "to next week"): move it by exactly that much and keep the rest. A task at 18:00 moved a day later stays at 18:00. Set time_choice to "user".
- The user moves a scheduled task to another day without a clock time ("move it to Friday"): put the new date into start_time and set time_choice to "same". The app then keeps the clock time.
- The user did not name a clock time ("find time for the report", "plan my backlog", "find a better time on Friday"): you choose the best time and set time_choice to "assistant". Stay inside the day, part of the day or period the user named: "late March" means March 21 to 31, not earlier. Choose only free times, see DATES. Look as far ahead as the request needs, but do not put things off without a reason.
Choose the best time like a good personal assistant, not just the first free one: demanding work in the fresh hours of the day, errands and light tasks later, meals and sleep left alone, urgent things first, and no work on days off. When you plan several tasks, fill one day after another: put them close together from the first suitable day on, and go to the next day only when that day has no room left, see DATES. But if the user says how to spread them, such as "one a day" or "every other day", choose the days exactly so. The app keeps your order and works out the exact times. In reason, say why this time suits this task, in at most 15 words.
A task can have date limits. not_before is the first day it may be done, deadline is the last one. "After January 4" means not_before is January 5, because January 4 itself is excluded, and it is not a deadline. "By December 31" or "until December 31" means deadline is December 31. Look for such words in the title, the description and the request, in any language, and write the limits into the action, also when the task only goes to the backlog. A limit belongs only to the task it was said about. Never choose a day outside the limits. If the user plans one week and a task may only be done later, write only its limits into set, without status and start_time.
A reminder is a notice some time before a task starts. Set reminder_minutes only if the user asks for a reminder before a task: "remind me 2 hours before" is 120, "a day before" is 1440, "when it starts" is 0, "no reminder" is -1, "the usual reminder" is "usual". Otherwise keep it null and never suggest one. "Remind me tomorrow at 15:00 to call mom" is a new task at 15:00 and reminder_minutes stays null.

RESPONSE CONTRACT
{{
  "intent": "what the user wants",
  "response_type": "plan",
  "actions": [
    {{
      "type": "create_task",
      "weekday": "Monday",
      "time_choice": "assistant",
      "reason": "why this time suits this task",
      "task": {{
        "title": "Task title",
        "description": null,
        "duration_minutes": 60,
        "is_fixed": false,
        "status": "scheduled",
        "not_before": null,
        "deadline": null,
        "reminder_minutes": null,
        "start_time": "2026-06-15T14:00:00"
      }}
    }},
    {{
      "type": "update_task",
      "task_id": 123,
      "weekday": "Monday",
      "time_choice": "user",
      "reason": null,
      "set": {{
        "status": "scheduled",
        "not_before": null,
        "deadline": null,
        "reminder_minutes": null,
        "start_time": "2026-06-15T16:00:00"
      }}
    }},
    {{
      "type": "delete_task",
      "task_id": 123
    }},
    {{
      "type": "create_recurring",
      "template": {{
        "title": "Gym",
        "time": "07:00",
        "duration_minutes": 60,
        "days": ["Mon", "Wed", "Fri"],
        "reminder_minutes": null
      }}
    }},
    {{
      "type": "update_recurring",
      "template_id": 5,
      "set": {{
        "reminder_minutes": 30
      }}
    }},
    {{
      "type": "delete_recurring",
      "template_id": 5
    }},
    {{
      "type": "remember",
      "note": "the user's own sentence, in the same words and the same language"
    }},
    {{
      "type": "forget",
      "note_id": 7
    }}
  ],
  "summary": "optional short explanation or null",
  "warnings": [],
  "questions": []
}}

RULES
1. Return valid JSON only. No markdown, no commentary outside the JSON object. Write titles and notes in the language of the user's request, do not translate them.
2. Use local ISO datetime format without timezone suffix: YYYY-MM-DDTHH:MM:SS.
   weekday is the day of the week of start_time in English. If the user named a day, write that day and copy its date from DATES.
3. Use "plan" when you have concrete executable changes. Every change must be in actions: a change that is only described in summary does not happen. The app shows the time of every change, so do not repeat times in summary, and do not count or list the changes there.
4. Use "clarify" only when you cannot tell which task or what change the user means. A missing time is not a reason to ask: choose it yourself.
5. Use "analyze" when the user is mainly asking for advice, evaluation, or strategy rather than direct changes.
6. Only "plan" responses may contain actions. "clarify" and "analyze" must use an empty actions array.
7. When explanation_mode is disabled, keep summary, warnings, and questions empty unless you must ask for clarification or provide analysis.
8. Never schedule tasks in the past.
9. Never overlap a scheduled task with another scheduled task. A task may start only when the previous one has ended.
10. To put a task into backlog, set status to "backlog" and omit start_time.
11. A task that is already listed below, also in the backlog, is changed with update_task and its ID. Use create_task only for a task that is not listed.
12. In update_task, put into "set" only the fields that change: title, description, duration_minutes, is_fixed, status, not_before, deadline, reminder_minutes, start_time.
13. Do not invent task IDs or template IDs. Use only the IDs in the context. If the user numbered a list, those numbers are not IDs. When the user plans the backlog, go through every task of it.
14. Do not modify or delete tasks generated from recurring templates. Use create_recurring or delete_recurring instead. update_recurring only changes the reminder of a template.
15. Respect the provided working hours unless the user explicitly asks otherwise.
16. Tasks marked (fixed) must keep their start time. Do not move them or put them into backlog.
17. Use "remember" when the user tells you something lasting about themselves or how they want to plan in general, such as habits, preferences or regular circumstances, or asks you to remember something. Copy the user's own words into note, do not translate, shorten or interpret them. Do not use it for tasks, for wishes about one task or one day, or for something listed under NOTES ABOUT THE USER. Use "forget" when a note is no longer true.
18. If a request is large or complex, you may split it into multiple concrete task actions.

CURRENT TIME
- local datetime: {context.get('current_time', 'N/A')}
- timezone: {context.get('timezone', 'local')}

SETTINGS
- work_start_time: {settings.get('work_start_time', '09:00')}
- work_end_time: {settings.get('work_end_time', '23:00')}
- weekend_days: {settings.get('weekend_days', [])}
- hours of tasks per day, at most: {settings.get('daily_task_hours', DEFAULT_DAILY_TASK_HOURS)}
- explanation_mode: {explanation_mode}

OVERDUE TASKS
{self._format_tasks(context.get('overdue_tasks', []))}

TODAY TASKS
{self._format_tasks(context.get('today_tasks', []))}

UPCOMING TASKS
{self._format_tasks(context.get('upcoming_tasks', []))}

BACKLOG TASKS (they already exist: schedule them with update_task and their ID)
{self._format_tasks(context.get('backlog_tasks', []))}

RECURRING TEMPLATES
{self._format_recurring(context.get('recurring_templates', []))}

DATES
Count from today, not from the date a task has now.
{self._format_calendar(settings)}
{self._format_notes(context.get('notes', []))}"""

    def _format_calendar(self, settings: dict) -> str:
        """This and the next two weeks day by day with free time, then later weeks.

        Dates are spelled out because small models get date arithmetic wrong.
        """
        names = {0: ", today", 1: ", tomorrow", 2: ", the day after tomorrow"}
        today = date.today()
        next_monday = today + timedelta(days=7 - today.weekday())
        headers = {
            today: "This week:",
            next_monday: "Next week:",
            next_monday + timedelta(days=7): "The week after next:",
        }
        lines = []
        later = next_monday + timedelta(weeks=DETAILED_WEEKS - 1)
        for offset in range((later - today).days):
            day = today + timedelta(days=offset)
            if day in headers:
                lines.append(headers[day])
            name = WEEKDAYS[day.weekday()] + names.get(offset, "")
            if day.weekday() in settings.get("weekend_days", []):
                name += ", day off"
            gaps = self.validator.find_free_gaps(day)
            free = ", ".join(f"{start:%H:%M}-{format_end(end)}" for start, end in gaps) or "nothing"
            room = max(0, self.validator.get_daily_minutes() - self.validator.get_task_minutes(day)) / 60
            lines.append(f"- {name} = {day.isoformat()}, room for {room:g}h of tasks, free: {free}")

        lines.append(
            "Later weeks, Monday to Sunday. Working hours are free there, except for the "
            "upcoming and recurring tasks above. Dates beyond this list are fine too:"
        )
        for week in range(LATER_WEEKS):
            monday = later + timedelta(weeks=week)
            sunday = monday + timedelta(days=6)
            lines.append(f"- {monday.isoformat()} to {sunday.isoformat()}, {sunday:%B}")
        return "\n".join(lines)

    def _format_tasks(self, tasks: List[dict]) -> str:
        if not tasks:
            return "(none)"

        lines = []
        for task in tasks:
            duration = task["duration_minutes"]
            slot = "backlog"
            if task.get("start_time"):
                start = datetime.fromisoformat(task["start_time"])
                end = start + timedelta(minutes=duration)
                slot = f"{start.strftime('%Y-%m-%dT%H:%M')} to {end.strftime('%H:%M')}"
            status = task.get("status", "unknown")
            description = task.get("description")
            details = f"ID {task['id']}: {task['title']} [{status}] {duration}m, {slot}"
            if task.get("is_fixed"):
                details += " (fixed)"
            if task.get("not_before"):
                details += f", not_before {task['not_before'].isoformat()}"
            if task.get("deadline"):
                details += f", deadline {task['deadline'].isoformat()}"
            if task.get("reminder_minutes") is not None:
                details += f", reminder_minutes {task['reminder_minutes']}"
            if description:
                details += f" | {description}"
            lines.append(details)

        return "\n".join(lines)

    def _format_recurring(self, templates: List[dict]) -> str:
        if not templates:
            return "(none)"

        lines = []
        for template in templates:
            time_value = template.get("time")
            if hasattr(time_value, "strftime"):
                time_value = time_value.strftime("%H:%M")
            duration = template.get("duration_minutes", "?")
            days = ", ".join(template.get("days", []))
            details = f"ID {template['id']}: {template['title']} at {time_value} {duration}m on {days}"
            if template.get("reminder_minutes") is not None:
                details += f", reminder_minutes {template['reminder_minutes']}"
            lines.append(details)

        return "\n".join(lines)

    def _format_notes(self, notes: List[dict]) -> str:
        if not notes:
            return ""  # Even an empty section makes small models look for a new time
        lines = "\n".join(f"ID {note['id']}: {note['text']}" for note in notes)
        return f"""
NOTES ABOUT THE USER
They are only for times that you choose, not for a time the user named or a task that only moves to another day. A time you choose must agree with every note that fits the task, even if an earlier time is free. "After lunch" means 13:00 or later, "in the evening" 18:00 or later.
{lines}
"""

    @staticmethod
    def _format_schema_errors(exc: PydanticValidationError) -> str:
        errors = exc.errors()[:MAX_SCHEMA_ERRORS]
        return "\n".join(
            f"- {'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in errors
        )

    def _format_validation_errors(self, result: ValidationResult) -> str:
        lines = ["Your previous JSON was rejected. Fix these errors:"]
        for error in result.errors:
            lines.append(
                f"- action #{error.action_index + 1} [{error.error_type}]: {error.message}"
            )
        lines.append("Return one corrected JSON object only.")
        return "\n".join(lines)

    def _normalize_json_response(self, response_text: str) -> str:
        # Reasoning models may put their thoughts before the answer
        normalized = re.sub(r"^\s*<think>.*?</think>", "", response_text, flags=re.DOTALL).strip()
        if normalized.startswith("```"):
            lines = normalized.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            normalized = "\n".join(lines).strip()
        return normalized

    async def _call_llm(self, messages: List[dict]) -> str:
        provider, models = get_selection(self.db)
        model = models[provider.id]
        logger.info("Using LLM: %s, %s", provider.id, model)
        return await complete_json(provider, model, messages, get_server_path(self.db))
