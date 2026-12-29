import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.note import Note
from app.models.recurring_template import RecurringTemplate
from app.models.settings import Settings, get_working_hours
from app.models.task import Task, TaskStatus
from app.paths import DATA_DIR
from app.schemas.data_transfer import CalendarRecord, ExportFile, TaskRecord, TemplateRecord
from app.schemas.recurring_template import check_recurrence
from app.services import plan_undo
from app.services.recurring_tasks import comes_back, delete_future_tasks, get_numbers, is_as_created, occurs_on
from app.services.schedule_lock import one_at_a_time

router = APIRouter(prefix="/api/data", tags=["data"])

BACKUP_DIR = DATA_DIR / "backups"
MAX_BACKUPS = 10

TASK_FIELDS = (
    "title", "description", "duration_minutes", "is_fixed",
    "status", "start_time", "end_time", "not_before", "deadline", "reminder_minutes",
    "recurring_template_id", "import_key",
)
TEMPLATE_FIELDS = (
    "title", "description", "duration_minutes", "is_fixed", "reminder_minutes",
    "time", "recurrence_type", "recurrence_pattern", "is_active",
)
SETTINGS_FIELDS = (
    "work_start_time", "work_end_time", "weekend_days", "daily_task_hours",
    "reminder_minutes", "reminds_at_start",
)


def _link_kept_tasks(tasks: list, templates: list) -> None:
    """Give the tasks that stay to the imported template of the same name, or today would get a second one."""
    for task, title, schedule in tasks:

        def rank(template: RecurringTemplate) -> tuple:
            """The same schedule first, then one that has the day of the task."""
            is_on_day = task.start_time is not None and occurs_on(template, task.start_time.date())
            return _get_schedule(template) != schedule, template.title != title, not is_on_day

        # The user may have renamed the task alone
        matches = [template for template in templates if template.title in (task.title, title)]
        if matches:
            task.recurring_template = min(matches, key=rank)


def _find_kept_template(record: TaskRecord, templates: List[RecurringTemplate], old_tasks: dict) -> Optional[RecurringTemplate]:
    """The recurring task of a file without recurring tasks, or the calendar would create a done one again.

    The number and the title prove nothing, because the file may come from another calendar. A task that
    is linked by mistake would disappear once the user pauses the recurring task.
    """
    if record.start_time is None:
        return None
    template_ids = old_tasks.get((record.title, record.start_time), [])
    if record.recurring_template_id in template_ids:
        template_ids = [record.recurring_template_id]
    elif record.status != TaskStatus.DONE:
        template_ids = []  # A coming task could be deleted with the recurring task
    if template_ids:
        return next((template for template in templates if template.id == template_ids[0]), None)
    same = [
        template for template in templates
        if (is_as_created(record, template) or record.status == TaskStatus.DONE and _is_at_its_time(record, template))
    ]
    return same[0] if len(same) == 1 else None


def _is_at_its_time(record: TaskRecord, template: RecurringTemplate) -> bool:
    start = record.start_time
    return template.title == record.title and template.time == start.time() and occurs_on(template, start.date())


def _get_schedule(template: RecurringTemplate) -> tuple:
    return template.time, template.recurrence_type, template.recurrence_pattern or {}


def _find_overlapping(records: List[CalendarRecord], linked: List[CalendarRecord]) -> List[CalendarRecord]:
    """The coming tasks that have no room, because the file has another one at the same time.

    Fixed tasks keep their time first, then the regular ones. Past overlaps harm nobody.
    """
    now = datetime.now()
    coming = [r for r in records if r.status == TaskStatus.SCHEDULED and r.end_time > now]
    linked_ids = {id(r) for r in linked}
    coming.sort(key=lambda r: (id(r) in linked_ids, not r.is_fixed, r.start_time))
    kept, overlapping = [], []
    for record in coming:
        is_taken = any(k.start_time < record.end_time and k.end_time > record.start_time for k in kept)
        (overlapping if is_taken else kept).append(record)
    return overlapping


def _check_templates(records: List[TemplateRecord]) -> None:
    """Not in the schema, because the export uses it too and must work with a wrong one saved earlier."""
    titles = {}
    for record in records:
        if record.id in titles:
            raise HTTPException(
                status_code=422,
                detail=f'Nothing was imported: the recurring tasks "{titles[record.id]}" and "{record.title}" '
                f"have the same id in the file, {record.id}, so it is not clear which tasks belong to which.",
            )
        titles[record.id] = record.title
        try:
            check_recurrence(record.recurrence_type, record.recurrence_pattern)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f'"{record.title}": {exc}') from exc


def _template_record(row: RecurringTemplate) -> dict:
    """The template as an import takes it, also when an older version saved it with wrong days."""
    record = _record(row, ("id", *TEMPLATE_FIELDS))
    try:
        check_recurrence(row.recurrence_type, row.recurrence_pattern)
    except ValueError:
        key, first, last = ("days", 0, 6) if row.recurrence_type == "weekly" else ("dates", 1, 31)
        saved = get_numbers(row, key)
        numbers = [number for number in range(first, last + 1) if number in saved]
        record["recurrence_pattern"] = {key: numbers or [first]}
        if not numbers:
            record["is_active"] = False  # It had no days, so the made up one must not fill the calendar
    return record


def _save_backup(db: Session) -> Path:
    """Write what the import is about to replace to a file that can be imported again."""
    # Not checked as in an export: a copy with an odd row is better than none
    data = jsonable_encoder(export_data(True, True, True, True, db))
    path = BACKUP_DIR / f"before-import-{datetime.now():%Y-%m-%d-%H%M%S-%f}.json"
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        for old in sorted(BACKUP_DIR.glob("before-import-*.json"))[:-MAX_BACKUPS]:
            old.unlink()
    except OSError as exc:
        raise HTTPException(
            status_code=500, detail=f"Nothing was imported: a copy of your current data could not be saved. {exc}"
        ) from exc
    return path


def _get_import_keys(records: List[TaskRecord]) -> List[str]:
    """The same for the same records of a file, however often it is imported."""
    keys, seen = [], Counter()
    for record in records:
        content = record.model_dump_json(exclude={"import_key"})
        seen[content] += 1  # Two equal tasks of one file are still two
        keys.append(hashlib.sha256(f"{seen[content]} {content}".encode()).hexdigest())
    return keys


def _format_day(day: date, has_year: bool) -> str:
    return f"{day:%b} {day.day}, {day.year}" if has_year else f"{day:%b} {day.day}"


def _list_tasks(title: str, records: List[TaskRecord], time_format: str) -> str:
    """A message with one line for each task."""
    clock = "%I:%M %p" if time_format == "12h" else "%H:%M"
    return "\n".join([
        title,
        *(
            f"{r.title} ({r.start_time:%a}, {_format_day(r.start_time, r.start_time.year != date.today().year)}, "
            f"{r.start_time.strftime(clock)})" if r.start_time else r.title
            for r in records
        ),
    ])


def _list_wrong_limits(records: List[TaskRecord]) -> str:
    lines = ['The deadline is before the "Not before" date, so change one of them:']
    for record in records:
        has_year = {record.not_before.year, record.deadline.year} != {date.today().year}
        first, last = _format_day(record.not_before, has_year), _format_day(record.deadline, has_year)
        lines.append(f"{record.title} (from {first}, due {last})")
    return "\n".join(lines)


def _record(row, fields) -> dict:
    return {field: getattr(row, field) for field in fields}


def _task_record(row: Task) -> dict:
    record = _record(row, TASK_FIELDS)
    if record["import_key"] is None:
        del record["import_key"]  # Few tasks have one
    return record


@router.get("/export", response_model=ExportFile, response_model_exclude_unset=True)
def export_data(
    backlog: bool = True,
    scheduled: bool = True,
    recurring: bool = True,
    settings: bool = True,
    db: Session = Depends(get_db),
):
    """Export the chosen sections as one JSON document"""
    data = {"version": 1, "exported_at": datetime.now()}
    tasks = db.query(Task).order_by(Task.id)

    if backlog:
        rows = tasks.filter(Task.status == TaskStatus.BACKLOG)
        data["backlog"] = [_task_record(row) for row in rows]
    if scheduled:
        rows = tasks.filter(Task.status != TaskStatus.BACKLOG)
        data["scheduled"] = [_task_record(row) for row in rows]
    if recurring:
        rows = db.query(RecurringTemplate).order_by(RecurringTemplate.id)
        data["recurring"] = [_template_record(row) for row in rows]
    if settings:
        row = db.query(Settings).first()
        if row:
            data["settings"] = _record(row, SETTINGS_FIELDS)
        data["notes"] = [note.text for note in db.query(Note).order_by(Note.id)]

    return data


@router.post("/import")
@one_at_a_time
def import_data(
    data: ExportFile,
    time_format: Literal["12h", "24h"] = "24h",  # For the messages
    db: Session = Depends(get_db),
):
    """Replace every section present in the file, all in one transaction"""
    _check_templates(data.recurring or [])
    backup = _save_backup(db)
    templates = {}  # By their id in the file
    messages = []  # What did not come over as it is in the file

    old_tasks = defaultdict(list)  # The recurring tasks by title and start
    for task in db.query(Task).filter(Task.recurring_template_id.isnot(None)):
        old_tasks[task.title, task.start_time].append(task.recurring_template_id)
    if data.backlog is not None:
        db.query(Task).filter(Task.status == TaskStatus.BACKLOG).delete(synchronize_session=False)
    if data.scheduled is not None:
        db.query(Task).filter(Task.status != TaskStatus.BACKLOG).delete(synchronize_session=False)

    if data.recurring is not None:
        old_templates = db.query(RecurringTemplate).all()
        for template in old_templates:
            delete_future_tasks(db, template.id)
        db.expire_all()
        kept_tasks = [(task, template.title, _get_schedule(template)) for template in old_templates for task in template.tasks]
        for template in old_templates:
            db.delete(template)
        db.flush()
        new_templates = []
        for record in data.recurring:
            template = RecurringTemplate(**record.model_dump(include=set(TEMPLATE_FIELDS)))
            db.add(template)
            db.flush()
            templates[record.id] = template
            new_templates.append(template)
        _link_kept_tasks(kept_tasks, new_templates)

    tasks = [*(data.backlog or []), *(data.scheduled or [])]
    kept_templates = db.query(RecurringTemplate).order_by(RecurringTemplate.id).all()
    if data.recurring is not None:
        links = [templates.get(record.recurring_template_id) for record in tasks]
    else:
        links = [
            _find_kept_template(record, kept_templates, old_tasks) if record.recurring_template_id else None
            for record in tasks
        ]
    overlapping = _find_overlapping(data.scheduled or [], [r for r, template in zip(tasks, links) if template])
    moved, already_moved, left_out = [], [], []

    for record, key, template in zip(tasks, _get_import_keys(tasks), links):
        values = record.model_dump(include=set(TASK_FIELDS))
        values["status"] = TaskStatus(record.status.value)
        # Without its template a task becomes a regular one
        values["recurring_template_id"] = template.id if template else None
        if any(record is other for other in overlapping):
            if template and comes_back(record, template):
                left_out.append(record)
                continue
            if db.query(Task).filter_by(status=TaskStatus.BACKLOG, import_key=key).first():
                already_moved.append(record)
                continue
            moved.append(record)
            values.update(status=TaskStatus.BACKLOG, start_time=None, end_time=None, import_key=key)
            values["recurring_template_id"] = None  # An edit of the recurring task would delete it later
        db.add(Task(**values))

    if moved:
        messages.append(_list_tasks(
            "Moved to the backlog, because another task in the file has the same time:", moved, time_format
        ))
    if already_moved:
        messages.append(_list_tasks(
            "Already in the backlog from an earlier import of this file:", already_moved, time_format
        ))
    if left_out:
        messages.append(_list_tasks(
            "Left out, because another task in the file has the same time. "
            "The recurring task adds them again when it is free:", left_out, time_format
        ))
    cut_off = [
        r for r, template in zip(tasks, links)
        if r.recurring_template_id is not None and not template
        # A file with only a part is on purpose, unless the calendar may have the recurring task after all
        and (data.recurring is not None or any(
            r.recurring_template_id == kept.id or r.title == kept.title for kept in kept_templates
        ))
    ]
    if cut_off:
        messages.append(_list_tasks(
            "Imported as single tasks, because the file does not have the recurring task they belong to:",
            cut_off, time_format,
        ))
    wrong_limits = [
        r for r in tasks
        if r.status != TaskStatus.DONE and r.not_before and r.deadline and r.deadline < r.not_before
    ]
    if wrong_limits:
        messages.append(_list_wrong_limits(wrong_limits))

    if data.settings is not None:
        row = db.query(Settings).first()
        if not row:
            row = Settings(id=1)
            db.add(row)
        values = {field: getattr(data.settings, field) for field in SETTINGS_FIELDS}
        opening, closing = get_working_hours(date.today(), values["work_start_time"], values["work_end_time"])
        if closing <= opening:
            # Older versions could save such hours, and the rest of the file is still good
            del values["work_start_time"], values["work_end_time"]
            messages.append("Kept your working hours, because those in the file end before they start")
        for field, value in values.items():
            setattr(row, field, value)

    if data.notes is not None:
        db.query(Note).delete()
        db.add_all(Note(text=text) for text in data.notes)

    db.commit()
    plan_undo.forget_all()
    return {
        "backlog": len(data.backlog or []),
        "scheduled": len(data.scheduled or []),
        "recurring": len(data.recurring or []),
        "settings": data.settings is not None,
        "messages": messages,
        "backup": str(backup),
    }
