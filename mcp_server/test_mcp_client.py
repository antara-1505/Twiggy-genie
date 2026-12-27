import asyncio
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

BACKEND_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"


async def main():
    # 1. Mint a fresh eval token
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{BACKEND_URL}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanuts"],
                "city": "Bengaluru",
                "budget": 500,
            },
        )
        resp.raise_for_status()
        token = resp.json()["token"]

    headers = {"Authorization": f"Bearer {token}"}

    # 2. Connect to Streamable HTTP MCP server
    async with streamablehttp_client(MCP_URL, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Discovered tools:", [t.name for t in tools.tools])

            # 3. Call search_restaurants through MCP
            result = await session.call_tool(
                "search_restaurants",
                arguments={"city": "Bengaluru", "max_price": 350},
            )
            print("search_restaurants result:", str(result.content[0].text)[:400])


if __name__ == "__main__":
    asyncio.run(main())