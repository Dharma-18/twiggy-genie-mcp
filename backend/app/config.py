"""Settings and business rules, in one place."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DATASET_DIR = ROOT / "dataset"
IS_PRODUCTION = os.getenv("APP_ENV", "development") == "production"

DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{(ROOT / 'twiggy.db').as_posix()}"
# Neon and Render hand out postgres:// URLs; SQLAlchemy needs the driver name.
for prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(prefix):]

JWT_SECRET = os.getenv("JWT_SECRET") or ""
if not JWT_SECRET:
    if IS_PRODUCTION:
        raise RuntimeError("JWT_SECRET must be set in production")
    JWT_SECRET = "local-development-secret-not-for-production"
TOKEN_DAYS = 45  # Test tokens must outlive the judging window.

# Ordering rules
CONFIRMATION_MINUTES = 10
HIGH_VALUE_LIMIT = 2000  # Rupees. Above this we ask the user a second time.
MAX_QUANTITY = 50

# Delivery model: straight-line distance x road factor, at city traffic speed.
ROAD_FACTOR = 1.3
TRAVEL_KMPH = 25

# Order simulator: seconds after placing at which each status starts.
# Compressed so a whole delivery can be watched in four minutes.
ORDER_TIMELINE = [
    ("PLACED", 0),
    ("ACCEPTED", 30),
    ("PREPARING", 90),
    ("OUT_FOR_DELIVERY", 150),
    ("DELIVERED", 240),
]
CANCELLABLE = {"PLACED", "ACCEPTED"}

# Genie's language models, tried in order. Free limits are per model and per
# minute, so a second model from the same company is a useful backup too.
GEMINI = {
    "name": "gemini", "key": os.getenv("GEMINI_API_KEY", ""),
    "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
}
GROQ = {
    "name": "groq", "key": os.getenv("GROQ_API_KEY", ""),
    "url": "https://api.groq.com/openai/v1/chat/completions",
}
LLM_PROVIDERS = [
    GEMINI | {"model": os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"},
    GEMINI | {"model": "gemini-3.1-flash-lite"},
    GROQ | {"model": os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"},
    GROQ | {"model": "qwen/qwen3.8-27b"},
]

# Speech to text, also tried in order.
WHISPER_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
WHISPER_MODELS = ["whisper-large-v3", "whisper-large-v3-turbo"]

# City centre, used as the user's location until they set a more exact one.
CITIES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
# First two digits of each city's PIN codes, to catch an address in the wrong city.
PIN_PREFIXES = {"Bengaluru": "56", "Mumbai": "40", "Delhi": "11", "Hyderabad": "50", "Chennai": "60", "Pune": "41"}
# For test users and the demo login. Each is close to the centre above.
SAMPLE_ADDRESSES = {
    "Bengaluru": "Flat 302, Residency Road, Bengaluru 560025",
    "Mumbai": "Flat 1204, LBS Marg, Kurla West, Mumbai 400070",
    "Delhi": "Flat 12, Barakhamba Road, Connaught Place, Delhi 110001",
    "Hyderabad": "Flat 405, Abids Road, Hyderabad 500001",
    "Chennai": "Flat 7, Poonamallee High Road, Periyamet, Chennai 600003",
    "Pune": "Flat 210, Laxmi Road, Narayan Peth, Pune 411030",
}
CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "madras": "Chennai",
    "poona": "Pune",
}
