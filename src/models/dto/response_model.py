from pydantic import BaseModel, Field,ConfigDict
from uuid import UUID
from datetime import datetime
from typing import Optional,Literal

class APIResponse(BaseModel):
    status: str = Field(..., description="Response status: success or error")
    code: int = Field(..., description="HTTP status code")
    message: str = Field(..., description="Human-readable message")
    data: Optional[dict | list] = Field(default=None, description="Response payload")
    errors: list = Field(default_factory=list, description="List of errors if any")
    timestamp: datetime = Field(..., description="Response timestamp")
    request_id: str = Field(..., description="Unique request identifier")
    

class DocumentMetadata(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID = Field(validation_alias="doc_id")
    filename:str = Field(description="The upload the file name will be shown here")
    file_size: int = Field(description="The fize will be shown in bytes")
    pages:int = Field(description="The no pages there in file will be show")
    chunks_count:int = Field(description="The chunk count will be after the file been chunk")
    uploaded_at:datetime = Field(description="The uploaded time will be shown here")

class Pagination(BaseModel):
    total_count: int = Field(description="Total number of documents")
    skip: int = Field(description="Number of documents skipped")
    limit: int = Field(description="Maximum number of documents returned")


class DocumentListData(BaseModel):
    documents: list[DocumentMetadata]
    pagination: Pagination


class Citation(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_name: str
    page_number: int
    chunk_text: str
    relevance_score: float
    passage_number: int

class ChatQueryData(BaseModel):
    message_id: UUID | None = None
    query: str
    answer: str | None
    citations: list[Citation]
    processing_time_ms: int


class CitationRef(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_name: str
    page_number: int
    relevance_score: float
    passage_number: int


class ChatMessageData(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID = Field(validation_alias="chat_id")
    document_id: UUID | None = Field(validation_alias="doc_id")
    query: str
    answer: str
    citations: list[CitationRef]
    processing_time_ms: int
    created_at: datetime


class ChatHistoryData(BaseModel):
    messages: list[ChatMessageData]
    pagination: Pagination

class JobExtraction(BaseModel):
    company: str | None = None
    role_title: str | None = None
    job_type: Literal["full_time", "internship", "both", "unknown"] = "unknown"
    locations: list[str] = Field(default_factory=list)
    min_experience_years: float | None = None
    max_experience_years: float | None = None
    eligible_batches: list[int] = Field(default_factory=list)
    apply_link: str | None = None
    apply_links: list[str] = Field(default_factory=list)
    apply_emails: list[str] = Field(default_factory=list)
    application_note: str | None = None
    summary: str = ""


class RuleDecision(BaseModel):
    passed: bool
    reasons: list[str]    # why it was rejected, e.g. "wrong_city:pune"
    flags: list[str]


class JobPostData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: str
    source_id: int
    title: str
    link: str
    posted_at: datetime
    text: str
    scraped_at: datetime
    extraction: JobExtraction | None = None
    decision: RuleDecision | None = None
    status: str
    notified_at: datetime | None = None


class JobPostListData(BaseModel):
    jobs: list[JobPostData]
    pagination: Pagination


class JobScrapeSummary(BaseModel):
    pages_fetched: int
    posts_seen: int
    inserted: int
    duplicates: int
    pending_reprocessed: int
    rejected_title: int
    extraction_failed: int
    matched: int
    rejected_rules: int
    stopped_at_existing: bool


class NotificationSummary(BaseModel):
    pending: int
    sent: int
