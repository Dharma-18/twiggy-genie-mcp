"""Voice input, with a stand-in for the speech service."""

import httpx2

from app import voice

RealClient = httpx2.AsyncClient  # Kept, because the tests replace it.
SPEECH = {"segments": [{"text": " Two gulab jamun.", "no_speech_prob": 0.01}, {"text": " Thank you.", "no_speech_prob": 0.9}]}


def use_service(monkeypatch, *statuses):
    seen = []

    def answer(request):
        seen.append(request.content.decode("latin-1"))
        return httpx2.Response(statuses[len(seen) - 1], json=SPEECH)

    monkeypatch.setitem(voice.GROQ, "key", "test")
    monkeypatch.setattr(voice.httpx2, "AsyncClient", lambda **k: RealClient(transport=httpx2.MockTransport(answer), **k))
    return seen


def send(user, body=b"sound", kind="audio/webm;codecs=opus", headers=None):
    return user.client.post("/api/transcribe", content=body, headers=(user.headers if headers is None else headers) | {"Content-Type": kind})


def test_speech_becomes_text_and_silence_is_dropped(agent, monkeypatch):
    seen = use_service(monkeypatch, 200)
    assert send(agent(city="Chennai")).json() == {"text": "Two gulab jamun.", "other": ""}
    assert "Idli Sambar" in seen[0] and "place the order" in seen[0] and "(Large)" not in seen[0] and "speech.webm" in seen[0]


def test_second_model_is_tried(agent, monkeypatch):
    use_service(monkeypatch, 429, 200)
    assert send(agent()).status_code == 200
    use_service(monkeypatch, 429, 500)
    assert send(agent()).json()["error"]["code"] == "VOICE_UNAVAILABLE"


def test_bad_recordings_and_strangers_are_refused(agent, monkeypatch):
    seen, user = use_service(monkeypatch), agent()
    assert send(user, kind="text/plain").status_code == 415
    assert send(user, body=b"").status_code == 422
    assert send(user, body=b"x" * (voice.MAX_BYTES + 1)).status_code == 413
    assert send(user, headers={}).status_code == 401
    assert not seen


def test_the_more_sensible_reading_wins(agent):
    """Real mishearings from a test with an Indian accent."""
    for whisper, browser in [
        ("For me, nearby hot dogs.", "for me nearby hotels"),
        ("Also, I added two Cots and Tarsal Daudas.", "also add to cart masala dosa"),
        ("Suni Sun Viva Rizes", "yes yes place the order"),
    ]:
        assert voice.best_reading(whisper, browser, "Chennai") == (browser, whisper)
    assert voice.best_reading("Two gulab jamun.", "to glob jam on", "Chennai") == ("Two gulab jamun.", "to glob jam on")
    assert voice.best_reading("Yes.", "yes", "Chennai") == ("Yes.", "")
    assert voice.best_reading("Yes.", "", "Chennai") == ("Yes.", "")
