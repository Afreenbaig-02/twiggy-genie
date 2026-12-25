import asyncio
import json; import httpx2 as httpx
import urllib.request
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

async def main():
    profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
    req = urllib.request.Request("http://127.0.0.1:8000/api/eval/token", data=json.dumps(profile).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as response:
        token = json.load(response)["token"]
    async with httpx.AsyncClient(headers={"Authorization": "Bearer " + token}) as client, streamable_http_client("http://127.0.0.1:8000/mcp", http_client=client) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {tool.name for tool in tools.tools}
            expected = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}
            assert names == expected, names
            result = await session.call_tool("search_restaurants", {"max_price": 300})
            assert not result.is_error, result
            print("Initialized; eight tools listed; search returned successfully")

asyncio.run(main())





