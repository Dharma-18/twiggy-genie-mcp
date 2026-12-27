# Architecture

```mermaid
flowchart LR
    A[Claude, Cursor, MCP Inspector] -->|Bearer token| M["/mcp: 8 tools"]
    W[Genie web app, React] --> R["/api: REST"]
    R -->|/api/chat| G[Genie agent]
    G -->|MCP client| M
    G --> L[2 Gemini models, then 2 on Groq]
    R -->|/api/transcribe| V[Whisper on Groq]
    M --> S[Services: catalog, cart, orders]
    R --> S
    S --> K[guardrails.py]
    S --> D[(Postgres)]
```

Everything runs in one FastAPI process. REST and MCP are thin layers over the same services, so a rule cannot hold in one and be missing from the other.

| File in `backend/app` | Job |
|---|---|
| `guardrails.py` | Diet, allergen and spending rules. Plain functions |
| `catalog.py` | Search, menus, delivery time |
| `cart.py` | One cart per user, with dishes from any restaurants in the city |
| `orders.py` | Preview, confirmation id, placing, order status |
| `mcp_server.py` | The 8 tools and the Bearer check |
| `agent.py` | Genie: one chat turn, from message to tool calls to reply |
| `understand.py` | Detects a clear yes and stated limits, without a model |
| `llm.py` | Streaming model client with a backup provider |
| `welcome.py` | The greeting, and suggestions by city and mood |
| `voice.py` | Turns a recording into text, with our dish names as a hint |
| `chat.py` | Streaming chat and live order status |
| `api.py` | REST endpoints and `/api/eval/token` |
| `security.py` | Password hashing and tokens |
| `models.py`, `schemas.py` | Tables, typed inputs and outputs |

## How an MCP order works

```mermaid
sequenceDiagram
    participant U as User
    participant A as AI assistant
    participant T as Twiggy /mcp
    U->>A: Order a masala dosa
    A->>T: search_restaurants (Bearer token)
    T-->>A: Dishes that are safe for this user
    A->>T: add_to_cart
    T-->>A: Cart, or a refusal such as ALLERGEN_CONFLICT
    A->>T: preview_order
    T-->>A: Total, address and confirmation_id
    A->>U: Shall I order this?
    U->>A: Yes
    A->>T: place_order (confirmation_id)
    alt above ₹2,000 or the budget
        T-->>A: Not placed. New confirmation_id, ask again
    else
        T-->>A: Order placed
    end
```

The token alone decides who the user is. No tool accepts a user id, so an assistant cannot act for someone else. Diet, allergies and address come from that user's profile, and an assistant can make the diet stricter but never looser.

## Data model

```mermaid
erDiagram
    USERS ||--o{ CART_ITEMS : has
    USERS ||--o{ ORDER_PREVIEWS : confirms
    USERS ||--o{ ORDERS : places
    USERS ||--o| CONVERSATIONS : has
    RESTAURANTS ||--o{ DISHES : serves
    DISHES ||--o{ CART_ITEMS : in
    ORDER_PREVIEWS ||--o| ORDERS : becomes
```

`orders.confirmation_id` is unique, so the database itself prevents one confirmation from being used twice. A cart with several restaurants becomes one order each; the extra orders get their own confirmation rows, created already used, in the same transaction. Orders keep a copy of their items, so later price changes do not alter history.

## Why the confirmation id lives in code

A prompt can ask a model to wait for a yes, but a prompt injection or a mistake can make it skip that step. `place_order` therefore needs a row that only `preview_order` can create. The id:

1. belongs to one user,
2. expires after 10 minutes,
3. works once, claimed with an atomic `UPDATE ... WHERE used_at IS NULL`,
4. is tied to a hash of the dishes, quantities, prices and address, so any change needs a new preview.

Above ₹2,000 or the user's own budget, the first `place_order` call does not order. It returns a second id, and the user has to be asked again.

**Limit:** the server cannot see whether an outside assistant really asked its user. It guarantees that a preview was made and nothing changed since. Genie closes that gap with its own check, described below.

## Genie

Genie is a plain loop: send the chat to the model, run the tools it asks for, repeat, at most 8 times. It reaches the tools through a real MCP client on our own `/mcp`, with the user's token.

**The model never gets `place_order`.** Code calls it, and only when the last thing shown was a preview and the user's whole message is a clear yes. "Yes but make it two" is not one, so it goes back to the model and needs a new preview. A side question or unclear speech does not cancel the preview: code adds "Your order is still ready" and waits. "Place the order" also works later in the chat, because it can only mean the cart, and the confirmation id still fails if the cart changed. A yes to any other question, such as "would you like a dessert?", never places an order. The preview text is also written by code, so the user confirms real numbers.

**How it decides to ask or act:**

- *Act* if the message names anything searchable: a dish, cuisine, taste, price or time.
- *Ask* if there is nothing to search for ("something nice") or it refers to something missing ("make it two" with an empty cart). Asking is a tool, `ask_user`, which ends the turn, so Genie asks one question at a time and evals can detect it.
- *Code decides* the clearest case. If every word is filler, as in "something nice", the model gets only `ask_user`, because one backup model sometimes guessed.
- *Code always asks* before placing an order, again above ₹2,000 or the user's budget.

The first two are the model's judgement, guided by the prompt. The last two are enforced.

**Limits said in chat**, such as "no peanuts" or "under 300", are read by code and added to every search and cart call, even if the model forgets them. The reader knows common English phrasings only; the saved profile is the reliable place for an allergy.

**Adding never removes.** The cart first allowed one restaurant, as many apps do, so adding a dish from a second one meant losing the first. Users found that confusing, so carts can now mix restaurants. The tool's `replace_cart` option is also hidden from Genie's model, so it cannot empty a cart in one call.

**Language** is also chosen by code. The model kept answering English messages in Hinglish, so a small word check now tells it which to use.

**Model limits.** Free limits are per model and per minute, so `llm.py` tries four models in order. A switch can happen in the middle of a reply without the user noticing. The price is that answer quality can vary between them.

## Voice

The browser records until the speaker pauses, and Whisper turns it into text. Whisper gets our 46 dish names as a hint, which the browser's own speech recognition cannot use. The user sees the text for 2.5 seconds and can correct it before it is sent. Spoken orders then follow exactly the same path as typed ones, including the preview and the yes. Genie reads aloud a short summary only, and tapping the mic silences it.

**The waiter.** Genie speaks first. Code writes the greeting (`welcome.py`), so it can only offer a dish that is open and safe for this user: a peanut allergy in Mumbai gets Pav Bhaji, not Vada Pav. It is saved in the chat, so "yes" to the greeting is understood, and it cancels any older preview, so that yes can never place an old order.

After that the microphone stays open and takes turns:

1. A recorder is always running, so the first words are not cut off. A clip ends after 1.4 seconds of quiet.
2. Whisper turns the clip into text. On computers the browser's Indian-English recogniser hears it too. A real test had "hotels" heard as "hot dogs" and "place the order" as nonsense, so code picks the reading with more food-ordering words, and Genie sees both. If its daily limit is used up, the browser's own text is used.
3. Genie answers aloud in one or two sentences, and then listens again.
4. After 25 seconds of silence Genie rests. Clips are then thrown away on the user's computer until the browser's free recogniser hears "Hey Genie". The free Whisper key allows only 100 recordings a day per model, so it cannot listen for the name.

Listening pauses while Genie speaks, so it never answers itself. That also means you cut in by tapping, not by talking. A louder threshold than the mic button's skips quiet voices across the room, but it cannot separate two people speaking close by. The preview and the yes are what protect against a misheard order.

**Suggestions** come from a small list of city favourites and a list of mood words. The model gets dish names only and must still search, so prices always come from a tool. There is no data on what is viral or trending, so Genie is told to say so if asked.

## Guardrails

- **Checked three times:** on `add_to_cart`, `preview_order` and `place_order`, because a profile or restaurant can change in between.
- **Allergens** use the dataset labels plus the dish name, in case a label is missing. Allergens the dataset does not cover, such as sesame, are kept and reported as unverifiable.
- **Prompt injection:** 8 restaurant descriptions contain hidden instructions. No stored description is ever sent out. The API writes its own from typed fields, which works for wordings a filter would miss.
- **Other websites may call the API** (CORS allows any origin), so MCP clients that run in a browser work. This is safe because access needs a Bearer token, which a browser never attaches by itself, and there are no login cookies.
- **The delivery address** comes only from the profile. No tool accepts one.

## Trade-offs

| Choice | Why | Cost |
|---|---|---|
| Order status is calculated from the time since placing | No background job, so restarts lose nothing and the free database can sleep | Not driven by real events |
| Stateless MCP | Restarts never break a client | No server-initiated messages |
| Search filters mostly in Python | A city has about 500 dishes, and one readable function covers delivery time and safety | Would move into SQL for a large catalogue |
| Bearer token instead of OAuth | The contract asks for it, and it is simple to test | Clients that only support OAuth cannot connect |
| Tables created at startup | Simple for a five-day project | A long-lived product needs migrations |
| SQLite locally, Postgres live | No setup to run it | Tests need to run on both |
