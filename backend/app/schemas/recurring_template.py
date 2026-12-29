from pydantic import BaseModel, Field
from typing import Optional, Dict, Any

from app.models.settings import MAX_REMINDER_MINUTES, REMINDERS_OFF
from app.schemas.task import Title


def check_recurrence(recurrence_type: str, pattern: Any) -> None:
    """Raises ValueError unless the pattern names the days that its type needs."""
    if recurrence_type == "weekly":
        key, first, last, meaning = "days", 0, 6, "days from 0 (Monday) to 6 (Sunday)"
    elif recurrence_type == "monthly":
        key, first, last, meaning = "dates", 1, 31, "dates from 1 to 31"
    else:
        return
    numbers = pattern.get(key) if isinstance(pattern, dict) else None
    is_valid = (
        isinstance(numbers, list)
        and numbers
        and all(type(number) is int and first <= number <= last for number in numbers)
        and len(set(numbers)) == len(numbers)
    )
    if not is_valid:
        raise ValueError(f"A {recurrence_type} recurring task needs a list of {meaning}, each one once")


class RecurringTemplateBase(BaseModel):
    """Base schema for recurring task templates"""
    title: str = Field(..., min_length=1, max_length=255, description="Title of the recurring task")
    description: Optional[str] = Field(None, description="Detailed description")
    duration_minutes: int = Field(..., gt=0, description="Duration in minutes")
    is_fixed: Optional[bool] = Field(default=False, description="Generate fixed anchors (unmovable) vs flexible tasks")
    time: str = Field(..., description="Time of day in HH:MM format (e.g., '08:00')")
    recurrence_type: str = Field(..., description="Type: 'daily', 'weekly', 'monthly'")
    recurrence_pattern: Optional[Dict[str, Any]] = Field(None, description="Pattern config (e.g., {'days': [0,2,4]} for Mon/Wed/Fri)")
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    is_active: bool = Field(True, description="Whether this template is active")


class RecurringTemplateCreate(RecurringTemplateBase):
    """Schema for creating a new recurring task template"""
    title: Title


class RecurringTemplateUpdate(BaseModel):
    """Schema for updating a recurring task template (all fields optional)"""
    title: Optional[Title] = None
    description: Optional[str] = None
    duration_minutes: Optional[int] = Field(None, gt=0)
    is_fixed: Optional[bool] = None
    time: Optional[str] = None
    recurrence_type: Optional[str] = None
    recurrence_pattern: Optional[Dict[str, Any]] = None
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    is_active: Optional[bool] = None
