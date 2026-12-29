from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta

from app.db.database import get_db
from app.models.task import Task, TaskStatus as TaskStatusModel
from app.schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskStatus
from app.services.schedule_lock import one_at_a_time

router = APIRouter()
DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'


def format_task_response(task: Task) -> dict:
    """Format task for response with proper datetime strings"""
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "duration_minutes": task.duration_minutes,
        "status": task.status,
        "is_fixed": task.is_fixed,
        "start_time": task.start_time.strftime('%Y-%m-%d %H:%M:%S') if task.start_time else None,
        "end_time": task.end_time.strftime('%Y-%m-%d %H:%M:%S') if task.end_time else None,
        "not_before": task.not_before,
        "deadline": task.deadline,
        "reminder_minutes": task.reminder_minutes,
        "recurring_template_id": task.recurring_template_id,
        "import_key": task.import_key,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }


def parse_datetime_value(value: Optional[str], field_name: str) -> Optional[datetime]:
    """Parse API datetime string into a naive local datetime."""
    if value in (None, ""):
        return None

    try:
        return datetime.strptime(value, DATETIME_FORMAT)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field_name}. Expected format: {DATETIME_FORMAT}"
        ) from exc


def find_overlapping_task(
    db: Session,
    start_time: datetime,
    end_time: datetime,
    exclude_task_id: Optional[int] = None
) -> Optional[Task]:
    """Return the first scheduled task that overlaps the provided time range."""
    query = db.query(Task).filter(
        Task.status == TaskStatusModel.SCHEDULED,
        Task.start_time.isnot(None),
        Task.end_time.isnot(None),
        Task.start_time < end_time,
        Task.end_time > start_time,
    )

    if exclude_task_id is not None:
        query = query.filter(Task.id != exclude_task_id)

    return query.order_by(Task.start_time).first()


def check_order(start_time: Optional[datetime], end_time: Optional[datetime]) -> None:
    if start_time and end_time and end_time <= start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The task must end after it starts"
        )


def validate_schedule_slot(
    db: Session,
    start_time: Optional[datetime],
    end_time: Optional[datetime],
    exclude_task_id: Optional[int] = None
) -> None:
    """Validate that a scheduled task has a valid and non-overlapping time slot."""
    if start_time is None or end_time is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Choose when the task starts and ends"
        )

    check_order(start_time, end_time)

    overlapping_task = find_overlapping_task(
        db,
        start_time,
        end_time,
        exclude_task_id=exclude_task_id
    )
    if overlapping_task:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            # The page adds the time, in the format chosen in its settings
            detail={
                "message": f'This time is taken by "{overlapping_task.title}"',
                "start_time": overlapping_task.start_time.strftime(DATETIME_FORMAT),
                "end_time": overlapping_task.end_time.strftime(DATETIME_FORMAT),
            }
        )


@router.get("/", response_model=List[TaskResponse])
def get_tasks(
    status: TaskStatus = None,
    db: Session = Depends(get_db)
):
    """Get all tasks, optionally filtered by status"""
    query = db.query(Task)
    if status:
        query = query.filter(Task.status == status)
    tasks = query.order_by(Task.created_at.desc()).all()
    return [format_task_response(task) for task in tasks]


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db)):
    """Get a specific task by ID"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This task no longer exists"
        )
    return format_task_response(task)


@router.post("/", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
@one_at_a_time
def create_task(task_data: TaskCreate, db: Session = Depends(get_db)):
    """Create a new task"""
    start_time = parse_datetime_value(task_data.start_time, "start_time")
    end_time = parse_datetime_value(task_data.end_time, "end_time")
    task_status = task_data.status

    if task_status == "backlog":
        start_time = None
        end_time = None
    else:
        check_order(start_time, end_time)
        if start_time and end_time:
            end_time = start_time + timedelta(minutes=task_data.duration_minutes)
        if task_status == "scheduled":
            validate_schedule_slot(db, start_time, end_time)
    
    # Create new task from Pydantic schema
    task = Task(
        title=task_data.title,
        description=task_data.description,
        duration_minutes=task_data.duration_minutes,
        status=task_status,
        is_fixed=task_data.is_fixed if task_data.is_fixed is not None else False,
        start_time=start_time,
        end_time=end_time,
        not_before=task_data.not_before,
        deadline=task_data.deadline,
        reminder_minutes=task_data.reminder_minutes,
        import_key=task_data.import_key,
    )
    
    db.add(task)
    db.commit()
    db.refresh(task)
    return format_task_response(task)


@router.put("/{task_id}", response_model=TaskResponse)
@one_at_a_time
def update_task(
    task_id: int,
    task_data: TaskUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing task"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This task no longer exists"
    )
    
    # Update only provided fields
    raw_update_data = task_data.model_dump(exclude_unset=True)
    update_data = {}

    for field, value in raw_update_data.items():
        if field in ['start_time', 'end_time']:
            update_data[field] = parse_datetime_value(value, field)
        else:
            update_data[field] = value

    if update_data.get("status") == "backlog":
        update_data["start_time"] = None
        update_data["end_time"] = None

    # Keep end_time in step when only the duration or the start changes
    next_start = update_data.get("start_time", task.start_time)
    next_duration = update_data.get("duration_minutes") or task.duration_minutes
    timing_changed = (
        next_start != task.start_time or next_duration != task.duration_minutes
    )
    if next_start is not None and timing_changed and "end_time" not in update_data:
        update_data["end_time"] = next_start + timedelta(minutes=next_duration)

    if any(field in update_data for field in ("status", "start_time", "end_time")):
        next_status = update_data.get("status", task.status)
        next_start_time = update_data.get("start_time", task.start_time)
        next_end_time = update_data.get("end_time", task.end_time)

        # The calendar shows the end and the limit per day counts the duration, so both must agree
        if "start_time" in update_data or "end_time" in update_data:
            check_order(next_start_time, next_end_time)
        if next_start_time and next_end_time and next_end_time > next_start_time:
            if "start_time" in update_data or "duration_minutes" in update_data:
                next_end_time = next_start_time + timedelta(minutes=next_duration)
                update_data["end_time"] = next_end_time
            elif "end_time" in update_data:
                length = next_end_time - next_start_time
                update_data["duration_minutes"] = max(1, round(length.total_seconds() / 60))
        if next_status == "scheduled":
            validate_schedule_slot(
                db,
                next_start_time,
                next_end_time,
                exclude_task_id=task.id
            )

    for field, value in update_data.items():
        setattr(task, field, value)
    
    db.commit()
    db.refresh(task)
    return format_task_response(task)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: Session = Depends(get_db)):
    """Delete a task"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This task no longer exists"
        )
    
    db.delete(task)
    db.commit()
    return None
