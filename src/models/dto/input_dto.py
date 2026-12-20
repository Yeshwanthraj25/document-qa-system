from pydantic import BaseModel, Field,ConfigDict
from uuid import UUID
from datetime import datetime


class ChatQueryRequest(BaseModel):
    document_id: UUID | None = None 
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)

class RawJob(BaseModel):
    """Move this to src/models/dto/ to match your layering."""
    id: int
    source: str = "jobviareferral"
    title: str
    link: str
    posted_at: datetime  # UTC
    text: str


class JobExtractionRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    text: str = Field(min_length=1, max_length=4000)
