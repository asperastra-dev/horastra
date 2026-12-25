from sqlalchemy import Column, Integer, String, Boolean, Time, JSON, DateTime
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.database import Base


class RecurringTemplate(Base):
    """
    Шаблон для автоматического создания повторяющихся задач
    Например: ежедневный завтрак в 08:00, спортзал каждый вторник в 11:00
    """
    __tablename__ = "recurring_templates"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    duration_minutes = Column(Integer, nullable=False)
    is_fixed = Column(Boolean, nullable=False, default=False)  # Generate fixed anchors or flexible tasks
    
    # Время выполнения (HH:MM)
    time = Column(Time, nullable=False)
    
    # Тип повторения: 'daily', 'weekly', 'monthly', 'custom'
    recurrence_type = Column(String, nullable=False)
    
    # Паттерн повторения (JSON)
    # Для daily: {}
    # Для weekly: {"days": [0,1,2,3,4,5,6]} где 0=Monday, 6=Sunday
    # Для monthly: {"dates": [1, 15]} - 1-го и 15-го числа
    recurrence_pattern = Column(JSON, nullable=True)
    
    # As in Task
    reminder_minutes = Column(Integer, nullable=True)

    # Активен ли шаблон
    is_active = Column(Boolean, default=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship to tasks created from this template
    tasks = relationship("Task", back_populates="recurring_template")
