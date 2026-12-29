from sqlalchemy import Boolean, Column, Date, Integer, String, Time, JSON, DateTime
from datetime import date, datetime, time, timedelta
from app.db.database import Base

DEFAULT_DAILY_TASK_HOURS = 5
DEFAULT_REMINDER_MINUTES = 10
REMINDERS_OFF = -1
MAX_REMINDER_MINUTES = 7 * 24 * 60


def get_working_hours(day: date, opening: time, closing: time) -> tuple[datetime, datetime]:
    """When work starts and ends on the day. An end at 00:00 is the end of that day."""
    last_day = day + timedelta(days=1) if closing == time.min else day
    return datetime.combine(day, opening), datetime.combine(last_day, closing)


class Settings(Base):
    """
    User settings including working hours constraints
    Singleton - only one row per user (id=1)
    """
    __tablename__ = "settings"

    id = Column(Integer, primary_key=True, index=True)
    
    # Working Hours - time outside this is unavailable
    work_start_time = Column(Time, nullable=False, default=time(9, 0))  # 09:00
    work_end_time = Column(Time, nullable=False, default=time(23, 0))   # 23:00
    
    # Weekend days (0=Monday, 6=Sunday)
    # Example: [5, 6] for Saturday and Sunday
    weekend_days = Column(JSON, nullable=False, default=list)  # []
    
    # Hours of tasks the assistant may plan for one day, recurring tasks not counted.
    # Empty in databases from before this setting
    daily_task_hours = Column(Integer, nullable=True, default=DEFAULT_DAILY_TASK_HOURS)

    # The user has seen the setup dialog
    is_set_up = Column(Boolean, nullable=True, default=False)

    # Desktop app: how long before a task to remind, REMINDERS_OFF for never
    reminder_minutes = Column(Integer, nullable=True, default=DEFAULT_REMINDER_MINUTES)
    reminds_at_start = Column(Boolean, nullable=True, default=True)  # Once more, if the first one was missed
    reminded_at = Column(DateTime, nullable=True)  # The last time, so that a restart does not repeat it
    deadlines_reminded_on = Column(Date, nullable=True)  # Once a day is enough

    # Desktop app: closing the window leaves the app next to the clock
    stays_in_tray = Column(Boolean, nullable=True, default=True)
    knows_tray = Column(Boolean, nullable=True, default=False)  # Told once where the window went

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Settings(work={self.work_start_time}-{self.work_end_time}, weekends={self.weekend_days})>"
