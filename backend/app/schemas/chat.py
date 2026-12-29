from pydantic import BaseModel, Field


class ChatTurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10_000)


class ChatTurnResponse(BaseModel):
    message: str
    mode: str = "stub"
