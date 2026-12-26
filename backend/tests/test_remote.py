"""Run with pytest on loopback, or pass a deployed base URL as a CLI argument."""
import asyncio
import socket
import sys
import multiprocessing
from pathlib import Path

import httpx2
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def exercise(base):
    async with httpx2.AsyncClient(timeout=45) as http:
        assert (await http.post(base + "/mcp", json={})).status_code == 401
        profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
        token = (await http.post(base + "/api/eval/token", json=profile)).json()["token"]
        http.headers["Authorization"] = "Bearer " + token
        async with streamable_http_client(base + "/mcp", http_client=http) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                assert len(tools) == 8
                assert all(t.output_schema and t.input_schema for t in tools)

                async def call(name, **args):
                    result = await session.call_tool(name, args)
                    assert not result.is_error, result.content
                    return result.structured_content

                rows = await call("search_restaurants", max_price=425)
                rest = rows["restaurants"][0]
                menu = await call("get_menu", restaurant_id=rest["id"], safe_only=True, max_price=425)
                dish = menu["dishes"][0]
                assert not (await call("add_to_cart", dish_id=dish["id"], quantity=10, max_total=99999))["ok"]
                assert (await call("add_to_cart", dish_id=dish["id"]))["ok"]
                assert (await call("view_cart"))["cart"]["item_count"] == 1
                assert not (await call("place_order", confirmation_id="invalid"))["ok"]
                cid = (await call("preview_order"))["confirmation_id"]
                order = (await call("place_order", confirmation_id=cid))["order"]
                assert not (await call("place_order", confirmation_id=cid))["ok"]
                oid = order["order_id"]
                assert (await call("track_order", order_id=oid))["order"]["total"] == order["total"]
                assert (await call("cancel_order", order_id=oid))["order"]["status"] == "CANCELLED"


def serve(sock, ready, stop):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.main import app
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", ws="none"))

    async def run():
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not task.done() and not stop.is_set():
            if server.started:
                ready.set()
            await asyncio.sleep(.05)
        server.should_exit = True
        await task

    asyncio.run(run())


def test_remote_mcp():
    ctx = multiprocessing.get_context("spawn")
    ready, stop = ctx.Event(), ctx.Event()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        process = ctx.Process(target=serve, args=(sock, ready, stop), daemon=True)
        process.start()
        try:
            assert ready.wait(45)
            asyncio.run(exercise(f"http://127.0.0.1:{sock.getsockname()[1]}"))
        finally:
            stop.set()
            process.join(10)


if __name__ == "__main__":
    asyncio.run(exercise(sys.argv[1].rstrip("/")))
    print("All eight MCP tools passed.")
