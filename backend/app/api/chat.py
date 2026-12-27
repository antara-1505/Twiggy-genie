import sys
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.dependencies import get_current_user
from app.models.models import User

# Allow backend to import genie/agent/graph.py from project root
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genie.agent.graph import run_genie_turn

router = APIRouter(prefix="/api/chat", tags=["Genie Chat"])


class ChatRequest(BaseModel):
    message: str
    thread_id: str | None = None


@router.post("")
async def chat_with_genie(
    request: ChatRequest,
    authorization: str = Header(...),
    user: User = Depends(get_current_user),
):
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Invalid Bearer token.")

    token = authorization.split(" ", 1)[1].strip()
    thread_id = request.thread_id or f"{user.id}-{uuid4()}"

    return await run_genie_turn(
        user_message=request.message,
        bearer_token=token,
        thread_id=thread_id,
    )