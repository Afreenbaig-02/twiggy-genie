import asyncio, json, tempfile, threading
from pathlib import Path
import httpx2 as httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import commerce as c
import server
async def flow(base):
    profile = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 10000}
    async with httpx.AsyncClient() as plain:
        bad = await plain.post(base + "/mcp", json={"jsonrpc":"2.0","id":1,"method":"tools/list"})
        assert bad.status_code == 401, bad.status_code
        a = (await plain.post(base + "/api/eval/token", json=profile)).json()["token"]
        b = (await plain.post(base + "/api/eval/token", json=profile)).json()["token"]
    assert a != b
    async with httpx.AsyncClient(headers={"Authorization":"Bearer " + a}) as client:
        async with streamable_http_client(base + "/mcp", http_client=client) as (read, write):
            async with ClientSession(read, write) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                assert names == set(server.specs), names
                result = await s.call_tool("search_restaurants", {"max_price":300})
                assert not result.is_error, result
                restaurants = result.structured_content["data"]
                assert restaurants and "description" not in restaurants[0]
                dish = restaurants[0]["matching_dishes"][0]
                assert dish["veg_type"] == "veg" and dish["price"] <= 300
                menu = await s.call_tool("get_menu", {"restaurant_id":restaurants[0]["id"]})
                assert not menu.is_error and "description" not in menu.structured_content["data"]["restaurant"]
                candidates = [d for d in c.D.values() if c.R[d["restaurant_id"]]["is_open"] and c.R[d["restaurant_id"]]["city"].casefold() == "bengaluru"]
                meat = next(d for d in candidates if d["veg_type"] == "nonveg")
                peanut = next(d for d in candidates if d["veg_type"] == "veg" and any(c.normal_allergen(x) == c.normal_allergen("peanuts") for x in d["allergens"]))
                for forbidden in (meat, peanut):
                    rejected = await s.call_tool("add_to_cart", {"dish_id":forbidden["id"]})
                    assert rejected.is_error, forbidden["id"]
                added = await s.call_tool("add_to_cart", {"dish_id":dish["id"]})
                assert not added.is_error, added
                missing = await s.call_tool("place_order", {"confirmation_id":"missing"})
                assert missing.is_error
                preview = await s.call_tool("preview_order", {})
                assert not preview.is_error, preview
                cid = preview.structured_content["data"]["confirmation_id"]
                async with httpx.AsyncClient(headers={"Authorization":"Bearer " + b}) as other:
                    async with streamable_http_client(base + "/mcp", http_client=other) as (r2, w2):
                        async with ClientSession(r2, w2) as s2:
                            await s2.initialize()
                            assert not (await s2.call_tool("add_to_cart", {"dish_id":dish["id"]})).is_error
                            assert (await s2.call_tool("place_order", {"confirmation_id":cid})).is_error
                            assert not (await s.call_tool("add_to_cart", {"dish_id":dish["id"]})).is_error
                            assert (await s.call_tool("place_order", {"confirmation_id":cid})).is_error
                            fresh = await s.call_tool("preview_order", {})
                            placed = await s.call_tool("place_order", {"confirmation_id":fresh.structured_content["data"]["confirmation_id"]})
                            assert not placed.is_error, placed
                            oid = placed.structured_content["data"]["order_id"]
                            assert (await s2.call_tool("track_order", {"order_id":oid})).is_error
                            tracked = await s.call_tool("track_order", {"order_id":oid})
                            assert tracked.structured_content["data"]["status"] == "PLACED"
                            assert not (await s.call_tool("cancel_order", {"order_id":oid})).is_error
                            assert (await s.call_tool("track_order", {"order_id":oid})).structured_content["data"]["status"] == "CANCELLED"
    print("MCP flow passed: auth, filters, safety, confirmation, isolation, tracking and cancellation")

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        c.DB_PATH = str(Path(tmp) / "flow.sqlite")
        c.init_db()
        srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            asyncio.run(flow(f"http://127.0.0.1:{srv.server_address[1]}"))
        finally:
            srv.shutdown()
            thread.join()
            srv.server_close()
