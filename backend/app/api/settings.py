from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import date, time as dt_time
from typing import List

from app.db.database import get_db
from app.models.settings import DEFAULT_DAILY_TASK_HOURS, DEFAULT_REMINDER_MINUTES, Settings, get_working_hours
from app.schemas.settings import SettingsUpdate, SettingsResponse

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _format(settings: Settings) -> dict:
    return {
        "id": settings.id,
        "work_start_time": settings.work_start_time.strftime("%H:%M"),
        "work_end_time": settings.work_end_time.strftime("%H:%M"),
        "weekend_days": settings.weekend_days or [],
        "daily_task_hours": settings.daily_task_hours or DEFAULT_DAILY_TASK_HOURS,
        "is_set_up": bool(settings.is_set_up),
        "reminder_minutes": (
            DEFAULT_REMINDER_MINUTES if settings.reminder_minutes is None else settings.reminder_minutes
        ),
        "reminds_at_start": settings.reminds_at_start is not False,
        "stays_in_tray": settings.stays_in_tray is not False,
    }


@router.get("/", response_model=SettingsResponse)
def get_settings(db: Session = Depends(get_db)):
    """Get user settings (creates default if not exists)"""
    settings = db.query(Settings).first()
    
    if not settings:
        # Create default settings
        settings = Settings(
            id=1,
            work_start_time=dt_time(9, 0),
            work_end_time=dt_time(23, 0),
            weekend_days=[]
        )
        db.add(settings)
        db.commit()
        db.refresh(settings)
    
    return _format(settings)


@router.put("/", response_model=SettingsResponse)
def update_settings(settings_data: SettingsUpdate, db: Session = Depends(get_db)):
    """Update user settings"""
    settings = db.query(Settings).first()
    
    if not settings:
        settings = Settings(id=1)
        db.add(settings)
    
    # Parse time strings
    try:
        start_parts = settings_data.work_start_time.split(":")
        end_parts = settings_data.work_end_time.split(":")
        hours = (
            dt_time(int(start_parts[0]), int(start_parts[1])),
            dt_time(int(end_parts[0]), int(end_parts[1])),
        )
    except (ValueError, IndexError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enter the time as HH:MM, for example 09:00"
        )

    # Hours saved by an older version must not get in the way of the other settings
    if hours != (settings.work_start_time, settings.work_end_time):
        opening, closing = get_working_hours(date.today(), *hours)
        if closing <= opening:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Working hours must end later than they start. For midnight, enter 00:00 as the end"
            )
        settings.work_start_time, settings.work_end_time = hours

    # Validate weekend days
    if any(day < 0 or day > 6 for day in settings_data.weekend_days):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Weekend days must be between 0 (Monday) and 6 (Sunday)"
        )
    
    settings.weekend_days = settings_data.weekend_days
    for field in ("daily_task_hours", "is_set_up", "reminder_minutes", "reminds_at_start", "stays_in_tray"):
        value = getattr(settings_data, field)
        if value is not None:
            setattr(settings, field, value)
    
    db.commit()
    db.refresh(settings)
    
    return _format(settings)
