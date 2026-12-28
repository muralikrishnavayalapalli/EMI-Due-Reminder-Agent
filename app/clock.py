"""One place that says which day it is, so that tests and evals can use a fixed date."""
from datetime import date


def today() -> date:
    return date.today()
