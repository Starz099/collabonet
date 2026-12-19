from uuid import UUID
from typing import Literal
from pydantic import BaseModel, Field, field_validator

class MessageIn(BaseModel):
    client_id: UUID
    body: str = Field(default="", max_length=8000)
    reply_to: UUID | None = None
    file_ids: list[UUID] = Field(default_factory=list,max_length=5)

class Body(BaseModel):
    body: str = Field(min_length=1,max_length=8000)
    @field_validator("body")
    @classmethod
    def nonblank(cls, v):
        if not v.strip(): raise ValueError("Empty message")
        return v.strip()

class Receipt(BaseModel):
    message_id: UUID
    kind: Literal["read","delivered"] = "read"

class Preferences(BaseModel):
    pinned: bool | None = None
    muted: bool | None = None
    archived: bool | None = None

class Reaction(BaseModel):
    emoji: Literal["👍","❤️","😂","😮","😢","🎉"]
    active: bool = True

class Typing(BaseModel):
    active: bool = True

class UploadIn(BaseModel):
    filename: str = Field(min_length=1,max_length=240)
    mime_type: str = Field(max_length=100)
    size_bytes: int = Field(gt=0,le=100*1024*1024)

class OpenConversation(BaseModel):
    origin_type: Literal["invitation","application","event_registration","collab_request"]
    origin_id: UUID
