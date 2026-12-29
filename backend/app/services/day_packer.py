"""Puts the tasks of a plan close together, one day after another."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Callable, Dict, List, Optional

BREAK_MINUTES = 15
MAX_DAYS_AHEAD = 60
PARTS_OF_DAY = {
    "morning": (time(0, 0), time(12, 0)),
    "afternoon": (time(13, 0), time(17, 0)),
    "evening": (time(17, 0), time(23, 59)),
}


@dataclass
class Busy:
    start: datetime
    end: datetime
    needs_break: bool = True  # A break next to lunch or another routine is not needed


@dataclass
class FlexibleTask:
    """A task that may go anywhere within what the user asked for."""

    minutes: int
    start: datetime  # What the assistant wrote. It gives the order
    first_day: Optional[date] = None
    deadline: Optional[date] = None
    keeps_day: bool = False  # The user named the day
    part_of_day: Optional[str] = None  # Named by the user
    usual_part: Optional[str] = None  # From a habit. It gives way rather than leave a day empty


class DayPacker:
    def __init__(
        self,
        busy: List[Busy],
        get_hours: Callable[[date], tuple[datetime, datetime]],
        get_used_minutes: Callable[[date], int],
        daily_minutes: int,
        days_off: List[int],
        now: datetime,
        starts_later: bool = False,
        earliest_time: Optional[time] = None,
        latest_time: Optional[time] = None,
        pause_minutes: int = BREAK_MINUTES,
        most_per_day: Optional[int] = None,
        placed: Optional[Dict[date, int]] = None,
    ):
        self.busy = busy
        self.get_hours = get_hours
        self.get_used_minutes = get_used_minutes
        self.daily_minutes = daily_minutes
        self.days_off = days_off
        self.now = now
        self.starts_later = starts_later  # Than today, so the first day of the plan stays
        self.earliest_time = earliest_time
        self.latest_time = latest_time
        self.pause = timedelta(minutes=pause_minutes)
        self.most_per_day = most_per_day  # Tasks of this plan
        self.placed = placed or {}  # Tasks of this plan at times that stay, by day

    def pack(self, tasks: List[FlexibleTask]) -> List[datetime]:
        """New starts in the order of the given tasks. A task without room keeps its start."""
        # Tasks with a named day first, so that the others do not take their place
        by_start = sorted(range(len(tasks)), key=lambda i: (not tasks[i].keeps_day, tasks[i].start))
        starts, misses_deadline = self._place(tasks, by_start)
        if misses_deadline:
            urgent_first = sorted(
                by_start, key=lambda i: (not tasks[i].keeps_day, tasks[i].deadline or date.max)
            )
            starts, _ = self._place(tasks, urgent_first)
        return starts

    def _place(self, tasks: List[FlexibleTask], order: List[int]) -> tuple[List[datetime], bool]:
        busy = list(self.busy)
        used = {}
        placed = dict(self.placed)
        starts = [task.start for task in tasks]
        first_day = self.now.date()
        if self.starts_later:
            first_day = max(first_day, min(starts).date())
        misses_deadline = False

        for index in order:
            task = tasks[index]
            length = timedelta(minutes=task.minutes)
            if task.keeps_day:
                days = [task.start.date()]
            else:
                earliest = max(first_day, task.first_day or first_day)
                days = [earliest + timedelta(days=offset) for offset in range(MAX_DAYS_AHEAD)]
            for day in days:
                minutes = used.setdefault(day, self.get_used_minutes(day))
                if not task.keeps_day:
                    if day.weekday() in self.days_off:
                        continue
                    # A task longer than the limit gets a day of its own
                    if minutes and minutes + task.minutes > self.daily_minutes:
                        continue
                    if self.most_per_day and placed.get(day, 0) >= self.most_per_day:
                        continue
                start = self._find_start(day, length, task.part_of_day or task.usual_part, busy)
                if start is None and not task.part_of_day:
                    start = self._find_start(day, length, None, busy)
                if start is None:
                    continue
                starts[index] = start
                used[day] += task.minutes
                break
            start = starts[index]
            busy.append(Busy(start, start + length))
            placed[start.date()] = placed.get(start.date(), 0) + 1
            misses_deadline |= bool(task.deadline and start.date() > task.deadline)
        return starts, misses_deadline

    def _find_start(
        self, day: date, length: timedelta, part_of_day: Optional[str], busy: List[Busy]
    ) -> Optional[datetime]:
        opening, closing = self.get_hours(day)
        if self.earliest_time:
            opening = max(opening, datetime.combine(day, self.earliest_time))
        if self.latest_time:
            closing = min(closing, datetime.combine(day, self.latest_time))
        start, latest = max(opening, self._next_quarter()), closing - length
        if part_of_day in PARTS_OF_DAY:
            begin, end = (datetime.combine(day, moment) for moment in PARTS_OF_DAY[part_of_day])
            if begin < closing and end > opening:  # Else the user does not work then
                start, latest = max(start, begin), min(latest, end)

        for item in sorted(busy, key=lambda item: item.start):
            pause = self.pause if item.needs_break else timedelta(0)
            if item.start - pause < start + length and item.end + pause > start:
                start = item.end + pause
        return start if start <= latest else None

    def _next_quarter(self) -> datetime:
        now = self.now.replace(second=0, microsecond=0)
        return now + timedelta(minutes=15 - now.minute % 15)
