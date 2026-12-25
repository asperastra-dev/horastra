from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.note import Note
from app.models.recurring_template import RecurringTemplate
from app.models.settings import Settings
from app.models.task import Task, TaskStatus
from app.schemas.data_transfer import ExportFile
from app.services.recurring_tasks import delete_future_tasks, occurs_on

router = APIRouter(prefix="/api/data", tags=["data"])

TASK_FIELDS = (
    "title", "description", "duration_minutes", "is_fixed",
    "status", "start_time", "end_time", "not_before", "deadline", "reminder_minutes",
    "recurring_template_id",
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
    for task, schedule in tasks:

        def rank(template: RecurringTemplate) -> tuple:
            """The same schedule first, then one that has the day of the task."""
            is_on_day = task.start_time is not None and occurs_on(template, task.start_time.date())
            return _get_schedule(template) != schedule, not is_on_day

        matches = [template for template in templates if template.title == task.title]
        if matches:
            task.recurring_template = min(matches, key=rank)


def _get_schedule(template: RecurringTemplate) -> tuple:
    return template.time, template.recurrence_type, template.recurrence_pattern or {}


def _record(row, fields) -> dict:
    return {field: getattr(row, field) for field in fields}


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
        data["backlog"] = [_record(row, TASK_FIELDS) for row in rows]
    if scheduled:
        rows = tasks.filter(Task.status != TaskStatus.BACKLOG)
        data["scheduled"] = [_record(row, TASK_FIELDS) for row in rows]
    if recurring:
        rows = db.query(RecurringTemplate).order_by(RecurringTemplate.id)
        data["recurring"] = [_record(row, ("id", *TEMPLATE_FIELDS)) for row in rows]
    if settings:
        row = db.query(Settings).first()
        if row:
            data["settings"] = _record(row, SETTINGS_FIELDS)
        data["notes"] = [note.text for note in db.query(Note).order_by(Note.id)]

    return data


@router.post("/import")
def import_data(data: ExportFile, db: Session = Depends(get_db)):
    """Replace every section present in the file, all in one transaction"""
    template_ids = {}

    if data.backlog is not None:
        db.query(Task).filter(Task.status == TaskStatus.BACKLOG).delete(synchronize_session=False)
    if data.scheduled is not None:
        db.query(Task).filter(Task.status != TaskStatus.BACKLOG).delete(synchronize_session=False)

    if data.recurring is not None:
        old_templates = db.query(RecurringTemplate).all()
        for template in old_templates:
            delete_future_tasks(db, template.id)
        db.expire_all()
        kept_tasks = [(task, _get_schedule(template)) for template in old_templates for task in template.tasks]
        for template in old_templates:
            db.delete(template)
        db.flush()
        new_templates = []
        for record in data.recurring:
            template = RecurringTemplate(**record.model_dump(include=set(TEMPLATE_FIELDS)))
            db.add(template)
            db.flush()
            template_ids[record.id] = template.id
            new_templates.append(template)
        _link_kept_tasks(kept_tasks, new_templates)

    for record in [*(data.backlog or []), *(data.scheduled or [])]:
        values = record.model_dump(include=set(TASK_FIELDS))
        values["status"] = TaskStatus(record.status.value)
        # Without its template in the file a task becomes a regular one
        values["recurring_template_id"] = template_ids.get(record.recurring_template_id)
        db.add(Task(**values))

    if data.settings is not None:
        row = db.query(Settings).first()
        if not row:
            row = Settings(id=1)
            db.add(row)
        for field in SETTINGS_FIELDS:
            setattr(row, field, getattr(data.settings, field))

    if data.notes is not None:
        db.query(Note).delete()
        db.add_all(Note(text=text) for text in data.notes)

    db.commit()
    return {
        "backlog": len(data.backlog or []),
        "scheduled": len(data.scheduled or []),
        "recurring": len(data.recurring or []),
        "settings": data.settings is not None,
    }
