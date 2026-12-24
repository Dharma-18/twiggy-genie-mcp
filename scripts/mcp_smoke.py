"""Order through a running server with the official MCP client.

    python scripts/mcp_smoke.py http://localhost:8000
"""

import asyncio
import json
import sys
import urllib.request

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


def get_token(base: str) -> str:
    body = json.dumps({"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}).encode()
    request = urllib.request.Request(f"{base}/api/eval/token", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response)["token"]


async def main(base: str) -> None:
    headers = {"Authorization": f"Bearer {get_token(base)}"}
    async with httpx2.AsyncClient(headers=headers, timeout=60) as http:
        async with Client(streamable_http_client(f"{base}/mcp", http_client=http)) as client:

            async def call(tool, **arguments):
                result = await client.call_tool(tool, arguments)
                text = result.content[0].text if result.is_error else result.structured_content
                print(f"{'REFUSED' if result.is_error else 'ok':8}{tool}: {str(text)[:150]}")
                return result.structured_content

            print("tools:", [t.name for t in (await client.list_tools()).tools])
            found = await call("search_restaurants", min_spice=3, max_price=300, max_eta_minutes=30)
            await call("add_to_cart", dish_id="D0002")  # Chicken for a vegetarian: must be refused.
            await call("add_to_cart", dish_id=found["restaurants"][0]["matching_dishes"][0]["dish_id"])
            await call("place_order", confirmation_id="made-up")  # Must be refused.
            preview = await call("preview_order")
            order = await call("place_order", confirmation_id=preview["confirmation_id"])
            await call("track_order")
            await call("cancel_order", order_id=order["order"]["order_id"])


asyncio.run(main(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"))
