# Twiggy Genie

Order food from any AI assistant over MCP. Twiggy is a food delivery backend in 6 Indian cities, with an MCP server that enforces diet, allergy and spending rules in code.

**Live link:** not deployed yet

## Feature status

| Item | Status |
|---|---|
| M1 Auth and profile | API done, web pages to do |
| M2 Commerce API | Done |
| M3 MCP server, 8 tools | Done |
| M4 Genie agent | Code done and tested with a scripted model. Not yet run on a real one; chat page to do |
| M5 Guardrails in code | Done |
| M6 Evals | Script done, no results yet |
| G1 Streaming with tool trace | API done, page to do |
| G2 Memory of past orders | In the agent, not yet run on a real model |
| G3 Live order tracking | API done, page to do |

## Get a test token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

This creates a fresh user and returns `{"token": "..."}`. The token works for 45 days on both `/mcp` and the REST API.

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`
- `city`: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune
- `allergens`: dataset labels (`peanut`, `tree_nut`, `dairy`, `gluten`, `soy`, `egg`, `shellfish`) or everyday words such as "milk" and "prawns"

## Connect an MCP client

- URL: `http://localhost:8000/mcp`
- Transport: Streamable HTTP
- Header: `Authorization: Bearer <token>`

**Cursor** (`.cursor/mcp.json`):

```json
{"mcpServers": {"twiggy": {"url": "http://localhost:8000/mcp", "headers": {"Authorization": "Bearer <token>"}}}}
```

**MCP Inspector:** run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, then enter the URL and header.

Or run a scripted order with the official Python client:

```bash
python scripts/mcp_smoke.py http://localhost:8000
```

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

The first start creates the tables and loads the dataset. API docs are at `/docs`.

With Docker: `docker build -t twiggy . && docker run -p 8000:8000 twiggy`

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

No results yet.

Some intents name a dish nobody in that city sells, such as chicken biryani in Delhi. Those count as a success only if Genie says so and does not add something else unasked.

## Behaviour worth knowing

- **Prices** have no added fees, so "under ₹300" means the cart total.
- **Open or closed** follows the dataset's `is_open` flag. `open_hours` is shown but not enforced.
- **Delivery** is only within the user's city.
- **The order simulator** is compressed: a full delivery takes 4 minutes. Orders can be cancelled for the first 90 seconds.

## AI usage log

| Date | Tool | Used for |
|---|---|---|
| 24 Dec 2026 | Claude Code (Claude Opus 5.6) | Dataset analysis, stack choice, and writing the backend, MCP server, Genie agent, evals, tests and docs |
