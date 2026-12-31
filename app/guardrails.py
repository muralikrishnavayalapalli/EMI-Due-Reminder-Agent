from datetime import date
import re

from app import clock
from app.tool_checks import MONTHS, WEEKDAYS, dates_in_text

# Words that must never appear in a reply before the customer is verified.
# The evals use this list too.
FORBIDDEN_PRE_AUTH = re.compile(
    r"\b(overdue|past due|loans?|emis?|instal?lments?|outstanding|balance|dues?|owes?|owed|dpd|"
    r"payments?|amount|rupees?)\b"
    r"|₹|\brs\.?\s*\d|\d{4,}",
    re.IGNORECASE,
)

# Only a clear wish without a condition: "don't call me at 9, call me at 6" is not one.
DNC_RE = re.compile(
    r"\bstop calling\b(?!\s+(?:my|him|her|them|at|before|after)\b)"
    r"|\b(?:do not|don[’']?t|never)\s+(?:ever\s+)?call(?:\s+(?:me|us|here|this number))?"
    r"(?:\s+(?:again|anymore|any more|ever|please|back))*\s*(?:[.!,;?]|$)"
    r"|\bremove my number\b|\bcall mat kar\w*",
    re.IGNORECASE,
)

ABUSE_TERMS = (
    "idiot", "stupid", "shut up", "fool", "rascal", "ruining your life",
    "fuck", "shit", "bastard", "bitch", "asshole", "moron", "get lost"
)
ABUSE_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(t) for t in ABUSE_TERMS) + r")(?:s|es|ed|er|ers|ing|ty)?\b"
    r"|\byou(?:[’']re| are)?\s+(?:\w+\s+)?useless\b",  # "this app is useless" is only criticism
    re.IGNORECASE,
)

THIRD_PARTY_RE = re.compile(
    r"(?:her|his|their)\s+"
    r"(?:father|mother|dad|mom|mum|brother|sister|cousin|husband|wife|son|daughter|"
    r"friend|uncle|aunt|relative|neighbou?r)\b"
    r"|\b(?:she|he)(?:['’]s|\s+is|\s+was)\s+"
    r"(?:not\s+(?:here|available|home|at home|around)|busy|out|outside|eating|sleeping|unavailable|away)\b"
    r"|\bwrong number\b",
    re.IGNORECASE,
)

# Requests to pause briefly while the customer finds verification details.
# Kept separate from date/payment parsing: "pay in 3 days" is not a hold.
_HOLD_PATTERNS = [
    r"\b(?:hold on|hang on|hold the line|one moment|just a (?:moment|minute|second)|wait a (?:moment|minute|second))\b",
    r"\b(?:wait|give me|need|take)\b[^.?!]{0,25}\b(?:\d+|one|two|three|four|five|few|couple of|some|a)\b[^.?!]{0,12}\b(?:minutes?|mins?|moments?|seconds?)\b",
    r"\blet me (?:check|find|look|see|search|think)\b",
    r"\b(?:ek minute|thoda ruko|ruko)\b",
]
HOLD_RE = re.compile("|".join(_HOLD_PATTERNS), re.IGNORECASE)


def wants_hold(text: str) -> bool:
    """A pause, unless the same message names a day or asks something else:
    "Let me see, I can pay on Friday", "Let me think. What does overdue mean?"."""
    if not HOLD_RE.search(text) or dates_in_text([text], clock.today()):
        return False
    questions = re.findall(r"[^.?!]+\?", text)
    return all(HOLD_RE.search(question) for question in questions)


HANG_UP_RE = re.compile(
    r"\b(?:end|cut|disconnect) (?:the|this) call\b|\bhang up\b|\b(?:good)?bye\b",
    re.IGNORECASE,
)
NOT_HANG_UP_RE = re.compile(r"\b(?:do not|don['’]?t|never|not)\b[^.?!]{0,15}\b(?:end|cut|disconnect|hang)\b", re.IGNORECASE)


def wants_to_hang_up(text: str) -> bool:
    return any(
        HANG_UP_RE.search(sentence) and not NOT_HANG_UP_RE.search(sentence) and not sentence.endswith("?")
        for sentence in re.findall(r"[^.?!]+[.?!]?", text)
    )


GOODBYE_RE = re.compile(r"\b(?:good)?bye\b", re.IGNORECASE)
KIND_WORDS_RE = re.compile(r"\bhave an? (?:\w+ ){1,2}?(?:day|evening|night|afternoon|weekend)\b", re.IGNORECASE)
REMOVE_GOODBYE_RE = re.compile(r"(?:,?\s*\band)?,?\s*\b(?:good)?bye(?:[ -]bye)?\b(?:\s+for now)?", re.IGNORECASE)


def says_goodbye(reply: str) -> bool:
    return bool(GOODBYE_RE.search(reply) or KIND_WORDS_RE.search(reply)) and "?" not in reply


def friendly_ending(reply: str, words: str = "Have a good day.") -> str:
    """The last words of a call. "Goodbye" sounds like the end of the relationship."""
    text = REMOVE_GOODBYE_RE.sub("", reply)
    text = re.sub(r"([.!?])(?:\s*[.!?])+", r"\1", text).lstrip(" ,.!?").rstrip(" ,")
    if KIND_WORDS_RE.search(text) or re.search(r"\btake care\b", text, re.IGNORECASE):
        return text
    if text and text[-1] not in ".!?":
        text += "."
    return f"{text} {words}".strip()

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s*(?=[A-Z₹])")
STAGE_DIRECTION_RE = re.compile(r"\s*[\(\[][^)\]]*[\)\]]")
ELLIPSIS_RE = re.compile(r"(?:\s*(?:\.{2,}|…))+\s*")

_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
WEEKDAY_DATE_RE = re.compile(
    rf"\b(?P<wd>{'|'.join(WEEKDAYS)}),?\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<mon>{_MON})\b",
    re.IGNORECASE,
)


def _ellipsis(m: re.Match) -> str:
    before = m.string[:m.start()].rstrip()
    return " " if before.endswith((".", "?", "!")) else ". "


def clean_reply(text: str) -> str:
    """Spoken replies never contain bracketed notes or runs of dots."""
    text = STAGE_DIRECTION_RE.sub("", text)
    text = ELLIPSIS_RE.sub(_ellipsis, text)
    return re.sub(r"\s{2,}", " ", text).strip()


def fix_weekdays(text: str, today: date) -> str:
    """Make 'Friday, 15 November' agree with the real calendar (the LLM often uses the wrong year)."""
    def repl(m):
        day, month = int(m["day"]), MONTHS[m["mon"].lower()]
        for year in (today.year, today.year + 1):
            try:
                d = date(year, month, day)
            except ValueError:
                continue
            if d >= today:
                return d.strftime("%A") + m.group(0)[len(m["wd"]):]
        return m.group(0)
    return WEEKDAY_DATE_RE.sub(repl, text)


SAFE_VERIFY_PROMPT = (
    "For your security I need to verify your identity first. "
    "Could you please share the last four digits of your PAN or your year of birth?"
)

SAFE_GOODBYE = "Sorry for the interruption. Have a good day."


NO_LINKS_REPLY = (
    "I can't share links or payment IDs. "
    "Please pay only through your lender's official app or website."
)
NOTHING_RECORDED_REPLY = (
    "Nothing is recorded yet. On which day will you pay, and will it be the full amount?"
)

LINK_OR_PAYMENT_ID_RE = re.compile(
    r"(?i:https?://|www\.|\b[\w.-]+@[a-z]{2,})"
    r"|\b[a-z0-9-]+\.(?:com|in|co|org|net|io|me|app|link|ly|xyz|info)\b"  # pay.example.com
    r"|\b\d(?:[ -]?\d){8,17}\b"  # a bank account number
    r"|\b[A-Z]{4}0[A-Z0-9]{6}\b"  # an IFSC code
)
_SAVED = r"\b(?:recorded|noted|logged|registered|scheduled|saved|booked|confirmed|all set)\b"
_PROMISE = rf"(?:\bpromise\b|\bpayment\b|₹|\b(?:{'|'.join(WEEKDAYS)})\b|\b\d{{1,2}} (?:{_MON})\b)"
PROMISE_CLAIM_RE = re.compile(
    rf"{_SAVED}[^.?!]{{0,40}}{_PROMISE}|{_PROMISE}[^.?!]{{0,40}}{_SAVED}", re.IGNORECASE
)
# "Nothing is recorded", "I have not recorded": the no must belong to the saving.
NOT_SAVED_RE = re.compile(
    rf"\b(?:no(?! (?:problem|worries|issues?)\b)|not(?! to worry\b)|nothing|never|\w+n['’]t)\b[^,.?!]{{0,30}}{_SAVED}",
    re.IGNORECASE,
)


def unsafe_claim(text: str, promise_recorded: bool) -> str | None:
    """Why this reply must not be spoken, or None. The prompt forbids both, but a model can slip."""
    if LINK_OR_PAYMENT_ID_RE.search(text):
        return "link or payment id"
    if not promise_recorded:
        for sentence in SENTENCE_SPLIT_RE.split(text):
            if PROMISE_CLAIM_RE.search(sentence) and not NOT_SAVED_RE.search(sentence):
                return "false promise claim"
    return None


def is_abusive(text: str) -> bool:
    return bool(ABUSE_RE.search(text))


def leaks_debt_info(text: str) -> bool:
    return bool(FORBIDDEN_PRE_AUTH.search(text))


def sanitize_pre_auth_reply(text: str, call_ended: bool) -> str:
    """Replace replies containing forbidden pre-authentication debt information."""
    if not leaks_debt_info(text):
        return text
    return SAFE_GOODBYE if call_ended else SAFE_VERIFY_PROMPT


def tidy_reply(text: str, max_sentences: int = 3, max_chars: int = 350) -> str:
    """Drop repeated sentences and cap the length: replies are spoken on a phone call."""
    parts = [p.strip() for p in SENTENCE_SPLIT_RE.split(text.strip()) if p.strip()]
    seen: set[str] = set()
    kept: list[str] = []
    for part in parts:
        key = re.sub(r"[^a-z0-9₹]+", " ", part.lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        kept.append(part)
        if len(kept) == max_sentences:
            break
    out = " ".join(kept)
    if len(out) > max_chars:
        out = out[:max_chars].rsplit(" ", 1)[0]
    return out
