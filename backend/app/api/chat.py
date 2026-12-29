from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.dependencies import CurrentUser, get_current_user
from app.schemas.chat import ChatTurnRequest, ChatTurnResponse

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/turn", response_model=ChatTurnResponse)
async def create_chat_turn(
    body: ChatTurnRequest,
    _user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ChatTurnResponse:
    """Return a visible placeholder until retrieval and Gemini are connected."""
    return ChatTurnResponse(
        message=(
            "The chat service is connected. Filing-grounded answers will be available "
            "when document retrieval and Gemini are wired in."
        )
    )
