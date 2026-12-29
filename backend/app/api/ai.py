import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.note import Note
from app.models.recurring_template import RecurringTemplate
from app.models.settings import DEFAULT_DAILY_TASK_HOURS, Settings
from app.models.task import Task, TaskStatus
from app.paths import ENV_FILE_LABEL
from app.schemas.ai_commands import AIResponseType, SchedulePlan
from app.services import api_keys, llm, plan_undo
from app.services.ai_service import AIAgent, AIExecutor, AIValidator, format_end, merge_updates
from app.services.recurring_tasks import GENERATION_DAYS, generate_recurring_tasks, get_numbers
from app.services.schedule_lock import one_at_a_time

logger = logging.getLogger(__name__)

router = APIRouter()


MIN_KEY_LENGTH = 16  # Real keys are longer

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class Turn(BaseModel):
    """An earlier request in the same conversation and the reply to it."""

    prompt: str
    plan: SchedulePlan
    applied: bool = False


class PlanRequest(BaseModel):
    """Request to generate an AI response."""

    prompt: str
    history: List[Turn] = Field(default_factory=list)
    include_backlog: bool = True
    include_scheduled: bool = True
    include_recurring: bool = True
    include_explanation: bool = True


class PlanResponse(BaseModel):
    """Response with generated AI plan/analyze/clarify JSON."""

    plan: dict
    conversation: List[str]
    success: bool
    error: Optional[str] = None


class ApplyRequest(BaseModel):
    """Request to apply an AI plan."""

    plan: dict


class ApplyResponse(BaseModel):
    """Response after applying an AI plan."""

    success: bool
    summary: dict
    error: Optional[str] = None
    undo_id: Optional[str] = None  # Pass it to /undo to take the plan back


class UndoRequest(BaseModel):
    undo_id: str


class LLMSettingsUpdate(BaseModel):
    provider: str
    model: str = Field(..., min_length=1, max_length=1000)
    server_path: Optional[str] = Field(None, max_length=1000)  # For a GGUF file only


class ApiKeyUpdate(BaseModel):
    key: str = Field(..., max_length=1000)


def _get_key_info(provider: llm.Provider) -> dict:
    """Where the key comes from and its end, enough to recognize it."""
    saved = provider.saved_key
    key = provider.api_key or ""
    return {
        "key_source": ("app" if saved else "env") if key else None,
        "key_end": key[-4:] if len(key) >= MIN_KEY_LENGTH else "",
    }


@router.get("/settings")
def get_llm_settings(db: Session = Depends(get_db)):
    """LLM in use and the providers to choose from. Never returns the keys."""
    selected, models = llm.get_selection(db)
    return {
        "provider": selected.id,
        "env_file": ENV_FILE_LABEL,
        "key_storage": api_keys.get_storage_name(),
        "server_path": llm.get_server_path(db),
        "providers": [
            {
                "id": provider.id,
                "label": provider.label,
                "model": models[provider.id],
                "is_configured": provider.is_configured,
                "key_env": provider.key_env,
                **_get_key_info(provider),
            }
            for provider in llm.available_providers()
        ],
    }


@router.put("/settings")
def update_llm_settings(data: LLMSettingsUpdate, db: Session = Depends(get_db)):
    """Choose the LLM provider and model"""
    try:
        provider = llm.get_provider(data.provider)
        if provider.id == llm.LLAMACPP:
            llm.check_files(data.server_path or "", data.model.strip())
    except (llm.LLMError, llm.LlamaServerError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    llm.save_selection(db, provider, data.model.strip(), data.server_path)
    if provider.id != llm.LLAMACPP:
        llm.llama_server.stop()  # Gives the video memory back
    return get_llm_settings(db)


def _get_cloud_provider(provider_id: str) -> llm.Provider:
    try:
        provider = llm.get_provider(provider_id)
    except llm.LLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if provider.is_local:
        raise HTTPException(status_code=400, detail=f"{provider.label} needs no key")
    return provider


@router.put("/keys/{provider_id}")
def save_api_key(provider_id: str, data: ApiKeyUpdate, db: Session = Depends(get_db)):
    """Keep the key of a cloud provider in the storage of the system"""
    provider = _get_cloud_provider(provider_id)
    key = data.key.strip()
    is_plain = key.isascii() and key.isprintable() and " " not in key
    if len(key) < MIN_KEY_LENGTH or not is_plain:
        raise HTTPException(status_code=400, detail="This does not look like an API key")
    try:
        api_keys.save(provider.key_env, key)
    except api_keys.KeyStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return get_llm_settings(db)


@router.delete("/keys/{provider_id}")
def delete_api_key(provider_id: str, db: Session = Depends(get_db)):
    """Forget the key typed in the app. The one from .env stays."""
    provider = _get_cloud_provider(provider_id)
    try:
        api_keys.delete(provider.key_env)
    except api_keys.KeyStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return get_llm_settings(db)


@router.get("/models")
async def get_llm_models(provider: str):
    """Models the provider offers right now"""
    try:
        return await llm.list_models(llm.get_provider(provider))
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/warmup", status_code=204)
async def warm_up(db: Session = Depends(get_db)):
    """Called when the assistant opens. Does nothing for providers the app does not run."""
    try:
        await llm.warm_up(db)
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/plan", response_model=PlanResponse)
async def generate_plan(
    request: PlanRequest, http_request: Request, db: Session = Depends(get_db)
):
    """
    Generate an AI response with validation and retry loop.

    The model returns a strict JSON object that can represent:
    - a plan with executable actions
    - a clarification request
    - an analysis-only response
    """
    conversation_history: List[str] = []

    try:
        context = _build_context(db, request)

        agent = AIAgent(db)
        history = [(turn.prompt, turn.plan, turn.applied) for turn in request.history]
        plan, conversation = await _run_until_disconnect(
            http_request, agent.generate_plan(request.prompt, context, history)
        )

        if not request.include_explanation and plan.response_type == AIResponseType.PLAN:
            plan = plan.model_copy(
                update={
                    "summary": None,
                    "questions": [],
                }
            )

        return PlanResponse(
            plan=plan.model_dump(),
            conversation=conversation,
            success=True,
        )

    except Exception as exc:
        logger.exception("Error generating AI response")

        return PlanResponse(
            plan={},
            conversation=conversation_history,
            success=False,
            error=str(exc),
        )


@router.post("/apply", response_model=ApplyResponse)
@one_at_a_time
def apply_plan(request: ApplyRequest, db: Session = Depends(get_db)):
    """
    Apply a validated AI plan to the database.

    All actions are executed atomically in one transaction.
    """
    try:
        plan = SchedulePlan.model_validate(request.plan)
        merge_updates(plan)

        if plan.response_type != AIResponseType.PLAN:
            raise ValueError("Only response_type='plan' can be applied")

        # The schedule may have changed since the plan was made, and the user may
        # have dropped some of its actions
        validation = AIValidator(db).validate_plan(plan)
        if not validation.is_valid:
            raise ValueError(f"{validation.for_user()}. Ask the assistant for a new plan.")

        executor = AIExecutor(db)
        undo = plan_undo.PlanUndo(db, plan)
        summary = executor.execute_plan(plan)
        undo.finish(db, summary)

        return ApplyResponse(success=True, summary=summary, undo_id=plan_undo.remember(undo))

    except Exception as exc:
        return ApplyResponse(success=False, summary={}, error=str(exc))


@router.post("/undo", status_code=204)
@one_at_a_time
def undo_plan(request: UndoRequest, db: Session = Depends(get_db)):
    """Put everything back as it was before the plan was applied."""
    try:
        plan_undo.undo_plan(db, request.undo_id)
    except plan_undo.UndoError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


async def _run_until_disconnect(http_request: Request, work):
    """Stop the work, and with it the model, when the user stops waiting for it."""
    task = asyncio.ensure_future(work)
    try:
        while not task.done():
            await asyncio.wait([task], timeout=0.5)
            if not task.done() and await http_request.is_disconnected():
                raise RuntimeError("The request was stopped")
        return task.result()
    finally:
        task.cancel()


def _build_context(db: Session, request: PlanRequest) -> dict:
    """Build structured context dictionary for AI."""
    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow_start = today_start + timedelta(days=1)

    settings = db.query(Settings).first()
    work_start_time = settings.work_start_time.strftime("%H:%M") if settings else "09:00"
    work_end_time = format_end(settings.work_end_time) if settings else "23:00"
    weekend_days = settings.weekend_days if settings and settings.weekend_days is not None else []

    context = {
        "current_time": now.isoformat(timespec="seconds"),
        "timezone": now.astimezone().tzname() or "local",
        "settings": {
            "work_start_time": work_start_time,
            "work_end_time": work_end_time,
            "weekend_days": weekend_days,
            "daily_task_hours": (settings and settings.daily_task_hours) or DEFAULT_DAILY_TASK_HOURS,
        },
        "include_explanation": request.include_explanation,
        "notes": [{"id": n.id, "text": n.text} for n in db.query(Note).order_by(Note.id).all()],
        "overdue_tasks": [],
        "today_tasks": [],
        "upcoming_tasks": [],
        "backlog_tasks": [],
        "recurring_templates": [],
    }

    def serialize_task(task: Task) -> dict:
        return {
            "id": task.id,
            "title": task.title,
            "description": task.description,
            "duration_minutes": task.duration_minutes,
            "start_time": task.start_time.isoformat(timespec="seconds") if task.start_time else None,
            "is_fixed": task.is_fixed,
            "not_before": task.not_before,
            "deadline": task.deadline,
            "reminder_minutes": task.reminder_minutes,
            "status": task.status.value if hasattr(task.status, "value") else str(task.status),
        }

    def serialize_template_days(template: RecurringTemplate) -> List[str]:
        if template.recurrence_type == "daily":
            return ["Daily"]

        if template.recurrence_type == "weekly":
            return [
                WEEKDAY_NAMES[index]
                for index in get_numbers(template, "days")
                if isinstance(index, int) and 0 <= index < len(WEEKDAY_NAMES)
            ]

        return []

    if request.include_scheduled:
        # Occurrences are created lazily, and the model must see them to plan around them
        generate_recurring_tasks(db, now, days_ahead=GENERATION_DAYS)

        scheduled = db.query(Task).filter(
            Task.start_time.isnot(None), Task.status != TaskStatus.DONE
        )
        overdue = (
            scheduled.filter(Task.start_time < now).order_by(Task.start_time.desc()).limit(20).all()
        )
        context["overdue_tasks"] = [serialize_task(task) for task in reversed(overdue)]

        # The templates are listed on their own, so their tasks would only repeat them
        upcoming = scheduled.filter(
            Task.start_time >= now, Task.recurring_template_id.is_(None)
        ).order_by(Task.start_time)
        for task in upcoming.limit(100).all():
            key = "today_tasks" if task.start_time < tomorrow_start else "upcoming_tasks"
            context[key].append(serialize_task(task))

    if request.include_backlog:
        backlog = (
            db.query(Task)
            .filter(Task.start_time.is_(None), Task.status != TaskStatus.DONE)
            .order_by(Task.id.desc())
            .limit(100)
            .all()
        )

        context["backlog_tasks"] = [serialize_task(task) for task in reversed(backlog)]

    if request.include_recurring:
        templates = db.query(RecurringTemplate).filter(RecurringTemplate.is_active == True).all()

        context["recurring_templates"] = [
            {
                "id": template.id,
                "title": template.title,
                "time": template.time.strftime("%H:%M") if template.time else None,
                "duration_minutes": template.duration_minutes,
                "days": serialize_template_days(template),
                "reminder_minutes": template.reminder_minutes,
            }
            for template in templates
        ]

    return context
