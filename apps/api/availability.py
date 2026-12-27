"""IST wall-clock schedules shared by commerce and presentation. Never used for TTLs."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import TypedDict

IST = timezone(timedelta(hours=5, minutes=30))
_HHMM = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
LUNCH_MINUTE = 12 * 60 + 30


def minute_of_day(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def minute_ist(fixed: str | None) -> int:
    if fixed:
        return minute_of_day(fixed)
    now = datetime.now(IST)
    return now.hour * 60 + now.minute


def label(minute: int, *, tomorrow: bool = False) -> str:
    time = f"{minute // 60:02}:{minute % 60:02}"
    return time + " tomorrow" if tomorrow else time


class ClockInfo(TypedDict):
    fixed: bool
    time: str


def clock_info(fixed: str | None) -> ClockInfo:
    return {"fixed": bool(fixed), "time": label(minute_ist(fixed))}


@dataclass(frozen=True)
class Hours:
    start: int
    end: int

    def contains(self, minute: int) -> bool:
        if self.start < self.end:
            return self.start <= minute < self.end
        return minute >= self.start or minute < self.end

    def status(self, minute: int) -> str:
        if self.contains(minute):
            return "Open · Closes at " + label(self.end, tomorrow=self.end < minute)
        return "Closed · Opens at " + label(self.start, tomorrow=self.start < minute)


@lru_cache(maxsize=128)
def schedule(hours: str) -> Hours | None:
    if not re.fullmatch(f"{_HHMM}-{_HHMM}", hours):
        return None
    start, end = map(minute_of_day, hours.split("-"))
    return Hours(start, end) if start != end else None


def serves_lunch(hours: str) -> bool:
    window = schedule(hours)
    return window is not None and window.contains(LUNCH_MINUTE)
