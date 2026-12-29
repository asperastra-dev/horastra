from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import time as Time

from app.db.database import get_db
from app.models.recurring_template import RecurringTemplate
from app.schemas.recurring_template import RecurringTemplateCreate, RecurringTemplateUpdate, check_recurrence
from app.services.recurring_tasks import (
    delete_future_tasks,
    delete_template,
    find_changed_tasks,
    find_conflict_dates,
)

VALID_RECURRENCE_TYPES = ['daily', 'weekly', 'monthly']


def format_template_response(template: RecurringTemplate) -> dict:
    """Convert RecurringTemplate to dict with time as string"""
    return {
        "id": template.id,
        "title": template.title,
        "description": template.description,
        "duration_minutes": template.duration_minutes,
        "is_fixed": template.is_fixed if hasattr(template, 'is_fixed') else False,
        "time": template.time.strftime('%H:%M') if template.time else None,
        "recurrence_type": template.recurrence_type,
        "recurrence_pattern": template.recurrence_pattern,
        "reminder_minutes": template.reminder_minutes,
        "is_active": template.is_active,
        "created_at": template.created_at,
        "updated_at": template.updated_at,
    }


def _check_recurrence(recurrence_type: str, pattern) -> None:
    try:
        check_recurrence(recurrence_type, pattern)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


router = APIRouter(prefix="/api/recurring-templates", tags=["Recurring Templates"])


@router.get("/")
def get_all_recurring_templates(db: Session = Depends(get_db)):
    """Get all recurring task templates"""
    templates = db.query(RecurringTemplate).order_by(RecurringTemplate.time).all()
    return [format_template_response(t) for t in templates]


@router.get("/{template_id}")
def get_recurring_template(template_id: int, db: Session = Depends(get_db)):
    """Get a specific recurring task template by ID"""
    template = db.query(RecurringTemplate).filter(RecurringTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="This recurring task no longer exists")
    return format_template_response(template)


@router.get("/{template_id}/changed-tasks")
def get_changed_tasks(template_id: int, db: Session = Depends(get_db)):
    """The coming tasks changed by the user, which an edit, a pause or a deletion of the template deletes too"""
    template = db.query(RecurringTemplate).filter(RecurringTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="This recurring task no longer exists")
    return [
        {"id": task.id, "title": task.title, "start_time": task.start_time.strftime("%Y-%m-%d %H:%M:%S")}
        for task in find_changed_tasks(db, template)
    ]


@router.post("/", status_code=201)
def create_recurring_template(template_data: RecurringTemplateCreate, db: Session = Depends(get_db)):
    """Create a new recurring task template"""
    # Parse time string (HH:MM) to time object
    try:
        hour, minute = map(int, template_data.time.split(':'))
        time_obj = Time(hour=hour, minute=minute)
    except ValueError:
        raise HTTPException(status_code=400, detail="Enter the time as HH:MM, for example 08:00")
    
    # Validate recurrence_type
    if template_data.recurrence_type not in VALID_RECURRENCE_TYPES:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid recurrence_type. Must be one of: {', '.join(VALID_RECURRENCE_TYPES)}"
        )
    
    _check_recurrence(template_data.recurrence_type, template_data.recurrence_pattern)

    # Create new template
    new_template = RecurringTemplate(
        title=template_data.title,
        description=template_data.description,
        duration_minutes=template_data.duration_minutes,
        is_fixed=template_data.is_fixed if template_data.is_fixed is not None else False,
        time=time_obj,
        recurrence_type=template_data.recurrence_type,
        recurrence_pattern=template_data.recurrence_pattern,
        reminder_minutes=template_data.reminder_minutes,
        is_active=template_data.is_active
    )
    
    db.add(new_template)
    db.commit()
    db.refresh(new_template)
    return {
        **format_template_response(new_template),
        "conflict_dates": find_conflict_dates(db, new_template),
    }


@router.put("/{template_id}")
def update_recurring_template(template_id: int, template_data: RecurringTemplateUpdate, db: Session = Depends(get_db)):
    """Update an existing recurring task template"""
    template = db.query(RecurringTemplate).filter(RecurringTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="This recurring task no longer exists")
    
    # Delete all future tasks generated from this template before updating
    # This ensures old tasks with old time/title don't remain
    delete_future_tasks(db, template_id)
    
    # Update fields if provided
    update_data = template_data.model_dump(exclude_unset=True)
    
    # Parse time if provided
    if 'time' in update_data:
        try:
            hour, minute = map(int, update_data['time'].split(':'))
            update_data['time'] = Time(hour=hour, minute=minute)
        except ValueError:
            raise HTTPException(status_code=400, detail="Enter the time as HH:MM, for example 08:00")
    
    # Validate recurrence_type if provided
    if 'recurrence_type' in update_data:
        if update_data['recurrence_type'] not in VALID_RECURRENCE_TYPES:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid recurrence_type. Must be one of: {', '.join(VALID_RECURRENCE_TYPES)}"
            )
    
    # A pause or another title must also work for a template that an older version saved wrong
    if 'recurrence_type' in update_data or 'recurrence_pattern' in update_data:
        _check_recurrence(
            update_data.get('recurrence_type', template.recurrence_type),
            update_data.get('recurrence_pattern', template.recurrence_pattern),
        )

    for field, value in update_data.items():
        setattr(template, field, value)
    
    db.commit()
    db.refresh(template)
    return {
        **format_template_response(template),
        "conflict_dates": find_conflict_dates(db, template),
    }


@router.delete("/{template_id}", status_code=204)
def delete_recurring_template(template_id: int, db: Session = Depends(get_db)):
    """
    Delete a recurring task template and all future generated tasks
    
    This will:
    1. Delete the template itself
    2. Delete all future tasks (from tomorrow) generated from this template
    3. Keep today's tasks and past tasks for history
    """
    template = db.query(RecurringTemplate).filter(RecurringTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="This recurring task no longer exists")
    
    delete_template(db, template)
    db.commit()
    return None


@router.post("/{template_id}/toggle")
def toggle_recurring_template(template_id: int, db: Session = Depends(get_db)):
    """Toggle active/inactive status of a recurring task template"""
    template = db.query(RecurringTemplate).filter(RecurringTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="This recurring task no longer exists")
    
    # Toggle the status
    template.is_active = not template.is_active
    
    # If pausing, delete future tasks
    if not template.is_active:
        delete_future_tasks(db, template_id)
    # If resuming, tasks will be regenerated on next week fetch
    
    db.commit()
    db.refresh(template)
    return format_template_response(template)
