"""What to remind the user of. Plain rules: they are instant and do not need the AI model."""
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.settings import DEFAULT_REMINDER_MINUTES, MAX_REMINDER_MINUTES, REMINDERS_OFF, Settings, get_working_hours
from app.models.task import Task, TaskStatus
from app.services.recurring_tasks import GENERATION_DAYS, generate_recurring_tasks

MAX_LINES = 4


@dataclass
class Reminder:
    title: str
    text: str


def _join_lines(lines: List[str]) -> str:
    if len(lines) > MAX_LINES:
        lines = [*lines[: MAX_LINES - 1], f"and {len(lines) - MAX_LINES + 1} more"]
    return "\n".join(lines)


def _format_wait(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return " ".join([f"{hours} h"] * (hours > 0) + [f"{rest} min"] * (rest > 0))


class ReminderClock:
    """Finds the reminders whose moment came since the last look."""

    def __init__(self):
        self.last_look: Optional[datetime] = None

    def look(self, db: Session, now: datetime) -> List[Reminder]:
        settings = db.query(Settings).first()
        if settings is None:
            return []  # The page creates them when it opens for the first time
        if self.last_look is None or self.last_look.date() != now.date():
            # The calendar does this too, but it may stay closed for weeks
            generate_recurring_tasks(db, now, days_ahead=GENERATION_DAYS)
        found = [self._remind_of_starts(db, settings, now)]
        if settings.reminder_minutes != REMINDERS_OFF:
            found.append(self._remind_of_deadlines(db, settings, now))
        self.last_look = now
        reminders = [reminder for reminder in found if reminder]
        if reminders:
            settings.reminded_at = now
            db.commit()
        return reminders

    def _remind_of_starts(self, db: Session, settings: Settings, now: datetime) -> Optional[Reminder]:
        if self.last_look:
            last_look = self.last_look
            # After a night asleep, yesterday does not matter any more
            earliest_start = datetime.combine(now.date(), time.min)
        else:
            # The app has just started. What it said before is known, what has begun too
            last_look = settings.reminded_at or datetime.min
            earliest_start = now
        candidates = (
            db.query(Task)
            .filter(
                Task.status == TaskStatus.SCHEDULED,
                Task.start_time >= earliest_start,
                Task.start_time <= now + timedelta(minutes=MAX_REMINDER_MINUTES),
            )
            .order_by(Task.start_time)
        )
        tasks = [
            task
            for task in candidates
            if any(last_look < moment <= now for moment in self._get_moments(task, settings))
        ]
        if not tasks:
            return None

        def format_start(task: Task) -> str:
            day = "" if task.start_time.date() == now.date() else f"{task.start_time:%a, %b} {task.start_time.day} "
            return f"{day}{task.start_time:%H:%M}"

        if len(tasks) > 1:
            return Reminder(
                f"{len(tasks)} tasks", _join_lines([f"{format_start(task)} {task.title}" for task in tasks])
            )
        task = tasks[0]
        minutes_left = round((task.start_time - now).total_seconds() / 60)
        if minutes_left > 0:
            text = f"Starts at {format_start(task)}"
            if task.start_time.date() == now.date():
                text += f", in {_format_wait(minutes_left)}"
        elif minutes_left == 0:
            text = "Starts now"
        else:
            text = f"Started at {task.start_time:%H:%M}"
        return Reminder(task.title, f"{text}. Takes {_format_wait(task.duration_minutes)}")

    @staticmethod
    def _get_moments(task: Task, settings: Settings) -> List[datetime]:
        """When to speak about the task: some time before, and once more at its start."""
        usual = DEFAULT_REMINDER_MINUTES if settings.reminder_minutes is None else settings.reminder_minutes
        lead = usual if task.reminder_minutes is None else task.reminder_minutes
        if lead == REMINDERS_OFF:
            return []
        moments = [task.start_time - timedelta(minutes=lead)]
        if settings.reminds_at_start is not False:
            moments.append(task.start_time)
        return moments

    def _remind_of_deadlines(self, db: Session, settings: Settings, now: datetime) -> Optional[Reminder]:
        """Once a day, in working hours: tasks due by tomorrow that have no time yet.

        Not the ones with the reminder turned off: that means silence about the task.
        """
        today = now.date()
        opening, closing = get_working_hours(today, settings.work_start_time, settings.work_end_time)
        if settings.deadlines_reminded_on == today or not opening <= now < closing:
            return None
        tasks = (
            db.query(Task)
            .filter(
                Task.status == TaskStatus.BACKLOG,
                Task.deadline >= today,
                Task.deadline <= today + timedelta(days=1),
                Task.reminder_minutes.is_distinct_from(REMINDERS_OFF),
            )
            .order_by(Task.deadline, Task.id)
            .all()
        )
        if not tasks:
            return None
        settings.deadlines_reminded_on = today
        lines = [f"{'Today' if task.deadline == today else 'Tomorrow'}: {task.title}" for task in tasks]
        return Reminder("Due soon and not planned yet", _join_lines(lines))
