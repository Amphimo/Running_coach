import datetime as dt
from typing import List

from .plan_utils import DAYS


def next_weekday(week_start: dt.date, weekday_name: str) -> dt.date:
    target = DAYS.index(weekday_name)
    delta = (target - week_start.weekday()) % 7
    return week_start + dt.timedelta(days=delta)


def choose_run_days(weekly_days: int, long_run_day: str) -> List[str]:
    if weekly_days <= 2:
        days = ["Wed", long_run_day]
    elif weekly_days == 3:
        days = ["Tue", "Thu", long_run_day]
    elif weekly_days == 4:
        days = ["Mon", "Wed", "Fri", long_run_day]
    elif weekly_days == 5:
        days = ["Mon", "Tue", "Thu", "Fri", long_run_day]
    else:
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", long_run_day]
    days = list(dict.fromkeys(days))
    days.sort(key=lambda x: DAYS.index(x))
    return days
