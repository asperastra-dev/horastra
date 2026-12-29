from sqlalchemy import Column, Integer, String, Text, Date, DateTime, Boolean, Enum as SQLEnum, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
import enum

from app.db.database import Base


class TaskStatus(str, enum.Enum):
    """Task status enum"""
    BACKLOG = "backlog"
    SCHEDULED = "scheduled"
    DONE = "done"


class Task(Base):
    """Task model - represents a user task"""
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    duration_minutes = Column(Integer, nullable=False)  # Estimated duration
    status = Column(SQLEnum(TaskStatus), nullable=False, default=TaskStatus.BACKLOG)
    is_fixed = Column(Boolean, nullable=False, default=False)  # Fixed (anchor) vs Flexible
    
    # Time fields (null for backlog tasks)
    start_time = Column(DateTime, nullable=True)
    end_time = Column(DateTime, nullable=True)

    # Days the task may be done on, both included
    not_before = Column(Date, nullable=True)
    deadline = Column(Date, nullable=True)

    # Minutes before the start, REMINDERS_OFF for never, empty to do as the settings say
    reminder_minutes = Column(Integer, nullable=True)
    
    # Tells which record of an imported file it is, if the import moved it to the backlog
    import_key = Column(String(64), nullable=True)

    # Recurring task relationship
    recurring_template_id = Column(Integer, ForeignKey('recurring_templates.id'), nullable=True)
    recurring_template = relationship("RecurringTemplate", back_populates="tasks")
    
    # Timestamps
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    def __repr__(self):
        return f"<Task(id={self.id}, title='{self.title}', status={self.status}, fixed={self.is_fixed})>"
