"""
Export file format. Sections left out of a file are not touched on import.
"""
from datetime import date, datetime, time
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.models.settings import MAX_REMINDER_MINUTES, REMINDERS_OFF
from app.schemas.note import NoteText
from app.schemas.task import TaskStatus


class TaskRecord(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    duration_minutes: int = Field(..., gt=0)
    is_fixed: bool = False
    status: TaskStatus
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    not_before: Optional[date] = None
    deadline: Optional[date] = None
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    # Refers to TemplateRecord.id in the same file
    recurring_template_id: Optional[int] = None

    @model_validator(mode="after")
    def check_times(self):
        if self.status == TaskStatus.SCHEDULED and (self.start_time is None or self.end_time is None):
            raise ValueError("Scheduled task requires start_time and end_time")
        if self.status == TaskStatus.BACKLOG and (self.start_time or self.end_time):
            raise ValueError("Backlog task must not have start_time or end_time")
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time")
        return self


class BacklogRecord(TaskRecord):
    status: Literal[TaskStatus.BACKLOG]


class CalendarRecord(TaskRecord):
    status: Literal[TaskStatus.SCHEDULED, TaskStatus.DONE]


class TemplateRecord(BaseModel):
    id: int
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    duration_minutes: int = Field(..., gt=0)
    is_fixed: bool = False
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    time: time
    recurrence_type: Literal["daily", "weekly", "monthly"]
    recurrence_pattern: Optional[Dict[str, Any]] = None
    is_active: bool = True


class SettingsRecord(BaseModel):
    work_start_time: time
    work_end_time: time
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
