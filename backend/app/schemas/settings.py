from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.settings import MAX_REMINDER_MINUTES, REMINDERS_OFF


class SettingsUpdate(BaseModel):
    """Schema for updating settings"""
    work_start_time: str  # "HH:MM" format
    work_end_time: str    # "HH:MM" format
    weekend_days: List[int] = []  # [0-6] where 0=Monday, 6=Sunday
    # Kept as they are when left out
    daily_task_hours: Optional[int] = Field(None, ge=1, le=16)
    is_set_up: Optional[bool] = None
    reminder_minutes: Optional[int] = Field(None, ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)
    reminds_at_start: Optional[bool] = None
    stays_in_tray: Optional[bool] = None


class SettingsResponse(BaseModel):
    """Schema for settings response"""
    id: int
    work_start_time: str  # "HH:MM"
    work_end_time: str    # "HH:MM"
    weekend_days: List[int]
    daily_task_hours: int
    is_set_up: bool
    reminder_minutes: int
    reminds_at_start: bool
    stays_in_tray: bool

    class Config:
        from_attributes = True
