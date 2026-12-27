"""Run while `uvicorn main:app` is running in another terminal."""
import asyncio

import httpx2
import requests
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

BASE = "http://127.0.0.1:8000"


async def main():
    token = requests.post(f"{BASE}/api/eval/token", json={
        "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"}).json()["token"]
    print("Token:", token)
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers) as http:
        async with Client(streamable_http_client(f"{BASE}/mcp", http_client=http)) as client:
            tools = await client.list_tools()
            print("Tools:", [t.name for t in tools.tools])
            found = await client.call_tool("search_restaurants", {})
            dish = found.structured_content["restaurants"][0]["dishes"][0]
            cart = await client.call_tool("add_to_cart", {"dish_id": dish["dish_id"]})
            print("Cart total:", cart.structured_content["total"])
            bad = await client.call_tool("place_order", {"confirmation_id": "made-up"})
            print("PASS" if bad.is_error else "FAIL", "fake confirmation refused")


asyncio.run(main())