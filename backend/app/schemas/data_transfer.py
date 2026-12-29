"""
Export file format. Sections left out of a file are not touched on import.
"""
from datetime import date, datetime, time
from typing import Annotated, Any, Dict, List, Literal, Optional

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.models.settings import MAX_REMINDER_MINUTES, REMINDERS_OFF
from app.schemas.note import NoteText
from app.schemas.task import TaskStatus

# A file with an empty title is still good, and the task keeps the rest of its details


def _to_local(value):
    """The app has no time zones: another program may write them, and such a time is put into the local one."""
    if value is None or value.tzinfo is None:
        return value
    try:
        return value.astimezone().replace(tzinfo=None)
    except (OverflowError, OSError, ValueError) as exc:
        raise ValueError("This date is out of range") from exc


def _check_no_zone(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError("A time of day must not have a time zone")
    return value


LocalDatetime = Annotated[datetime, AfterValidator(_to_local)]
LocalTime = Annotated[time, AfterValidator(_check_no_zone)]
RecordTitle = Annotated[
    str, Field(max_length=255), AfterValidator(lambda title: title.strip() or "Untitled")
]


class TaskRecord(BaseModel):
    title: RecordTitle
    description: Optional[str] = None
    duration_minutes: int = Field(..., gt=0)
    is_fixed: bool = False
    status: TaskStatus
    start_time: Optional[LocalDatetime] = None
    end_time: Optional[LocalDatetime] = None
    not_before: Optional[date] = None
    deadline: Optional[date] = None
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    # Refers to TemplateRecord.id in the same file
    recurring_template_id: Optional[int] = None
    import_key: Optional[str] = Field(None, max_length=64)

    @model_validator(mode="after")
    def check_times(self):
        if self.status == TaskStatus.SCHEDULED and (self.start_time is None or self.end_time is None):
            raise ValueError("Scheduled task requires start_time and end_time")
        if self.status == TaskStatus.BACKLOG and (self.start_time or self.end_time):
            raise ValueError("Backlog task must not have start_time or end_time")
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time")
        if self.start_time and self.end_time:
            # The calendar shows the end, so in an old file with both it is the one the user knows
            self.duration_minutes = max(1, round((self.end_time - self.start_time).total_seconds() / 60))
        return self


class BacklogRecord(TaskRecord):
    status: Literal[TaskStatus.BACKLOG]


class CalendarRecord(TaskRecord):
    status: Literal[TaskStatus.SCHEDULED, TaskStatus.DONE]


class TemplateRecord(BaseModel):
    id: int
    title: RecordTitle
    description: Optional[str] = None
    duration_minutes: int = Field(..., gt=0)
    is_fixed: bool = False
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    time: LocalTime
    recurrence_type: Literal["daily", "weekly", "monthly"]
    recurrence_pattern: Optional[Dict[str, Any]] = None
    is_active: bool = True


class SettingsRecord(BaseModel):
    work_start_time: LocalTime
    work_end_time: LocalTime
    weekend_days: List[int] = Field(default_factory=list)
    daily_task_hours: Optional[int] = Field(None, ge=1, le=16)
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    reminds_at_start: Optional[bool] = None

    @model_validator(mode="after")
    def check_days(self):
        if any(day < 0 or day > 6 for day in self.weekend_days):
            raise ValueError("Weekend days must be between 0 (Monday) and 6 (Sunday)")
        return self


class ExportFile(BaseModel):
    version: Literal[1]
    exported_at: datetime
    backlog: Optional[List[BacklogRecord]] = None
    scheduled: Optional[List[CalendarRecord]] = None  # Scheduled and done tasks
    recurring: Optional[List[TemplateRecord]] = None
    settings: Optional[SettingsRecord] = None
    notes: Optional[List[NoteText]] = None
