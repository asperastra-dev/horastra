from pydantic import BaseModel, Field
from datetime import date, datetime
from typing import Optional
from enum import Enum

from app.models.settings import MAX_REMINDER_MINUTES, REMINDERS_OFF


class TaskStatus(str, Enum):
    """Task status enum"""
    BACKLOG = "backlog"
    SCHEDULED = "scheduled"
    DONE = "done"


class TaskBase(BaseModel):
    """Base Task schema with common fields"""
    title: str = Field(..., min_length=1, max_length=255, description="Task title")
    description: Optional[str] = Field(None, description="Task description")
    duration_minutes: int = Field(..., gt=0, description="Estimated duration in minutes")
    is_fixed: Optional[bool] = Field(default=False, description="Fixed anchor (unmovable) vs Flexible task")
    not_before: Optional[date] = Field(None, description="First day the task may be done on")
    deadline: Optional[date] = Field(None, description="Last day the task may be done on")
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)


class TaskCreate(TaskBase):
    """Schema for creating a new task"""
    status: TaskStatus = Field(default=TaskStatus.BACKLOG, description="Initial status")
    start_time: Optional[str] = Field(None, description="Start time in format 'YYYY-MM-DD HH:MM:SS' (null for backlog)")
    end_time: Optional[str] = Field(None, description="End time in format 'YYYY-MM-DD HH:MM:SS' (null for backlog)")


class TaskUpdate(BaseModel):
    """Schema for updating an existing task"""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    duration_minutes: Optional[int] = Field(None, gt=0)
    status: Optional[TaskStatus] = None
    is_fixed: Optional[bool] = None
    not_before: Optional[date] = None
    deadline: Optional[date] = None
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    start_time: Optional[str] = None
    end_time: Optional[str] = None


class TaskResponse(TaskBase):
    """Schema for task response (read operations)"""
    id: int
    status: TaskStatus
    start_time: Optional[str]
    end_time: Optional[str]
    recurring_template_id: Optional[int] = Field(None, description="ID of recurring template if this is a recurring task")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True  # Pydantic v2 (was orm_mode in v1)
