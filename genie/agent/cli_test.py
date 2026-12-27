import asyncio
import uuid
import httpx
from genie.agent.graph import run_genie_turn

BACKEND_URL = "http://127.0.0.1:8000"


async def main():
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
        token = resp.json()["token"]

    thread_id = str(uuid.uuid4())
    print("Genie CLI ready. Type 'exit' to quit.\n")

    while True:
        user_msg = input("You: ").strip()
        if user_msg.lower() in {"exit", "quit"}:
            break

        out = await run_genie_turn(
            user_message=user_msg,
            bearer_token=token,
            thread_id=thread_id,
        )
        print("\n[Tools used]:", out["tool_traces"])
        print(f"Genie: {out['reply']}\n")


if __name__ == "__main__":
    asyncio.run(main())