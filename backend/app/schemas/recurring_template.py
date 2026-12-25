from pydantic import BaseModel, Field
from typing import Optional, Dict, Any

from app.models.settings import MAX_REMINDER_MINUTES, REMINDERS_OFF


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
    pass


class RecurringTemplateUpdate(BaseModel):
    """Schema for updating a recurring task template (all fields optional)"""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    duration_minutes: Optional[int] = Field(None, gt=0)
    is_fixed: Optional[bool] = None
    time: Optional[str] = None
    recurrence_type: Optional[str] = None
    recurrence_pattern: Optional[Dict[str, Any]] = None
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    is_active: Optional[bool] = None
