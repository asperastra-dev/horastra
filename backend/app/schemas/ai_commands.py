"""
AI Command Schemas - strict JSON contract for LLM-generated responses.
"""
import re
from datetime import date, datetime, time
from enum import Enum
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_validator

from app.models.settings import MAX_REMINDER_MINUTES, REMINDERS_OFF
from app.schemas.note import NoteText


def validate_iso_datetime(value: Optional[str]) -> Optional[str]:
    if value is not None:
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Invalid datetime format: {value}. Use ISO 8601 format.") from exc
    return value


# Models also write a full datetime, an empty string or "null"
def _clean_date(value):
    if not isinstance(value, str):
        return value
    return None if value.strip().lower() in ("", "null", "none") else value.strip()[:10]


LimitDate = Annotated[Optional[date], BeforeValidator(_clean_date)]


class AIResponseType(str, Enum):
    PLAN = "plan"
    CLARIFY = "clarify"
    ANALYZE = "analyze"


# Who picked the start time: the user named it, the assistant looked for a good one, or
# the task only moves to another day and the app keeps its clock time ("same")
TimeChoice = Literal["user", "assistant", "same"]


class DateLimits(BaseModel):
    """The limits that the text of one task sets."""

    id: int
    not_before: LimitDate = None
    deadline: LimitDate = None


class FoundLimits(BaseModel):
    tasks: List[DateLimits]


def _clean_text(value):
    """Small models write "null" as text, and now and then a list of words."""
    if isinstance(value, list):
        value = value[0] if value else None
    return None if value in ("", "null", "none") else value


def _clean_minutes(value):
    """Words instead of a number must not make the rest of the answer useless."""
    return int(value) if re.fullmatch(r"\d{1,3}", str(value).strip()) else None


CleanText = Annotated[Optional[str], BeforeValidator(_clean_text)]
PartOfDay = Annotated[Optional[Literal["morning", "afternoon", "evening"]], BeforeValidator(_clean_text)]
ClockTime = Annotated[Optional[time], BeforeValidator(_clean_text)]
# Place of a task in the list given to the model. Small models write its title now and then
ListNumber = int | str | None


class TimeWish(BaseModel):
    """What the user said about the time of one task, in their own words."""

    n: ListNumber = None
    clock_words: CleanText = None
    day_words: CleanText = None
    part_words: CleanText = None
    part_of_day: PartOfDay = None


class FoundMove(BaseModel):
    """What the user said about the clock time of a task that moves to another day."""

    n: ListNumber = None
    day_words: CleanText = None
    clock_words: CleanText = None
    part_words: CleanText = None
    shift_words: CleanText = None
    shift_minutes: Annotated[Optional[int], BeforeValidator(_clean_text)] = None


class FoundMoves(BaseModel):
    tasks: List[FoundMove]


class FoundWishes(BaseModel):
    later_start_words: CleanText = None
    spread_words: CleanText = None
    order_words: CleanText = None
    break_words: CleanText = None
    break_minutes: Annotated[Optional[int], BeforeValidator(_clean_minutes)] = None
    tasks: List[TimeWish]


class Habit(BaseModel):
    """What one note about the user means for the tasks of a plan."""

    type: Literal["wish", "routine", "rule"]
    part_of_day: PartOfDay = None
    tasks: List[int] = Field(default_factory=list)
    earliest_time: ClockTime = None
    latest_time: ClockTime = None


class FoundHabits(BaseModel):
    habits: List[Habit]


# Minutes before the start. "usual" goes back to the setting, because null means no change
ReminderMinutes = Annotated[
    Annotated[int, Field(ge=REMINDERS_OFF, le=MAX_REMINDER_MINUTES)] | Literal["usual"] | None,
    BeforeValidator(_clean_text),
]


class TaskCreatePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    duration_minutes: int = Field(..., gt=0, description="Duration in minutes")
    is_fixed: bool = Field(default=False, description="Is this a fixed-time event?")
    status: Literal["backlog", "scheduled"] = Field(default="backlog")
    not_before: LimitDate = None
    deadline: LimitDate = None
    reminder_minutes: ReminderMinutes = None
    start_time: Optional[str] = Field(None, description="ISO datetime for scheduled tasks")

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, value: Optional[str]) -> Optional[str]:
        return validate_iso_datetime(value)

    @model_validator(mode="after")
    def validate_schedule_fields(self):
        if self.status == "scheduled" and self.start_time is None:
            raise ValueError("Scheduled task creation requires start_time")
        if self.status == "backlog" and self.start_time is not None:
            raise ValueError("Backlog task creation must not include start_time")
        return self


class CreateTaskAction(BaseModel):
    """Create a new task in backlog or directly in the calendar."""

    type: Literal["create_task"] = "create_task"
    weekday: Optional[str] = Field(None, description="Day of start_time, to catch a wrong date")
    time_choice: Optional[TimeChoice] = None
    reason: Optional[str] = Field(None, description="Why the assistant picked this time")
    task: TaskCreatePayload


class TaskUpdateSet(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    duration_minutes: Optional[int] = Field(None, gt=0)
    is_fixed: Optional[bool] = None
    status: Optional[Literal["backlog", "scheduled", "done"]] = None
    not_before: LimitDate = None
    deadline: LimitDate = None
    reminder_minutes: ReminderMinutes = None
    start_time: Optional[str] = None

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, value: Optional[str]) -> Optional[str]:
        return validate_iso_datetime(value)

    @model_validator(mode="after")
    def validate_update_fields(self):
        if all(
            value is None
            for value in (
                self.title,
                self.description,
                self.duration_minutes,
                self.is_fixed,
                self.status,
                self.not_before,
                self.deadline,
                self.reminder_minutes,
                self.start_time,
            )
        ):
            raise ValueError("Task update requires at least one field in 'set'")

        if self.status == "scheduled" and self.start_time is None:
            raise ValueError("Setting status='scheduled' requires start_time")

        if self.status == "backlog" and self.start_time is not None:
            raise ValueError("Backlog update must not include start_time")

        return self


class UpdateTaskAction(BaseModel):
    """Update, schedule, unschedule, mark done, or rename an existing task."""

    type: Literal["update_task"] = "update_task"
    weekday: Optional[str] = Field(None, description="Day of start_time, to catch a wrong date")
    time_choice: Optional[TimeChoice] = None
    reason: Optional[str] = Field(None, description="Why the assistant picked this time")
    task_id: int = Field(..., description="ID of task to update")
    set: TaskUpdateSet


class DeleteTaskAction(BaseModel):
    """Delete a task."""

    type: Literal["delete_task"] = "delete_task"
    task_id: int = Field(..., description="ID of task to delete")


class RecurringTemplatePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    time: str = Field(..., description="Time in HH:MM format")
    duration_minutes: int = Field(..., gt=0, description="Duration in minutes")
    days: List[str] = Field(..., min_length=1, description="Mon/Tue/Wed/Thu/Fri/Sat/Sun or ['Daily']")
    reminder_minutes: ReminderMinutes = None

    @field_validator("time")
    @classmethod
    def validate_time(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%H:%M")
        except ValueError as exc:
            raise ValueError(
                f"Invalid time format: {value}. Use HH:MM format (e.g., '09:00')"
            ) from exc
        return value

    @field_validator("days")
    @classmethod
    def validate_days(cls, value: List[str]) -> List[str]:
        valid_days = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Daily"}
        # "Monday" and "monday" are as clear as "Mon"
        value = [day[:3].title() if day.lower().endswith("day") else day.title() for day in value]
        for day in value:
            if day not in valid_days:
                raise ValueError(
                    f"Invalid day: {day}. Use Mon/Tue/Wed/Thu/Fri/Sat/Sun or Daily"
                )
        return value


class CreateRecurringAction(BaseModel):
    """Create recurring template."""

    type: Literal["create_recurring"] = "create_recurring"
    template: RecurringTemplatePayload


class RecurringTemplateSet(BaseModel):
    reminder_minutes: ReminderMinutes

    @field_validator("reminder_minutes")
    @classmethod
    def require_value(cls, value):
        if value is None:
            raise ValueError("Recurring update requires reminder_minutes")
        return value


class UpdateRecurringAction(BaseModel):
    """Change the reminder of a recurring template and its coming tasks."""

    type: Literal["update_recurring"] = "update_recurring"
    template_id: int = Field(..., description="ID of recurring template to update")
    set: RecurringTemplateSet


class DeleteRecurringAction(BaseModel):
    """Delete recurring template."""

    type: Literal["delete_recurring"] = "delete_recurring"
    template_id: int = Field(..., description="ID of recurring template to delete")


class RememberAction(BaseModel):
    """Save a lasting fact or wish of the user for later conversations."""

    type: Literal["remember"] = "remember"
    note: NoteText


class ForgetAction(BaseModel):
    """Delete a saved note."""

    type: Literal["forget"] = "forget"
    note_id: int
    note: Optional[str] = Field(None, description="Its text, filled in by the app for the user")


# The discriminator keeps the errors about a wrong action short enough for a small model
Action = Annotated[
    CreateTaskAction
    | UpdateTaskAction
    | DeleteTaskAction
    | CreateRecurringAction
    | UpdateRecurringAction
    | DeleteRecurringAction
    | RememberAction
    | ForgetAction,
    Field(discriminator="type"),
]


class SchedulePlan(BaseModel):
    """Top-level LLM response contract."""

    intent: Optional[str] = Field(default=None, description="What the user wants, in one sentence")
    response_type: AIResponseType = Field(default=AIResponseType.PLAN)
    actions: List[Action] = Field(default_factory=list, description="List of commands to execute")
    summary: Optional[str] = Field(
        default=None,
        description="Optional user-facing explanation. Can be omitted when explanation is disabled.",
    )
    warnings: List[str] = Field(default_factory=list)
    questions: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_response(self):
        if self.response_type != AIResponseType.PLAN and self.actions:
            raise ValueError("Only response_type='plan' may contain actions")

        if self.response_type == AIResponseType.PLAN and not self.actions:
            raise ValueError(
                "response_type='plan' requires at least one action. List every change in "
                "'actions', or use 'analyze' or 'clarify' if nothing changes"
            )

        if self.response_type == AIResponseType.CLARIFY and not (self.questions or self.summary):
            raise ValueError("Clarify response requires at least one question or summary")

        if self.response_type == AIResponseType.ANALYZE and not (self.summary or self.warnings):
            raise ValueError("Analyze response requires summary or warnings")

        return self


class ValidationError(BaseModel):
    """Validation error for a specific action."""

    action_index: int
    error_type: str  # "not_found", "overlap", "invalid_time", "logic_error"
    message: str
    question: Optional[str] = None  # Set when only the user can resolve the error
    user_message: Optional[str] = None  # The same without the hints for the model


class ValidationResult(BaseModel):
    """Result of validating a SchedulePlan."""

    is_valid: bool
    errors: List[ValidationError] = Field(default_factory=list)

    def for_user(self) -> str:
        """What is wrong, each problem once."""
        return ". ".join(dict.fromkeys(e.user_message or e.message for e in self.errors))

    def add_error(
        self,
        index: int,
        error_type: str,
        message: str,
        question: Optional[str] = None,
        user_message: Optional[str] = None,
    ):
        self.is_valid = False
        self.errors.append(
            ValidationError(
                action_index=index,
                error_type=error_type,
                message=message,
                question=question,
                user_message=user_message,
            )
        )
