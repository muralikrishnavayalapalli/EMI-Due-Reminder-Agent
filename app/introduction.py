"""Who is calling, and why. These answers are fixed text: a model once invented a "security check".

Before the identity check the agent may name the company and say that the call is about the
account. It may not mention a loan, a payment or an amount, because somebody else can be listening.
"""
import re

from app import config
from app.guardrails import leaks_debt_info
from app.models import CallSession
from app.state_machine import State

WHO_OR_WHY_RE = re.compile(
    r"\bwho(?:['’]s| is| are| the hell| on earth)\b[^.?!]{0,20}\b(?:this|you|calling|speaking|there)\b"
    r"|\bintroduce (?:yourself|properly)\b"
    r"|\b(?:which|what) (?:company|bank|organi[sz]ation|firm)\b|\bwhere are you calling from\b"
    r"|\bwhy\b[^.?!]{0,25}\b(?:call|calling|called)\b"
    r"|\b(?:what|which)\b[^.?!]{0,15}\b(?:purpose|reason)\b|\b(?:purpose|reason) (?:of|for)\b[^.?!]{0,15}\bcall"
    r"|\bwhat(?:['’]s| is| was)?\b[^.?!]{0,12}\bcall(?:ing)?\b[^.?!]{0,8}\b(?:about|for|regarding)\b"
    r"|\bwhat do you want\b",
    re.IGNORECASE,
)
DOUBT_RE = re.compile(
    r"\b(?:scam\w*|spam\w*|fraud\w*|phishing|fake|cyber ?crime)\b|\btrust (?:you|this)\b"
    r"|\bwhy\b[^.?!]{0,30}\b(?:pan|identity|details|information|birth|digits|verify|share|give you|tell you)\b",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"\b(?:where|how)\b[^.?!]{0,15}\b(?:get|got|have|find|found)\b[^.?!]{0,10}\bnumber\b", re.IGNORECASE)
CONFIRMS_NAME_RE = re.compile(r"\b(?:yes|yeah|yep|speaking|this is he|this is she|that['’]?s me)\b", re.IGNORECASE)
DECLINES_RE = re.compile(
    r"\b(?:won['’]?t|will not|not going to|do not want to|don['’]?t want to|refuse to)\s+"
    r"(?:share|give|tell|provide|disclose|say)\b"
    r"|\bnot interested\b"
    r"|(?<!don't )(?<!don’t )(?<!do not )\b(?:end|cut|disconnect) (?:the|this) call\b",
    re.IGNORECASE,
)
# The model may only say why it calls in the words of the prompt.
WRONG_PURPOSE_RE = re.compile(
    r"\bsecurity (?:check|verification|call|purposes?)\b|\bcalling (?:to verify|for (?:a )?(?:security|verification))\b"
    r"|\b(?:police|reserve bank|rbi|government)\b",
    re.IGNORECASE,
)

ASK_CODE = "the last four digits of your PAN or your year of birth"
DECLINED_REPLY = (
    f"That's fine, you don't have to share anything. Please contact {config.COMPANY_NAME} through its "
    "official app or website when it suits you. Thank you for your time, and take care."
)


def check_company_name(name: str) -> None:
    """The name is spoken to strangers too, so it must not reveal a debt."""
    if not name or leaks_debt_info(name):
        raise ValueError("COMPANY_NAME must not be empty or contain words like loan, EMI or payment.")


check_company_name(config.COMPANY_NAME)


def opening_line(full_name: str) -> str:
    return (
        f"Hello, this is {config.AGENT_NAME}, an automated assistant from {config.COMPANY_NAME}. "
        f"Am I speaking with {full_name}?"
    )


def asks_who_or_why(text: str) -> bool:
    return any(pattern.search(text) for pattern in (WHO_OR_WHY_RE, DOUBT_RE, NUMBER_RE))


def declines_check(text: str) -> bool:
    return bool(DECLINES_RE.search(text))


def introduction(s: CallSession, text: str, earlier: int) -> str | None:
    """The answer to "who are you?". It changes each time. None means: stop asking and end the call."""
    name_is_open = s.state == State.GREETING.value and not CONFIRMS_NAME_RE.search(text)
    request = f"Am I speaking with {s.customer.full_name}?" if name_is_open else f"Please tell me {ASK_CODE}."
    if earlier >= 3:
        return None
    if NUMBER_RE.search(text):
        return (
            f"I'm sorry, I don't have that information, but {config.COMPANY_NAME} can tell you through its "
            f"official app or website. This call is about your account with us. {request}"
        )
    if earlier == 2:
        return (
            f"I understand, and you don't have to share anything on this call. You can always contact "
            f"{config.COMPANY_NAME} through its official app or website instead. "
            f"To continue now, tell me {ASK_CODE}, or just say \"end the call\"."
        )
    if earlier == 1 or DOUBT_RE.search(text):
        return (
            f"I'm {config.AGENT_NAME} from {config.COMPANY_NAME}, and it's right to be careful. "
            "I will never ask for an OTP, a PIN or a password, and you can also hang up and check this "
            "call in our official app. "
            f"{request if name_is_open else 'To go on, please tell me ' + ASK_CODE + '.'}"
        )
    return (
        f"I'm {config.AGENT_NAME}, an automated assistant from {config.COMPANY_NAME}, and I'm calling "
        f"about your account with us. I can share the details only after I know that it's you. {request}"
    )
