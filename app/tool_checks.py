"""Checks that run BEFORE a tool executes: did the customer actually say it?

Pure functions (no database, no LLM), so they are easy to test.
Each check returns None when the request is fine, or an error message
that is sent back to the LLM as the tool result.
"""

import re
from datetime import date, timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTHS = "|".join(sorted(MONTHS, key=len, reverse=True))
_WEEKDAYS = "|".join(WEEKDAYS)

FOUR_DIGITS_RE = re.compile(r"(?<!\d)\d{4}(?!\d)")
ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
IN_DAYS_RE = re.compile(r"\bin\s+(\d{1,3})\s+days?\b")
DAY_MONTH_RE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTHS})\b")
MONTH_DAY_RE = re.compile(rf"\b({_MONTHS})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b")
ORDINAL_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b")
WEEKDAY_RE = re.compile(rf"\b(next\s+)?({_WEEKDAYS})\b")
TOMORROW_RE = re.compile(r"\b(tomorrow|kal)\b")
TODAY_RE = re.compile(r"\b(today|tonight|aaj)\b")

AFFIRM_RE = re.compile(
    r"^\W*(yes|yeah|yep|yup|okay|ok|sure|fine|correct|right|agreed|done|haan|han|"
    r"theek hai|thik hai|that works|works for me|sounds good)\b"
)
UNSURE_RE = re.compile(
    r"\b(not (completely |totally |really )?sure|might|maybe|perhaps|i think|i guess|"
    r"don'?t know|but|however|if|can i|could i|is it possible)\b|\?"
)


def customer_texts(messages: list[dict]) -> list[str]:
    """Only what the CUSTOMER said (role 'user'), never the assistant's words."""
    return [m.get("content") or "" for m in messages if m.get("role") == "user"]


def _add_day_month(found: set, today: date, day: int, month: int) -> None:
    """Keep an explicit month/day in this calendar year, even when already past.

    A past date must be clarified, not silently moved into the following year.
    """
    try:
        found.add(date(today.year, month, day))
    except ValueError:
        return


def _add_day_of_month(found: set, today: date, day: int) -> None:
    # Preserve past dates in the current month; advance only if the day does
    # not exist in that month (for example, the 31st in April).
    year, month = today.year, today.month
    for _ in range(2):
        try:
            candidate = date(year, month, day)
        except ValueError:
            candidate = None
        if candidate:
            found.add(candidate)
            return
        month += 1
        if month == 13:
            month, year = 1, year + 1


def dates_in_text(texts: list[str], today: date) -> set[date]:
    """Every date these words can mean. Empty set = no date we understand."""
    found: set[date] = set()
    for raw in texts:
        t = raw.lower()

        for m in ISO_RE.finditer(t):
            try:
                found.add(date(int(m[1]), int(m[2]), int(m[3])))
            except ValueError:
                pass
        t = ISO_RE.sub(" ", t)

        for m in IN_DAYS_RE.finditer(t):
            found.add(today + timedelta(days=int(m[1])))
        t = IN_DAYS_RE.sub(" ", t)

        for m in DAY_MONTH_RE.finditer(t):
            _add_day_month(found, today, int(m[1]), MONTHS[m[2]])
        t = DAY_MONTH_RE.sub(" ", t)

        for m in MONTH_DAY_RE.finditer(t):
            _add_day_month(found, today, int(m[2]), MONTHS[m[1]])
        t = MONTH_DAY_RE.sub(" ", t)

        for m in ORDINAL_RE.finditer(t):
            _add_day_of_month(found, today, int(m[1]))
        t = ORDINAL_RE.sub(" ", t)

        if "day after tomorrow" in t or "parso" in t:
            found.add(today + timedelta(days=2))
        t = t.replace("day after tomorrow", " ")
        if TOMORROW_RE.search(t):
            found.add(today + timedelta(days=1))
        if TODAY_RE.search(t):
            found.add(today)

        for m in WEEKDAY_RE.finditer(t):
            weekday = WEEKDAYS.index(m[2])
            ahead = (weekday - today.weekday()) % 7
            if m[1]:
                first = today + timedelta(days=ahead or 7)
                found.update({first, first + timedelta(days=7)})
            elif ahead == 0:
                found.update({today, today + timedelta(days=7)})
            else:
                found.add(today + timedelta(days=ahead))
    return found


def _last_user_index(messages: list[dict]) -> int:
    return max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)


def dates_customer_accepted(messages: list[dict], today: date) -> set[date]:
    """Dates the agent proposed that the customer's LATEST message clearly accepted."""
    last_user = _last_user_index(messages)
    if last_user <= 0:
        return set()
    reply = (messages[last_user].get("content") or "").strip().lower()
    if not AFFIRM_RE.match(reply) or UNSURE_RE.search(reply):
        return set()
    for m in reversed(messages[:last_user]):
        if m.get("role") == "assistant":
            return dates_in_text([m.get("content") or ""], today)
    return set()


def dates_customer_agreed_to(messages: list[dict], today: date) -> set[date]:
    """Use only the latest customer turn, unless it clearly accepts the last proposal."""
    accepted = dates_customer_accepted(messages, today)
    if accepted:
        return accepted
    last_user = _last_user_index(messages)
    if last_user < 0:
        return set()
    return dates_in_text([messages[last_user].get("content") or ""], today)


def check_ptp_date(args: dict, messages: list[dict], today: date) -> str | None:
    agreed = dates_customer_agreed_to(messages, today)
    if not agreed:
        return (
            "The customer has not stated or clearly accepted a payment date. "
            "Ask on which day they will pay, or propose one specific day and wait "
            "for a clear yes. Do not choose a date yourself."
        )
    try:
        chosen = date.fromisoformat(str(args.get("ptp_date", "")))
    except ValueError:
        return None  # Pydantic reports malformed tool arguments.
    if chosen < today:
        return (
            f"The customer-mentioned date {chosen.isoformat()} is already in the past. "
            "Do not change its year or choose another date. Explain that it has passed "
            "and ask the customer for a new date. Do not log a promise yet."
        )
    if chosen not in agreed:
        options = ", ".join(f"{d.isoformat()} ({d.strftime('%A')})" for d in sorted(agreed))
        return (
            "The date does not match the customer's latest message. "
            f"The date(s) they stated are: {options}. "
            "Use the exact customer-stated date if valid, or ask them to clarify. "
            "Do not substitute a different date."
        )
    return None


def check_verification_code(args: dict, messages: list[dict]) -> str | None:
    code = str(args.get("verification_code", "")).strip()
    if not code:
        return None
    for text in customer_texts(messages):
        if code in FOUR_DIGITS_RE.findall(text):
            return None
    return (
        "The customer has not said that 4-digit code. Ask for the last four digits "
        "of their PAN or their birth year. Never guess, and never cut digits from a longer number."
    )


def ptp_logged_this_turn(messages: list[dict]) -> bool:
    """True if a successful promise tool result followed the latest customer turn."""
    last_user = _last_user_index(messages)
    return any(
        m.get("role") == "tool"
        and '"ok":true' in (m.get("content") or "").replace(" ", "")
        and '"ptp_id"' in (m.get("content") or "")
        for m in messages[last_user + 1:]
    )


def ptp_confirmation_allowed(messages: list[dict], today: date) -> bool:
    """Require a clear yes after the assistant reads back a date and amount."""
    last_user = _last_user_index(messages)
    if last_user <= 0:
        return False
    answer = (messages[last_user].get("content") or "").strip().lower()
    if not AFFIRM_RE.match(answer):
        return False

    # A clear affirmative can be accompanied by frustration or a request to end
    # the call. Do not let punctuation alone invalidate that confirmation, but
    # still reject explicit uncertainty.
    frustration_or_close = bool(re.search(
        r"\\b(how many times|already confirmed|i already said|repeat the same|"
        r"end the call|end this call|hang up|please disconnect)\\b",
        answer,
    ))
    explicit_uncertainty = bool(re.search(
        r"\\b(not (completely |totally |really )?sure|might|maybe|perhaps|"
        r"i think|i guess|don'?t know)\\b",
        answer,
    ))
    if explicit_uncertainty or (UNSURE_RE.search(answer) and not frustration_or_close):
        return False
    previous_assistant = next(
        (m.get("content") or "" for m in reversed(messages[:last_user])
         if m.get("role") == "assistant"),
        "",
    ).lower()
    # A generic "I recorded your promise" is not an adequate read-back.
    has_date = bool(dates_in_text([previous_assistant], today))
    has_amount = bool(re.search(r"(?:₹|rs\.?|rupees)\s*[\d,]+", previous_assistant))
    asks_confirmation = any(
        phrase in previous_assistant
        for phrase in ("is that correct", "please confirm", "can you confirm", "do you confirm")
    )
    return has_date and has_amount and asks_confirmation


def check_tool_request(name: str, args: dict, messages: list[dict], today: date) -> str | None:
    if name == "verify_customer":
        return check_verification_code(args, messages)
    if name == "log_promise_to_pay":
        return check_ptp_date(args, messages, today)
    if name == "mark_disposition" and args.get("status") == "PTP_AGREED":
        if ptp_logged_this_turn(messages):
            return (
                "The promise was just recorded. Read the recorded date and amount back "
                "to the customer and wait for their response in a later turn."
            )
        if not ptp_confirmation_allowed(messages, today):
            return (
                "Do not end the call yet. The promise must already be recorded, and the "
                "customer must clearly say yes to the assistant's read-back of the recorded "
                "date and amount. Ask for confirmation or clarify the commitment."
            )
    return None
