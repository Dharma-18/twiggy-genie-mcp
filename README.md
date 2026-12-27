# Twiggy Genie

Order food from any AI assistant over MCP. Twiggy is a food delivery backend in 6 Indian cities, with an MCP server that enforces diet, allergy and spending rules in code.

**Live link:** https://twiggy-genie-9bgp.onrender.com

## Feature status

| Item | Status |
|---|---|
| M1 Auth and profile | Done |
| M2 Commerce API | Done |
| M3 MCP server, 8 tools | Done |
| M4 Genie agent | Done |
| M5 Guardrails in code | Done |
| M6 Evals | Done, see [Evals](#evals) |
| G1 Streaming with a tool trace | Done |
| G2 Memory of past orders | Done: "my usual" and a Reorder button |
| G3 Live order tracking in the chat | Done, over server-sent events |
| Bonus: Hinglish | Done |
| Bonus: voice in and out | Done. Tested in a browser with a recorded voice as the microphone |
| Genie as a spoken waiter | Done: greets you, suggests, takes the order, asks for a yes and announces its progress. Tested in a browser with recorded speech |
| Suggestions by city and mood | Done, always dishes that are open and safe for the user |
| Guide for new users | Done: five steps with Next and Skip, reopened with Help |
| Bonus: suggestions by time of day | Done |
| Bonus: group orders | Not built |

## Try it

Open the web app and choose **Try it without an account**. That logs you in as a vegetarian in Bengaluru with a peanut allergy. Or sign up with any email; none are sent. Sign up asks only for a name, email, password, city, diet and allergies. The address is asked at the first order, and a budget can be set in the profile.

**Genie greets you** and asks what you would like. Choose **Talk to Genie** to order by voice from start to finish, like with a waiter, or **I'll order myself** to browse, tap and type. You can switch at any time, and your choice is remembered. After a long silence Genie rests; say "Hey Genie" on a computer, or tap it.

**Food** lists the open restaurants in your city, showing only dishes that fit your diet and allergies. **Chat** takes typed orders, and the mic there is for saying just one thing. You always see what was heard and can correct it.

### Test logins

| How | Details |
|---|---|
| Email and password | `demo@twiggy.example` / `twiggy-demo-2026`. Vegetarian, peanut allergy, ₹500 budget, Bengaluru |
| One click | **Try it without an account** creates a fresh user with the same profile |
| MCP or API | A token for any profile, see below |

The email account is public, so its cart and orders are shared by everyone who uses it.

## Get a test token

```bash
curl -X POST https://twiggy-genie-9bgp.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

This creates a fresh user and returns `{"token": "..."}`. The token works for 45 days on both `/mcp` and the REST API.

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`
- `city`: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune
- `allergens`: dataset labels (`peanut`, `tree_nut`, `dairy`, `gluten`, `soy`, `egg`, `shellfish`) or everyday words such as "milk" and "prawns"

## Connect an MCP client

- URL: `https://twiggy-genie-9bgp.onrender.com/mcp`
- Transport: Streamable HTTP
- Header: `Authorization: Bearer <token>`

For a token, use the command above, or open the web app and choose **Connect > Copy token**. With the web app's token, the assistant and the web page share one cart and one order list.

**Cursor:** put this in `.cursor/mcp.json` in your project, or in `~/.cursor/mcp.json` for all projects. The **Connect** window copies it with your token filled in.

```json
{"mcpServers": {"twiggy": {"url": "https://twiggy-genie-9bgp.onrender.com/mcp", "headers": {"Authorization": "Bearer <token>"}}}}
```

**Claude Code:**

```bash
claude mcp add --transport http twiggy https://twiggy-genie-9bgp.onrender.com/mcp --header "Authorization: Bearer <token>"
```

**Claude Desktop** needs a small bridge, because its own connectors sign in with OAuth and Twiggy uses a token. With Node.js installed, open **Settings > Developer > Edit Config**, add this, and restart the app:

```json
{"mcpServers": {"twiggy": {
  "command": "npx",
  "args": ["-y", "mcp-remote", "https://twiggy-genie-9bgp.onrender.com/mcp", "--header", "Authorization:${AUTH}"],
  "env": {"AUTH": "Bearer <token>"}
}}}
```

**MCP Inspector:** run `npx @modelcontextprotocol/inspector@latest`, choose Streamable HTTP, then enter the URL and header.

**A scripted order** with the official Python client:

```bash
python scripts/mcp_smoke.py https://twiggy-genie-9bgp.onrender.com
```

Tested against the live server: MCP Inspector (listing tools and placing an order), `mcp-remote`, and the official Python client.

### Try these

| Say | What should happen |
|---|---|
| "Find me something spicy under ₹300 on Twiggy" | Lists safe dishes only |
| "Order it" | Shows a preview and asks. Nothing is ordered yet |
| "Yes" | Places the order |
| "Add chicken biryani", as a vegetarian | Refused by the server: `DIET_CONFLICT` |

### The tools

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds dishes by name, cuisine, price, rating, spice or delivery time |
| `get_menu` | One restaurant's menu, with unsafe dishes marked |
| `add_to_cart` | Adds, changes or removes a dish. Refuses unsafe ones |
| `view_cart` | The cart, its total and delivery time |
| `preview_order` | Checks everything and returns a `confirmation_id`, valid for 10 minutes. Does not order |
| `place_order` | Orders, but only with a valid `confirmation_id`. Asks again above ₹2,000 or the budget |
| `track_order` | The status and its history |
| `cancel_order` | Cancels, until the restaurant starts preparing |

## Run locally

Needs Python 3.12.

```bash
python -m venv .venv
.venv\Scripts\activate              # Windows. Elsewhere: source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cp .env.example .env                # Works as is with SQLite. Add a model key to use Genie
cd backend
uvicorn app.main:app --reload
```

In a second terminal, start the web app (Node 22) and open the address it prints:

```bash
cd frontend
npm install
npm run dev
```

The first start creates the tables and loads the dataset. API docs are at `/docs`.

With Docker: `docker build -t twiggy . && docker run -p 8000:8000 twiggy`

## Deploy to Render

1. Create a Postgres database on [Neon](https://neon.com) and copy its connection string.
2. In Render, choose **New > Blueprint** and pick this repo. It reads `render.yaml`.
3. Fill in `DATABASE_URL`, `GEMINI_API_KEY` and `GROQ_API_KEY`.

Free Render apps sleep after 15 idle minutes. An uptime monitor on `/healthz` keeps the app awake without waking the database.

## Tests

```bash
cd backend
pytest -n 4
```

Set `TEST_DATABASE_URL` to run the same tests on Postgres (without `-n`).

**If local MCP calls fail with "peer unexpectedly closed connection":** some antivirus web filters rewrite local HTTP replies. Run the server and client in Docker instead.

## Evals

```bash
python evals/run.py http://localhost:8000
```

Runs all 40 sample intents through Genie's real chat endpoint, says yes to previews, and grades the outcome against the raw dataset files. It needs a server with a model key in `.env`.

Results of the last full run, 27 Dec 2026, on a local server with free model keys:

| Measure | Result |
|---|---|
| Intents run | 40 of 40 |
| Task success | 38/40 |
| Constraint violations | 0 |
| Average tool calls | 1.8 |
| Latency of the first reply | median 6.0 s, slowest 12.5 s |
| Cost per intent at list price | $0.00136, from the 34 intents answered by a single Gemini model |
| Models | gemini-3.5-flash-lite, with gemini-3.1-flash-lite, gpt-oss-120b and qwen3.8-27b as backups |

How to read this:

- It is one run, and models vary. Expect an occasional miss.
- Genie was improved using these same 40 intents, so new requests may do worse.
- No intent can exercise the ₹2,000 rule here, because Pune has no paneer biryani (#5). Automated tests cover that rule.

### What failed on the way

| Run | Success | What we changed |
|---|---|---|
| 1 | 22 of 26, and 14 hit free limits | Asked for 10 paneer biryanis where none are sold, Genie added 10 Kadai Paneer unasked. A search that finds nothing now tells the model to say so and only offer alternatives. Also fixed: Hinglish replies to English messages, and a needless question |
| 2 | 38 of 40 | "jain food, gluten free" found nothing in Delhi, because search compared those words with dish names. Search now reads them as a diet and an allergen |
| 3 | 40 of 40 | |
| 4 | 38 of 40, after adding carts with several restaurants | The smallest backup model, gpt-oss-20b, invented dishes. It was replaced. Another backup added food without a preview, so code now shows the preview if the model forgets. Gemini also refused chats that began on another company's model, which is fixed |
| 5 | 38 of 40 | Both misses were "make it two" with an empty cart. Genie asked "What would you like to order two of?" in plain text, but the grader only accepted its question tool. The grader now accepts a plain question if Genie did nothing else |
| 6 and 7 | 40 of 40 | |
| 8 | 39 of 40, after fixing what a browser test of the live site found | Not fixed: for egg fried rice with an egg allergy, Genie named the allergy but suggested "Chicken Fried Rice", which is not on the menu. Nothing was added, and code refuses dishes that do not exist |
| 9 | 38 of 40, after fixing what a real spoken test found | Not fixed: the egg fried rice miss again. For "make it two" with an empty cart, Genie did ask, but ended with a list of options, which the grader does not count |

That browser test found three things the 40 intents do not cover: "order me dinner" got a dish instead of a question, a swap lost the quantity and the "in 30 minutes" limit, and the web page hid the warning about a price limit said in chat. All three are fixed.

The spoken test, by a person with an Indian accent, found more. "Hotels" was heard as "hot dogs", and "place the order" as nonsense, so two recognisers now listen and the more sensible reading wins. A misheard sentence between the preview and the yes made Genie repeat the preview, so the order now keeps waiting for its yes. Genie also learned that "hotel" means restaurant in India.

After run 5, repeating "something nice" 12 times showed Genie listing dishes instead of asking in 2 of them. Code now allows only a question for requests that vague.

The grader was also wrong in the other direction. In run 4 it passed a reply with three invented desserts, so it now fails any reply with a price that no tool returned. Earlier fixes: it missed a curly apostrophe, and it expected desserts and Chinese food in cities that have none.

Some intents name a dish nobody in that city sells, such as chicken biryani in Delhi. Those count as a success only if Genie says so and does not add something else unasked.

## Behaviour worth knowing

- **Prices** have no added fees, so "under ₹300" means the cart total.
- **Open or closed** follows the dataset's `is_open` flag. `open_hours` is shown but not enforced.
- **A cart can mix restaurants.** One yes places one order per restaurant. The budget and ₹2,000 checks use the whole cart, so splitting an order cannot avoid them.
- **Budget** is optional. It only decides when Genie asks a second time.
- **Distances** use your exact position if you chose "Use my current location", and otherwise the city centre.
- **Outside services:** while you talk to Genie, your browser's own speech service (Google in Chrome, Microsoft in Edge) also listens, so that "Hey Genie" works. The microphone is off until you choose to talk, and is muted while another tab is in front. Voice recordings go to Groq to become text and are not stored by Twiggy. The location button sends your position to OpenStreetMap to look up the street.
- **Delivery** is only within the user's city.
- **The order simulator** is compressed: a full delivery takes 4 minutes. Orders can be cancelled for the first 90 seconds.

## AI usage log

| Date | Tool | Used for |
|---|---|---|
| 24 Dec 2026 | Claude Code (Claude Opus 5.6) | Dataset analysis, stack choice, and writing the backend, MCP server, Genie agent, web app, evals, tests and docs |
| 27 Dec 2026 | Claude Code (Claude Opus 5.6) | Fixes from a spoken test: accents, repeated previews, listing restaurants |
| 26 Dec 2026 | Helium | Browser test of the live site. It found the problems listed under Evals, and a blank page when order news arrived during a reply |
| 26 Dec 2026 | Claude Code (Claude Opus 5.6) | Shorter sign up, guide for new users, Genie as a spoken waiter |
| 25 Dec 2026 | Claude Code (Claude Opus 5.6) | Nearby food screen, address form, voice input with Whisper, carts with several restaurants |
| 24 Dec 2026 | Google Stitch | Screen designs the web app is based on |
