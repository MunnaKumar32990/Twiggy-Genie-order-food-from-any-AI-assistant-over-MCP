from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas import ChatRequest
from app.security import get_current_user
from app.services import agent as agent_svc
from app.services import context as context_svc
from app.services import memory as memory_svc


router = APIRouter(prefix="/api", tags=["agent"])


@router.post("/chat")
def chat(payload: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return agent_svc.run_agent_turn(
        db,
        user,
        message=payload.message,
        history=payload.history,
        hinglish=payload.hinglish,
    )


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return StreamingResponse(
        agent_svc.stream_agent_turn(
            db,
            user,
            message=payload.message,
            history=payload.history,
            hinglish=payload.hinglish,
        ),
        media_type="text/event-stream",
    )


@router.get("/suggestions")
def suggestions(
    weather: str = Query(default="clear"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return context_svc.get_contextual_suggestions(db, user, weather=weather)


@router.get("/preferences")
def preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return memory_svc.get_user_preferences(db, user)
