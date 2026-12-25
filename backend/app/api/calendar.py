from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import List

from app.api.tasks import format_task_response
from app.db.database import get_db
from app.models.task import Task, TaskStatus
from app.schemas.task import TaskResponse
from app.services.recurring_tasks import GENERATION_DAYS, generate_recurring_tasks

router = APIRouter()


@router.get("/week", response_model=List[TaskResponse])
def get_week_schedule(
    start_date: str = None,  # Format: YYYY-MM-DD
    db: Session = Depends(get_db)
):
    """Get all scheduled and done tasks for a week (and generate recurring tasks for next 4 weeks)"""
    # Parse start date or use current week
    if start_date:
        try:
            week_start = datetime.strptime(start_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid date format. Use YYYY-MM-DD"
            )
    else:
        # Get current week (Monday as start)
        today = datetime.now()
        week_start = today - timedelta(days=today.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Calculate week end (Sunday)
    week_end = week_start + timedelta(days=7)
    
    # Generate recurring tasks for the next 4 weeks to ensure future tasks appear
    generate_recurring_tasks(db, week_start, days_ahead=GENERATION_DAYS)
    
    # Done tasks stay on the calendar, so the week still shows what was completed.
    # A task of the Sunday before may run past midnight into this week
    tasks = db.query(Task).filter(
        Task.status.in_([TaskStatus.SCHEDULED, TaskStatus.DONE]),
        (Task.start_time >= week_start) | (Task.end_time > week_start),
        Task.start_time < week_end
    ).order_by(Task.start_time).all()
    
    return [format_task_response(task) for task in tasks]
