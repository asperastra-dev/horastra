"""
Undo for applied AI plans.

The rows a plan touches are copied before and after it runs. Undo puts the first copy
back, and refuses if the user has changed any of those rows since. The occurrences of a
recurring task do not get in the way: only what the plan changed in them is put back.
"""
import uuid
from collections import OrderedDict
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.note import Note
from app.models.recurring_template import RecurringTemplate
from app.models.task import Task, TaskStatus
from app.schemas.ai_commands import SchedulePlan
from app.services.recurring_tasks import comes_back, is_as_created

MAX_KEPT = 20  # In memory: undo is meant for right after, not for after a restart


class UndoError(Exception):
    """Undo is not possible, worded for the user."""


def _copy(row) -> Optional[dict]:
    if row is None:
        return None
    return {column.name: getattr(row, column.name) for column in row.__table__.columns}


def _is_same(row, saved: Optional[dict]) -> bool:
    current = _copy(row)
    if current is None or saved is None:
        return current is saved
    return all(current[key] == saved[key] for key in saved if key != "updated_at")


class PlanUndo:
    """The database rows of one plan before and after it was applied."""

    def __init__(self, db: Session, plan: SchedulePlan):
        self.templates = {
            action.template_id: _copy(db.get(RecurringTemplate, action.template_id))
            for action in plan.actions
            if action.type in ("update_recurring", "delete_recurring")
        }
        self.deleted_template_ids = {
            action.template_id for action in plan.actions if action.type == "delete_recurring"
        }
        task_ids = {a.task_id for a in plan.actions if a.type in ("update_task", "delete_task")}
        # A changed template passes its reminder on to its future tasks. A deleted one
        # takes them along and lets go of the others
        occurrences = db.query(Task.id).filter(Task.recurring_template_id.in_(self.templates))
        self.occurrence_ids = {task_id for (task_id,) in occurrences} - task_ids
        self.before = {
            task_id: _copy(db.get(Task, task_id)) for task_id in task_ids | self.occurrence_ids
        }
        self.after: dict = {}
        self.created_tasks: List[int] = []
        self.created_templates: dict = {}
        self.updated_templates: dict = {}
        self.forgotten_notes = [
            _copy(db.get(Note, action.note_id)) for action in plan.actions if action.type == "forget"
        ]
        self.created_notes: dict = {}  # Their texts by id

    def finish(self, db: Session, summary: dict) -> None:
        """Call once the plan is applied."""
        db.expire_all()
        self.created_tasks = summary["created_tasks"]
        self.created_notes = {
            note_id: db.get(Note, note_id).text for note_id in summary["created_notes"]
        }
        task_ids = [*self.before, *self.created_tasks]
        self.after = {task_id: _copy(db.get(Task, task_id)) for task_id in task_ids}
        self.created_templates = {
            template_id: _copy(db.get(RecurringTemplate, template_id))
            for template_id in summary["created_recurring"]
        }
        self.updated_templates = {
            template_id: _copy(db.get(RecurringTemplate, template_id))
            for template_id in self.templates.keys() - self.deleted_template_ids
        }

    def run(self, db: Session) -> None:
        try:
            self._check_unchanged(db)
            self._remove_created(db)
            self._restore(db)
            db.commit()
        except Exception:
            db.rollback()
            raise

    def _check_unchanged(self, db: Session) -> None:
        kept = {
            task_id: row
            for task_id, row in self.after.items()
            if row is not None and (task_id not in self.occurrence_ids or task_id in self.created_tasks)
        }
        reminders = {
            template_id: row["reminder_minutes"] for template_id, row in self.updated_templates.items()
        }
        if not all(_is_same(db.get(Task, task_id), row) for task_id, row in kept.items()) or not all(
            _is_same(db.get(RecurringTemplate, template_id), row)
            for template_id, row in self.created_templates.items()
        ) or not all(
            (template := db.get(RecurringTemplate, template_id)) and template.reminder_minutes == minutes
            for template_id, minutes in reminders.items()
        ):
            raise UndoError("Cannot undo: these tasks were changed after the plan was applied")
        for template_id in self.created_templates:
            template = db.get(RecurringTemplate, template_id)
            for task in template.tasks:
                if task.status != TaskStatus.DONE and not is_as_created(task, template):
                    raise UndoError(f"Cannot undo: you have changed '{task.title}' since")

    def _remove_created(self, db: Session) -> None:
        for task_id in self.created_tasks:
            db.delete(db.get(Task, task_id))
        for template_id in self.created_templates:
            db.query(Task).filter(
                Task.recurring_template_id == template_id, Task.status != TaskStatus.DONE
            ).delete(synchronize_session=False)
            db.delete(db.get(RecurringTemplate, template_id))
        # The user may edit or delete notes in the settings, which does not get in the way.
        # What the user wrote stays
        for note_id, text in self.created_notes.items():
            note = db.get(Note, note_id)
            if note is not None and note.text == text:
                db.delete(note)
        db.flush()
        db.expire_all()

    def _restore(self, db: Session) -> None:
        new_template_ids = {
            template_id: self._put_back(db, RecurringTemplate, row, was_deleted=True).id
            for template_id, row in self.templates.items()
            if template_id in self.deleted_template_ids
        }
        for template_id, row in self.updated_templates.items():
            self._restore_reminder(db, template_id, row["reminder_minutes"])
        for row in self.forgotten_notes:
            self._put_back(db, Note, row, was_deleted=True)
        restored = []
        for task_id, row in self.before.items():
            was_deleted = self.after[task_id] is None or task_id in self.created_tasks
            template_id = row["recurring_template_id"]
            row = {**row, "recurring_template_id": new_template_ids.get(template_id, template_id)}
            if task_id in self.occurrence_ids and not was_deleted:
                self._put_back_changes(db, task_id, row)
                continue
            restored.append(self._put_back(db, Task, row, was_deleted))
        self._free_slots(db, restored)

    def _restore_reminder(self, db: Session, template_id: int, planned: Optional[int]) -> None:
        """Also for the occurrences created since, which took over the planned reminder."""
        template = db.get(RecurringTemplate, template_id)
        template.reminder_minutes = self.templates[template_id]["reminder_minutes"]
        for task in template.tasks:
            if task.id not in self.before and task.reminder_minutes == planned:
                task.reminder_minutes = template.reminder_minutes
        db.flush()

    def _put_back_changes(self, db: Session, task_id: int, row: dict) -> None:
        """Undo the plan in an occurrence that stayed, and keep what the user did to it since."""
        task = db.get(Task, task_id)
        if task is None:
            return
        for key, planned in self.after[task_id].items():
            if key != "updated_at" and planned != self.before[task_id][key] and getattr(task, key) == planned:
                setattr(task, key, row[key])
        db.flush()

    @staticmethod
    def _put_back(db: Session, model, row: dict, was_deleted: bool):
        current = db.get(model, row["id"])
        if was_deleted:
            # Its number is free, unless the database was filled in some other way
            current = model(**(row if current is None else {**row, "id": None}))
            db.add(current)
        else:
            for key, value in row.items():
                setattr(current, key, value)
        db.flush()
        return current

    @staticmethod
    def _free_slots(db: Session, restored: List[Task]) -> None:
        """The slots the tasks return to may have been filled meanwhile."""
        restored_ids = {task.id for task in restored}
        for task in restored:
            if task.status != TaskStatus.SCHEDULED or task.start_time is None:
                continue
            clashes = db.query(Task).filter(
                Task.status == TaskStatus.SCHEDULED,
                Task.start_time < task.end_time,
                Task.end_time > task.start_time,
                Task.id.notin_(restored_ids),
            )
            for other in clashes.all():
                # Occurrences fill free slots by themselves, and come back if there is room.
                # One that the user has changed would not
                if not comes_back(other, other.recurring_template):
                    raise UndoError(f"Cannot undo: '{other.title}' now takes the time of '{task.title}'")
                db.delete(other)


_kept: "OrderedDict[str, PlanUndo]" = OrderedDict()


def remember(undo: PlanUndo) -> str:
    undo_id = uuid.uuid4().hex
    _kept[undo_id] = undo
    while len(_kept) > MAX_KEPT:
        _kept.popitem(last=False)
    return undo_id


def forget_all() -> None:
    """After an import the plans are about a calendar that is no longer there."""
    _kept.clear()


def undo_plan(db: Session, undo_id: str) -> None:
    undo = _kept.get(undo_id)
    if undo is None:
        raise UndoError("This plan can no longer be undone")
    undo.run(db)
    del _kept[undo_id]
