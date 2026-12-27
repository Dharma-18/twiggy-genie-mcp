"""What Genie reads from the user's words with plain code, not a model.

These decide money and safety, so they have to be predictable and testable.
"""

import re

from .guardrails import ALLERGEN_ALIASES, normalize_allergens

# ---------- Did they say yes? ----------

YES_WORDS = {
    "yes", "yess", "yeah", "yea", "yep", "yup", "ya", "ok", "okay", "sure", "confirm", "confirmed", "place", "proceed", "book",
    "haan", "han", "haa", "ha", "हाँ", "हां",  # Hindi
    "aama", "aamaa", "seri", "sari",  # Tamil
}
# Words that may surround a yes without changing its meaning.
POLITE_WORDS = {
    "please", "pls", "it", "the", "order", "now", "go", "ahead", "do", "that", "thanks", "thank", "you", "ji", "kar", "karo", "kardo", "hai",
    "theek", "thik", "this", "my", "for", "me", "us", "i", "want", "to", "all", "thats", "s", "is", "can", "and", "sir", "genie", "hey",
    "fine", "good", "great", "right", "alright", "correct", "same", "so", "then", "just", "final",
}
PLACE_ORDER = re.compile(r"\b(?:place|confirm|proceed|book)\b")
SAYS_NO = re.compile(r"\b(?:no|not|nope|don'?t|nahi|nahin|cancel|wait|stop|remove|change|instead|venda|vendam)\b")


def is_clear_yes(message: str) -> bool:
    """True only if the whole message agrees. 'Yes but make it two' is not a yes."""
    found = re.findall(r"[^\W\d_]+[\u0900-\u097F]*", message.lower())
    has_other_marks = bool(re.search(r"[\d?]", message))
    return bool(found) and not has_other_marks and any(w in YES_WORDS for w in found) and all(w in YES_WORDS | POLITE_WORDS for w in found)


def asks_to_place(message: str) -> bool:
    """'Okay, place the order' names the cart itself, so it is clear even if something was said in between."""
    return is_clear_yes(message) and bool(PLACE_ORDER.search(message.lower()))


def questions_in(reply: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", reply.lower()) if s.endswith("?")]


def asks_nothing_new(reply: str) -> bool:
    """No question, or only "could you say that again?", which a yes does not answer."""
    return all(re.search(r"\b(?:again|repeat|rephrase)\b", q) and "add" not in q for q in questions_in(reply))


def offers_to_place(reply: str) -> bool:
    """True if the only question in Genie's reply is whether to place the order, so a yes can only mean that."""
    questions = questions_in(reply)
    return len(questions) == 1 and bool(PLACE_ORDER.search(questions[0])) and not re.search(r"\b(?:or|add|remove|change|instead)\b", questions[0])


def leaves_preview_open(message: str) -> bool:
    """A side question or unclear speech, rather than a no or a 'yes, but...'."""
    text = message.lower().replace("’", "'")
    return not SAYS_NO.search(text) and not YES_WORDS.intersection(re.findall(r"\w+", text))


# ---------- Is there anything to search for? ----------

VAGUE_WORDS = {
    "a", "an", "any", "anything", "am", "delicious", "dish", "eat", "food", "for", "get", "give", "good", "great", "hungry", "i", "im",
    "hey", "genie", "just", "let", "lets", "like", "m", "me", "meal", "nice", "of", "order", "please", "s", "some", "something", "surprise", "tasty", "to", "us", "want", "yummy",
    "breakfast", "brunch", "lunch", "dinner", "snack", "snacks", "supper",  # A time of day, not a taste.
    "kuch", "accha", "acha", "khana", "chahiye", "mujhe", "bhook", "lagi", "hai",  # Hindi
}


def is_vague(message: str) -> bool:
    """True if every word is filler, like 'something nice', so a search would only be a guess."""
    found = re.findall(r"\w+", message.lower())
    return bool(found) and all(w in VAGUE_WORDS for w in found)


# ---------- Which language? ----------

HINDI_WORDS = {
    "kuch", "kya", "mujhe", "chahiye", "khana", "hai", "hain", "nahi", "nahin", "aur", "ke", "ka", "ki", "andar", "karo", "kardo",
    "haan", "mera", "mere", "wala", "wali", "accha", "acha", "bhai", "yaar", "do", "dedo", "mangwao", "bhook", "teekha", "meetha", "kam",
}


def reply_language(message: str) -> str:
    """Small models drift into Hinglish because the food is Indian, so code decides."""
    found = re.findall(r"[a-z]+", message.lower())
    if re.search(r"[\u0900-\u097F]", message):
        return "Hindi"
    # Two words, because some, like "do", are English too.
    return "Hinglish (Hindi in Latin letters)" if len(HINDI_WORDS.intersection(found)) >= 2 else "English"


# ---------- Which limits did they state? ----------

# "no paneer" is about taste, so it must not hide every dairy dish.
STATED_ALLERGENS = "|".join(
    sorted((w.replace("_", "[ -]?") for w in ALLERGEN_ALIASES if w not in ("paneer", "cheese")), key=len, reverse=True)
)
AVOID = re.compile(rf"\b(?:no|without|avoid|allergic to|allergy to|skip)\s+(?:any\s+)?((?:(?:{STATED_ALLERGENS})s?(?:\s*,\s*|\s+(?:and|or|&)\s+|\s*/\s*)?(?:no\s+)?)+)")
FREE = re.compile(rf"\b({STATED_ALLERGENS})s?[ -](?:free|allergy)\b")
WORD = re.compile(rf"\b({STATED_ALLERGENS})s?\b")
DIET = re.compile(r"\b(?:i am|i'm|im|i’m|we are|we're)\s+(?:a\s+)?(?:pure\s+|strictly\s+|strict\s+)?(vegetarian|veg|jain|eggetarian)\b")
MAX_TOTAL = re.compile(r"\b(?:under|below|less than|within|max|maximum|up ?to|budget(?: is| of)?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})\b(?!\s*(?:min|km|%))")

MAX_MINUTES = re.compile(r"\b(?:in|within|under|less than|max|maximum)\s+(\d{2,3})\s*(?:min|mins|minutes)\b")


def stated_limits(message: str, previous: dict) -> dict:
    """Add this message's limits to earlier ones. Allergens only ever accumulate."""
    text = message.lower().replace(",000", "000")
    avoid = set(previous.get("avoid", []))
    if "not allergic" not in text:
        phrases = " ".join(AVOID.findall(text) + FREE.findall(text))
        avoid |= set(normalize_allergens(WORD.findall(phrases)))
    diet = DIET.search(text)
    max_total = MAX_TOTAL.search(text)
    max_minutes = MAX_MINUTES.search(text)
    return {
        "avoid": sorted(avoid),
        "diet": {"vegetarian": "veg"}.get(diet[1], diet[1]) if diet else previous.get("diet"),
        "max_total": int(max_total[1]) if max_total else previous.get("max_total"),
        "max_minutes": int(max_minutes[1]) if max_minutes else previous.get("max_minutes"),
    }
