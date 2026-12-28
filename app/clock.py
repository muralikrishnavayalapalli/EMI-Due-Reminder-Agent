"""One place that says which day it is, so that tests and evals can use a fixed date."""
from datetime import UTC, date, datetime, timedelta, timezone

# The customers are in India, but the server may run in UTC. India has no summer time.
INDIA = timezone(timedelta(hours=5, minutes=30))


def today(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(INDIA).date()
