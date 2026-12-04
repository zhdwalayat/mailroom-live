"""Send dates: work out when the next issue goes out."""

from datetime import date, timedelta


def next_send_date(run_date: date) -> date:
    """Return the first Monday of the month after the run date's month."""
    # 32 days after the 1st of a month always falls in the next month.
    next_month = (run_date.replace(day=1) + timedelta(days=32)).replace(day=1)
    # weekday() numbers Monday as 0.
    return next_month + timedelta(days=-next_month.weekday() % 7)
