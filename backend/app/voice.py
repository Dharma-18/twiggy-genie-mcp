"""Speech to text for voice ordering.

Whisper gets our dish names as a hint, so "gulab jamun" is not heard as
"glob jam on". The browser shows the text before it is sent to Genie.
"""

import logging
import re
from typing import Annotated

import httpx2
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from .config import GROQ, WHISPER_MODELS, WHISPER_URL
from .db import SessionLocal
from .errors import ServiceError
from .models import Dish, User
from .security import current_user

log = logging.getLogger("genie.voice")
router = APIRouter(prefix="/api")
MAX_BYTES = 2_000_000  # About a minute of speech.
FILE_ENDINGS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav"}
_hint = ""


def hint() -> str:
    """Every dish name once, without sizes like '(Large)'. The menu never changes, so read it once."""
    global _hint
    if not _hint:
        with SessionLocal() as db:
            names = sorted({re.sub(r" \(.*", "", name) for name in db.scalars(select(Dish.name).distinct())})
        _hint = f"A food order in India, to an assistant called Genie. Dishes: {', '.join(names)}."
    return _hint


def spoken_text(result: dict) -> str:
    """Whisper invents words for silence, so drop parts it doubts were speech."""
    return " ".join(s["text"].strip() for s in result.get("segments", []) if s["no_speech_prob"] < 0.6).strip()


@router.post("/transcribe")
async def transcribe(request: Request, user: Annotated[User, Depends(current_user)]):
    """Takes a short recording as the raw request body and returns its text."""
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

    prompt = await run_in_threadpool(hint)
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
                return {"text": spoken_text(response.json())}
            except (httpx2.HTTPError, ValueError, KeyError) as error:
                log.warning("%s failed: %s", model, type(error).__name__)
    raise ServiceError("VOICE_UNAVAILABLE", "Voice is not available right now. Please type your order.", 503)
