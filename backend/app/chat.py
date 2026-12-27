"""Streaming endpoints for the web app: Genie's chat and live order status."""

import asyncio
import json
from collections.abc import AsyncIterator

from anyio import to_thread
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import orders, welcome
from .agent import Turn
from .db import SessionLocal
from .errors import ServiceError
from .models import Conversation, User
from .security import user_id_from_header

router = APIRouter(prefix="/api")
busy: set[str] = set()  # One message at a time per user.


def streaming_user_id(request: Request) -> str:
    """Like current_user, but returns the database connection before a long stream starts."""
    user_id = user_id_from_header(request.headers.get("authorization"))
    with SessionLocal() as db:
        if not user_id or db.get(User, user_id) is None:
            raise ServiceError("UNAUTHORIZED", "Log in or send a valid Bearer token.", 401)
    return user_id


def event_stream(events: AsyncIterator[dict]) -> StreamingResponse:
    async def lines():
        async for event in events:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    spoken: bool = Field(default=False, description="The user is talking aloud, so answer like a waiter")
    heard_as: str = Field(default="", max_length=1000, description="A second reading of the same speech")


class ChatMessage(BaseModel):
    role: str
    content: str


@router.post("/chat")
async def chat(body: ChatIn, request: Request, user_id: str = Depends(streaming_user_id)):
    if user_id in busy:
        raise ServiceError("BUSY", "Genie is still answering your last message.", 409)
    token = request.headers["authorization"].split(" ", 1)[1].strip()

    async def events():
        busy.add(user_id)
        try:
            async for event in Turn(request.app, token, user_id, body.message, body.spoken, body.heard_as).run():
                yield event
        finally:
            busy.discard(user_id)

    return event_stream(events())


@router.post("/chat/welcome")
def welcome_user(user_id: str = Depends(streaming_user_id)):
    """Genie speaks first. Saved in the chat, so a "yes" to the greeting makes sense."""
    if user_id in busy:
        raise ServiceError("BUSY", "Genie is still answering your last message.", 409)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        hello = welcome.greeting(db, user)
        conversation = db.get(Conversation, user_id) or Conversation(user_id=user_id, messages=[], limits={}, last_options="")
        messages = conversation.messages
        if messages and messages[-1]["content"].startswith("Good ") and messages[-1]["role"] == "assistant":
            messages = messages[:-1]  # Greeted before, but nothing was said since.
        conversation.messages = [*messages, {"role": "assistant", "content": hello["text"]}]
        conversation.limits = conversation.limits | {"open_preview": None}
        conversation.pending_confirmation_id = None  # A yes now answers the greeting, not an old preview.
        db.add(conversation)
        db.commit()
    return hello


@router.get("/chat", response_model=list[ChatMessage])
def chat_history(user_id: str = Depends(streaming_user_id)):
    with SessionLocal() as db:
        conversation = db.get(Conversation, user_id)
        return conversation.messages if conversation else []


@router.delete("/chat", status_code=204)
def new_chat(user_id: str = Depends(streaming_user_id)):
    with SessionLocal() as db:
        if conversation := db.get(Conversation, user_id):
            db.delete(conversation)
            db.commit()


@router.get("/orders/{order_id}/events")
async def order_events(order_id: str, user_id: str = Depends(streaming_user_id)):
    """Pushes each status as it happens. Sleeps in between instead of polling the database."""

    def load():
        with SessionLocal() as db:
            return orders.track(db, user_id, order_id)

    first = await to_thread.run_sync(load)  # Raises 404 before the stream starts.

    async def events():
        order = first
        while True:
            yield {"type": "order", "order": order.model_dump(mode="json")}
            wait = orders.seconds_to_next_status(order)
            if wait is None:
                return
            await asyncio.sleep(wait + 0.1)
            order = await to_thread.run_sync(load)

    return event_stream(events())
