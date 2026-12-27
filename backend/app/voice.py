"""Speech to text for voice ordering.

Whisper gets our dish names as a hint, so "gulab jamun" is not heard as
"glob jam on". The browser shows the text before it is sent to Genie.
"""

import logging
import re
from typing import Annotated

import httpx2
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from . import catalog
from .config import GROQ, WHISPER_MODELS, WHISPER_URL
from .db import SessionLocal
from .errors import ServiceError
from .models import Dish, Restaurant, User
from .security import current_user
from .understand import POLITE_WORDS, VAGUE_WORDS, YES_WORDS

log = logging.getLogger("genie.voice")
router = APIRouter(prefix="/api")
MAX_BYTES = 2_000_000  # About a minute of speech.
FILE_ENDINGS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav"}
# What people say around the dish names. Whisper keeps the end of a long hint, so this goes last.
PHRASES = "Add to cart, two masala dosas. List nearby hotels and restaurants. Any offers? That's all. Yes. Okay, place the order."
COMMANDS = catalog.words(PHRASES) | catalog.words(
    "also remove cancel track where what how much is are there available show menu more less spicy mild under rupees minutes one two three four "
    "five six ten discount coupon veg vegetarian chicken rice fish egg without no budget cheap best suggest favourite in from at of with near me"
)
_menu: dict[str, list[str]] = {}  # City -> dish names. The menu never changes, so each is read once.


def dish_names(city: str) -> list[str]:
    if city not in _menu:
        with SessionLocal() as db:
            found = db.scalars(select(Dish.name).join(Restaurant).where(Restaurant.city == city).distinct())
            _menu[city] = sorted({re.sub(r" \(.*", "", name) for name in found})
    return _menu[city]


def sense(text: str, city: str) -> float:
    """How much of the text is words people use to order food here, from 0 to 1."""
    known = COMMANDS | YES_WORDS | POLITE_WORDS | VAGUE_WORDS | catalog.words(" ".join(dish_names(city)))
    found = catalog.words(text)
    return sum(w in known or w.isdigit() for w in found) / len(found) if found else 0


def best_reading(whisper: str, browser: str, city: str) -> tuple[str, str]:
    """The reading that sounds more like a food order, and the other one if it differs."""
    first, second = (browser, whisper) if sense(browser, city) > sense(whisper, city) else (whisper, browser)
    return first, second if catalog.words(second) != catalog.words(first) else ""


def spoken_text(result: dict) -> str:
    """Whisper invents words for silence, so drop parts it doubts were speech."""
    return " ".join(s["text"].strip() for s in result.get("segments", []) if s["no_speech_prob"] < 0.6).strip()


@router.post("/transcribe")
async def transcribe(request: Request, user: Annotated[User, Depends(current_user)], browser: Annotated[str, Query(max_length=1000)] = ""):
    """Takes a short recording as the raw request body and returns its text.

    `browser` is what the browser's own recogniser heard. Accents trip up the two
    in different places, so the more sensible reading wins and Genie sees both.
    """
    kind = request.headers.get("content-type", "").split(";")[0]
    if kind not in FILE_ENDINGS:
        raise ServiceError("BAD_AUDIO", "Send a webm, mp4, ogg or wav recording.", 415)
    audio = b""
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > MAX_BYTES:
            raise ServiceError("BAD_AUDIO", "That recording is too long. Please keep it under a minute.", 413)
    if not audio:
        raise ServiceError("BAD_AUDIO", "The recording is empty.", 422)

    names = await run_in_threadpool(dish_names, user.city)
    prompt = f"A food order in India, to an assistant called Genie. Dishes: {', '.join(names)}. {PHRASES}"
    async with httpx2.AsyncClient(timeout=20) as http:
        for model in WHISPER_MODELS if GROQ["key"] else []:
            try:
                response = await http.post(
                    WHISPER_URL, headers={"Authorization": f"Bearer {GROQ['key']}"},
                    files={"file": (f"speech.{FILE_ENDINGS[kind]}", audio, kind)},
                    # "en" keeps Hindi speech in Latin letters, which the user can check at a glance.
                    data={"model": model, "language": "en", "prompt": prompt, "temperature": "0", "response_format": "verbose_json"},
                )
                response.raise_for_status()
                text, other = best_reading(spoken_text(response.json()), browser.strip(), user.city)
                return {"text": text, "other": other}
            except (httpx2.HTTPError, ValueError, KeyError) as error:
                log.warning("%s failed: %s", model, type(error).__name__)
    raise ServiceError("VOICE_UNAVAILABLE", "Voice is not available right now. Please type your order.", 503)
