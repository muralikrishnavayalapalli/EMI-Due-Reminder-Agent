import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./maya.db")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "dev-key")
STT_MODEL = os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo")
STT_LANGUAGE = os.getenv("GROQ_STT_LANGUAGE", "en")
STT_NO_SPEECH_MAX = 0.6   # drop segments the model thinks are not speech

# Comma-separated browser origins allowed to call this API.
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "https://emi-due-reminder-agent.pages.dev",
    ).split(",")
    if origin.strip()
]

# Who is calling. Both are spoken before the identity check, so the company must not
# reveal a debt. "Demo Finance" is invented.
AGENT_NAME = os.getenv("AGENT_NAME", "Asha").strip() or "Asha"
COMPANY_NAME = os.getenv("COMPANY_NAME", "Demo Finance").strip()

# A customer may place the conversation on hold once while finding verification details.
HOLD_SECONDS = max(1, int(os.getenv("HOLD_SECONDS", "120")))
MAX_HOLDS = max(0, int(os.getenv("MAX_HOLDS", "1")))

MAX_VERIFY_ATTEMPTS = 2  # in one call
# Failed identity checks of one customer, added up over all calls.
LOCKOUT_FAILURES = max(1, int(os.getenv("LOCKOUT_FAILURES", "6")))
LOCKOUT_HOURS = max(1, int(os.getenv("LOCKOUT_HOURS", "24")))
MAX_WAIVER_PERCENT = 10
MAX_PTP_DAYS_AHEAD = 30
MAX_TOOL_ROUNDS = 4
