"""Підрахунок витрат котушок за обраний період."""
from collections import Counter
from datetime import date, timedelta

PERIODS = {"week": "Тиждень", "month": "Місяць", "year": "Рік", "all": "Весь час"}
DAYS_IN_MONTH = 365.25 / 12
MONTHS = "січ лют бер кві тра чер лип сер вер жов лис гру".split()


def month_starts(first, last):
    current = first.replace(day=1)
    while current <= last:
        yield current
        current = (current + timedelta(days=32)).replace(day=1)


def build_stats(rows, period, today, since):
    used = [(date.fromisoformat(r["used_at"][:10]), r["label"], r["spools"]) for r in rows]
    first_data = min([since] + [d for d, _, _ in used])
    if period == "week":
        start = today - timedelta(days=6)
    elif period == "month":
        start = today - timedelta(days=29)
    elif period == "year":  # the current month and the 11 before it
        start = date(today.year - (today.month < 12), today.month % 12 + 1, 1)
    else:
        start = first_data
    used = [u for u in used if start <= u[0] <= today]

    if period in ("week", "month"):
        keys = [start + timedelta(days=i) for i in range((today - start).days + 1)]
        totals = Counter(d for d, _, n in used for _ in range(n))
        bars = [(f"{d:%d.%m}", totals[d]) for d in keys]
    else:
        totals = Counter(d.replace(day=1) for d, _, n in used for _ in range(n))
        bars = [(f"{MONTHS[m.month - 1]} {m:%y}", totals[m]) for m in month_starts(start, today)]

    by_label = Counter()
    for _, label, n in used:
        by_label[label] += n
    total = sum(by_label.values())
    # average only over days that were actually being tracked
    days = (today - max(start, first_data)).days + 1
    return {"bars": bars, "peak": max((v for _, v in bars), default=0), "total": total, "days": days,
            "per_day": total / days, "per_month": total / days * DAYS_IN_MONTH,
            "by_label": by_label.most_common()}
