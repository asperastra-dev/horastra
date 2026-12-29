"""
Service for generating recurring tasks from templates
"""
from datetime import date, datetime, time, timedelta
from typing import Callable, List, Optional

from sqlalchemy.orm import Session

from app.models.recurring_template import RecurringTemplate
from app.models.task import Task, TaskStatus
from app.services.schedule_lock import schedule_lock

GENERATION_DAYS = 28


def get_numbers(template: RecurringTemplate, key: str) -> list:
    """Days of the pattern. Versions before 0.1.3 could import a pattern without a list."""
    pattern = template.recurrence_pattern
    numbers = pattern.get(key) if isinstance(pattern, dict) else None
    return numbers if isinstance(numbers, list) else []


def occurs_on(template: RecurringTemplate, day: date) -> bool:
    """Whether the template has an occurrence on the given day."""
    if template.recurrence_type == "daily":
        return True
    if template.recurrence_type == "weekly":
        return day.weekday() in get_numbers(template, "days")  # 0=Monday, 6=Sunday
    if template.recurrence_type == "monthly":
        return day.day in get_numbers(template, "dates")
    return False


def _overlaps(task: Task, start: datetime, end: datetime) -> bool:
    return (
        task.status == TaskStatus.SCHEDULED
        and task.end_time is not None
        and task.start_time < end
        and task.end_time > start
    )


def _tasks_between(db: Session, start: datetime, end: datetime) -> List[Task]:
    """Tasks touching the range, whatever their status."""
    return (
        db.query(Task)
        .filter(Task.start_time.isnot(None), Task.start_time < end)
        .filter((Task.end_time > start) | (Task.start_time >= start))
        .all()
    )


def generate_recurring_tasks(
    db: Session,
    start_date: datetime,
    days_ahead: int = 7,
) -> List[Task]:
    """
    Create the missing occurrences of all active templates in the given period.

    A template gets at most one task per day. An occurrence whose slot is taken
    by another scheduled task is skipped; it is created on a later call if the
    slot becomes free. Past days are never filled in.
    """
    # The page and the reminders may ask at the same time, which would create tasks twice
    with schedule_lock:
        return _create_missing_tasks(db, start_date, days_ahead)


def _create_missing_tasks(db: Session, start_date: datetime, days_ahead: int) -> List[Task]:
    templates = (
        db.query(RecurringTemplate)
        .filter(RecurringTemplate.is_active == True)
        .order_by(RecurringTemplate.id)
        .all()
    )
    first_day = max(start_date.date(), datetime.now().date())
    last_day = start_date.date() + timedelta(days=days_ahead)
    if not templates or first_day >= last_day:
        return []

    # Long occurrences may run past midnight of the last day
    known_tasks = _tasks_between(
        db,
        datetime.combine(first_day, time.min),
        datetime.combine(last_day + timedelta(days=1), time.min),
    )
    filled = {(t.recurring_template_id, t.start_time.date()) for t in known_tasks}
    created_tasks = []

    for template in templates:
        for offset in range((last_day - first_day).days):
            day = first_day + timedelta(days=offset)
            if not occurs_on(template, day) or (template.id, day) in filled:
                continue

            start = datetime.combine(day, template.time)
            end = start + timedelta(minutes=template.duration_minutes)
            if any(_overlaps(task, start, end) for task in known_tasks):
                continue

            task = Task(
                title=template.title,
                description=template.description,
                duration_minutes=template.duration_minutes,
                is_fixed=template.is_fixed,
                reminder_minutes=template.reminder_minutes,
                status=TaskStatus.SCHEDULED,
                start_time=start,
                end_time=end,
                recurring_template_id=template.id,
            )
            db.add(task)
            known_tasks.append(task)
            created_tasks.append(task)

    if created_tasks:
        db.commit()

    return created_tasks


def find_conflict_dates(
    db: Session, template: RecurringTemplate, is_leaving: Callable[[Task], bool] = lambda task: False
) -> List[str]:
    """Upcoming days on which the template's slot is taken by another task that stays there."""
    if not template.is_active:
        return []

    today = datetime.now().date()
    tasks = _tasks_between(
        db,
        datetime.combine(today, time.min),
        datetime.combine(today + timedelta(days=GENERATION_DAYS + 1), time.min),
    )
    own_days = {t.start_time.date() for t in tasks if template.id and t.recurring_template_id == template.id}
    tasks = [task for task in tasks if not is_leaving(task)]
    conflicts = []
    for offset in range(GENERATION_DAYS):
        day = today + timedelta(days=offset)
        if not occurs_on(template, day) or day in own_days:
            continue
        start = datetime.combine(day, template.time)
        end = start + timedelta(minutes=template.duration_minutes)
        if any(_overlaps(task, start, end) for task in tasks):
            conflicts.append(day.isoformat())
    return conflicts


def is_as_created(task, template: RecurringTemplate) -> bool:
    """Whether the task is still what the calendar made from the template. Any other one holds something of the user."""
    fields = ("title", "duration_minutes", "is_fixed", "reminder_minutes")
    return (
        task.start_time is not None
        and occurs_on(template, task.start_time.date())
        and task.start_time.time() == template.time
        and all(getattr(task, field) == getattr(template, field) for field in fields)
        and (task.description or "") == (template.description or "")
        and not task.not_before
        and not task.deadline
    )


def comes_back(task, template: Optional[RecurringTemplate]) -> bool:
    """Whether the calendar creates the very same task again once its time is free."""
    return (
        template is not None
        and bool(template.is_active)
        and is_as_created(task, template)
        and task.start_time.date() >= date.today()
    )


def _future_tasks(db: Session, template_id: int):
    """The template's unfinished tasks from tomorrow on."""
    tomorrow = datetime.combine(datetime.now().date() + timedelta(days=1), time.min)
    return db.query(Task).filter(
        Task.recurring_template_id == template_id,
        Task.start_time >= tomorrow,
        Task.status != TaskStatus.DONE,
    )


def delete_future_tasks(db: Session, template_id: int) -> None:
    """Delete the template's unfinished tasks from tomorrow on; keep today and history."""
    _future_tasks(db, template_id).delete(synchronize_session=False)


def find_changed_tasks(db: Session, template: RecurringTemplate) -> List[Task]:
    """The tasks that delete_future_tasks takes along although the user has changed them."""
    tasks = _future_tasks(db, template.id).order_by(Task.start_time)
    return [task for task in tasks if not is_as_created(task, template)]


def delete_template(db: Session, template: RecurringTemplate) -> None:
    """Delete a template with its future tasks. The caller commits."""
    delete_future_tasks(db, template.id)
    db.delete(template)
