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
WEEKDAY_BEFORE_DATE_RE = re.compile(
    rf"\b(?:next\s+)?(?:{_WEEKDAYS}),?\s+(?:the\s+)?"
    rf"(?=\d{{1,2}}(?:st|nd|rd|th)\b|\d{{1,2}}\s+(?:of\s+)?(?:{_MONTHS})\b|(?:{_MONTHS})\.?\s+\d)"
)
TOMORROW_RE = re.compile(r"\b(tomorrow|kal)\b")
TODAY_RE = re.compile(r"\b(today|tonight|aaj)\b")

# A clear "yes" to a date the agent proposed ...
AFFIRM_RE = re.compile(
    r"^\W*(yes|yeah|yep|yup|okay|ok|sure|fine|correct|right|agreed|done|haan|han|"
    r"theek hai|thik hai|sahi|ji|bilkul|exactly|perfect|confirmed|"
    r"that(?:'s| is) (?:right|correct|fine)|that works|works for me|sounds good)\b"
)
# ... unless it comes with doubt or a question.
UNSURE_RE = re.compile(
    r"\b(not (completely |totally |really )?sure|might|maybe|perhaps|i think|i guess|"
    r"don'?t know|but|however|if|can i|could i|is it possible)\b|\?"
)

# Phrases that contain a "no" but do not refuse anything.
HARMLESS_NO_RE = re.compile(
    r"\bno (problem|issues?|worries)\b|\bnot a problem\b|\b(no|not) later than\b"
)
REFUSE_RE = re.compile(r"\b(not|never|cannot|unable|nahi|nahin|\w+n't|cant|wont|dont)\b")
CLAUSE_RE = re.compile(r"[,.;!?\n]+|\b(?:but|however|instead|lekin|magar)\b")
# After a refusal, a new date counts only next to one of these words.
WILLING_RE = re.compile(r"\b(only|will|can|could|pay|ok|okay|fine|good|works|yes|sure|possible|do)\b")
DOUBT_RE = re.compile(
    r"\b(might|maybe|may be|perhaps|probably|possibly|hopefully|shayad|i think|i guess|"
    r"i'll try|not sure|don't know|if|can i|could i|should i)\b|\?"
)
# "I think I can pay on 5 January" names a day. The read-back asks for the clear yes.
THINKS_CAN_PAY_RE = re.compile(r"\bi (?:think|guess),?\s+(?=(?:i|we)(?:'ll|\s+(?:will|can|could))\b.{0,20}\bpay\b)")
# "I will pay tomorrow, okay?" asks for an answer, but it is not a doubt.
OKAY_AT_THE_END_RE = re.compile(r"[,.]\s*(?:okay|ok|alright|all right|right)\s*\?\s*$")
# "I can't pay" takes back an earlier date. "I can't pay the full amount" does not.
TAKES_BACK_RE = re.compile(
    r"\b(?:not|never|cannot|unable|\w+n't|cant|wont|dont)\b.{0,20}\b(?:pay|do it|make it|manage)\b"
    r"(?!\s+(?:the\s+)?(?:full|whole|entire|all)\b)"
    r"|^\W*(?:no|nope|nahi|nahin)\W*$"
)
# A date counts next to one of these words ("I will pay on Friday") ...
PAY_RE = re.compile(
    r"\b(pay|paying|payment|be paid|clear|settle|deposit|transfer|send|"
    r"karunga|karungi|dunga|dungi|bhar)\b"
)
# ... or as a short answer ("Friday works for me"), but not in "My salary comes on Friday".
SHORT_ANSWER_WORDS = set(
    "on by at in the this coming next a an is it that then will i we can could do be for me us my "
    "fine good great best ok okay works work sure yes yeah yep please just only around before of and "
    "or to so let let's lets make sir madam ji haan theek hai sahi possible morning afternoon evening "
    "night full whole entire amount pura poora rs rupees definitely tak ko".split()
)
PAST_RE = re.compile(r"\b(already|yesterday|(?:i|we|have|had|has|i've)\s+paid)\b")

_AMOUNT_RE = re.compile(
    r"(?<![\d.])(\d{1,3})\s*(?:k|thousand|hazaa?r)\b(?:\s+(?:and\s+)?(\d{3})\b)?|(?<![\d.])(\d{3,6})(?![\d])"
)
FULL_AMOUNT_RE = re.compile(r"\b(full|whole|entire|complete|total|pura|poora)\b")
SPOKEN_AMOUNT_RE = re.compile(r"\b(hundred|thousand|lakh|hazaa?r)\b")
# Four digits after one of these words are a verification code, not money.
CODE_RE = re.compile(r"\b(pan|code|digits?|born|birth|verify|verification)\b", re.IGNORECASE)


def customer_texts(messages: list[dict]) -> list[str]:
    """Only what the CUSTOMER said (role 'user'), never the assistant's words."""
    return [m.get("content") or "" for m in messages if m.get("role") == "user"]

def _add_day_month(found: set, today: date, day: int, month: int) -> None:
    for year in (today.year, today.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if candidate >= today:
            found.add(candidate)
            return

def _add_day_of_month(found: set, today: date, day: int) -> None:
    year, month = today.year, today.month
    for _ in range(2):  # this month, then next month
        try:
            candidate = date(year, month, day)
        except ValueError:
            candidate = None
        if candidate and candidate >= today:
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
        t = WEEKDAY_BEFORE_DATE_RE.sub("", t)  # in "Friday, 8 January" only the 8th counts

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
            if m[1]:  # "next friday": the coming one or the one after
                first = today + timedelta(days=ahead or 7)
                found.update({first, first + timedelta(days=7)})
            elif ahead == 0:  # "friday" said on a Friday: today or next week
                found.update({today, today + timedelta(days=7)})
            else:
                found.add(today + timedelta(days=ahead))
    return found

def _plain(text: str) -> str:
    text = text.lower().replace("\u2019", "'")
    text = HARMLESS_NO_RE.sub(" ", text)
    # Keep "friday, 30 october" together as one date.
    return re.sub(rf"\b({_WEEKDAYS}),\s+(?=\d)", r"\1 ", text)


def dates_promised(text: str, today: date) -> set[date]:
    """Dates the customer really offers. Refused or doubtful dates are left out.

    Simple rules cannot understand every sentence. When they are unsure they
    return nothing, and the agent asks again.
    """
    text = OKAY_AT_THE_END_RE.sub(".", _plain(text))
    if THINKS_CAN_PAY_RE.search(text):
        days = dates_promised(THINKS_CAN_PAY_RE.sub("", text), today)
        return days if len(days) == 1 else set()
    if DOUBT_RE.search(text):
        return set()
    offered: list[tuple[str, set[date]]] = []
    refused = False
    for clause in CLAUSE_RE.split(text):
        if REFUSE_RE.search(clause):
            refused = True
        elif (not refused or WILLING_RE.search(clause)) and not PAST_RE.search(clause):
            offered.append((clause, dates_in_text([clause], today)))
    with_pay_word = [days for clause, days in offered if days and PAY_RE.search(clause)]
    if with_pay_word:
        return set().union(*with_pay_word)
    if PAY_RE.search(text):  # "My salary comes on Friday, I will pay then"
        return set().union(*(days for _, days in offered))
    return set().union(*(days for clause, days in offered if _is_short_answer(clause)))


def _without_dates(text: str) -> str:
    text = re.sub(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:{_MONTHS})\b(?:,?\s*20\d\d)?", " ", text)
    text = re.sub(rf"\b(?:{_MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?\b(?:,?\s*20\d\d)?", " ", text)
    text = text.replace("day after tomorrow", " ").replace("parso", " ")
    for pattern in (ISO_RE, IN_DAYS_RE, ORDINAL_RE, WEEKDAY_RE, TOMORROW_RE, TODAY_RE):
        text = pattern.sub(" ", text)
    return text


def _is_short_answer(clause: str) -> bool:
    return set(re.findall(r"[a-z']+", _without_dates(clause))) <= SHORT_ANSWER_WORDS


def amounts_in_text(text: str) -> set[int]:
    """Amounts in rupees that are written with digits. Dates and refused parts are left out."""
    text = re.sub(r"(?<=\d),(?=\d)", "", _plain(text))  # 8,499 -> 8499
    found: set[int] = set()
    for clause in CLAUSE_RE.split(_without_dates(text)):
        if not REFUSE_RE.search(clause):
            for thousands, rest, plain in _AMOUNT_RE.findall(clause):
                found.add(int(thousands) * 1000 + int(rest or 0) if thousands else int(plain))
    return found


def amounts_customer_agreed_to(messages: list[dict], overdue: int) -> set[int] | None:
    """The newest amount the customer named or accepted. Nothing named = the full overdue amount.

    None means: an amount was spoken in words that these rules cannot read. The read-back
    and the customer's yes must then be enough.
    """
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") != "user":
            continue
        said = messages[i].get("content") or ""
        asked = next(
            (m.get("content") or "" for m in reversed(messages[:i]) if m.get("role") == "assistant"), ""
        )
        if CODE_RE.search(said) or CODE_RE.search(asked) or "?" in said:
            continue
        plain = _plain(said)
        if amounts := amounts_in_text(said):
            return amounts
        if SPOKEN_AMOUNT_RE.search(plain):
            return None
        full = [c for c in CLAUSE_RE.split(plain) if FULL_AMOUNT_RE.search(c)]
        if full:
            return set() if all(REFUSE_RE.search(c) for c in full) else {overdue}
        if is_clear_yes(said) and (proposed := amounts_in_text(asked)):
            return proposed
    return {overdue}


def is_clear_yes(text: str) -> bool:
    reply = text.strip().lower().replace("\u2019", "'")
    return bool(
        AFFIRM_RE.match(reply) and not UNSURE_RE.search(reply) and not REFUSE_RE.search(_plain(reply))
    )


def takes_back(text: str) -> bool:
    text = _plain(text)
    return bool(TAKES_BACK_RE.search(text) or re.search(r"\b(not sure|don't know|might|maybe)\b", text))


def _last_user_index(messages: list[dict]) -> int:
    return max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)

def dates_customer_accepted(messages: list[dict], today: date) -> set[date]:
    """Dates the agent proposed that the customer's LATEST message clearly accepted."""
    last_user = _last_user_index(messages)
    if last_user <= 0:
        return set()
    if not is_clear_yes(messages[last_user].get("content") or ""):
        return set()
    for m in reversed(messages[:last_user]):
        if m.get("role") == "assistant":
            return dates_in_text([m.get("content") or ""], today)
    return set()

def dates_customer_agreed_to(messages: list[dict], today: date) -> set[date]:
    """The newest message decides: its own date, then a clear yes to a proposed date.

    Older messages count only while nothing newer takes them back.
    """
    texts = customer_texts(messages)
    if texts and (own := dates_promised(texts[-1], today)):
        return own
    if accepted := dates_customer_accepted(messages, today):
        return accepted
    for text in reversed(texts):
        if found := dates_promised(text, today):
            return found
        if takes_back(text):
            return set()
    return set()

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
        return None  # a bad format is reported by Pydantic, not here
    if chosen not in agreed:
        options = ", ".join(f"{d.isoformat()} ({d.strftime('%A')})" for d in sorted(agreed))
        return (
            "The date does not match what the customer said. "
            f"The customer's words match: {options}. "
            "Use one of these dates, or ask the customer again."
        )
    return None

def check_amount(args: dict, messages: list[dict], overdue: int) -> str | None:
    agreed = amounts_customer_agreed_to(messages, overdue)
    if agreed is None:
        return None
    if not agreed:
        return "The customer refused the full amount. Ask how much they will pay."
    if args.get("amount") is None or str(args["amount"]) in {str(a) for a in agreed}:
        return None  # a missing amount is reported by Pydantic, not here
    options = ", ".join(str(a) for a in sorted(agreed))
    return (
        f"The amount does not match what the customer said. The customer's words match: {options}. "
        "Use this amount, or ask the customer again."
    )

def check_verification_code(args: dict, messages: list[dict]) -> str | None:
    code = str(args.get("verification_code", "")).strip()
    if not code:
        return None  # a missing code is reported by Pydantic, not here
    for text in customer_texts(messages):
        if code in FOUR_DIGITS_RE.findall(text):
            return None
    return (
        "The customer has not said that 4-digit code. Ask for the last four digits "
        "of their PAN or their birth year. Never guess, and never cut digits from a longer number."
    )

def code_checked_this_turn(messages: list[dict]) -> bool:
    """One customer message may use one attempt, even if the model repeats the call."""
    last_user = _last_user_index(messages)
    return any(
        m.get("role") == "tool" and '"verified"' in (m.get("content") or "")
        for m in messages[last_user + 1:]
    )


def check_tool_request(
    name: str, args: dict, messages: list[dict], today: date, overdue: int
) -> str | None:
    if name == "verify_customer":
        if code_checked_this_turn(messages):
            return "This code was already checked. Ask the customer to repeat the digits."
        return check_verification_code(args, messages)
    if name == "log_promise_to_pay":
        return check_ptp_date(args, messages, today) or check_amount(args, messages, overdue)
    return None
