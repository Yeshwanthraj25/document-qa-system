from typing import Literal
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.dto.input_dto import JobExtractionRequest
from src.models.dto.response_model import APIResponse
from src.repository.database import get_db
from src.services.job_extraction_service import extract_job,get_job_post,list_job_posts
from src.services.job_scrape_service import scrape_jobs
from src.services.notification_service import send_pending_job_alerts
from src.utils.error_handler import handle_errors
from src.utils.helper import build_response

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])


@router.post("/scrape", response_model=APIResponse)
@handle_errors
async def scrape_jobs_route(
    request: Request,
    max_pages: int | None = Query(default=None, ge=1),
    session: AsyncSession = Depends(get_db),
):
    data = await scrape_jobs(session, max_pages=max_pages)
    return build_response(
        request,
        200,
        "Job scrape completed",
        data=data.model_dump(mode="json"),
    )


@router.post("/notify", response_model=APIResponse)
@handle_errors
async def notify_pending_jobs_route(
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    data = await send_pending_job_alerts(session)
    return build_response(
        request,
        200,
        "Pending job alerts sent to Telegram",
        data=data.model_dump(mode="json"),
    )


@router.post("/extract", response_model=APIResponse)
@handle_errors
async def extract_job_route(
    request: Request,
    body: JobExtractionRequest,
):
    extraction = await extract_job(body.title, body.text)
    return build_response(
        request,
        200,
        "Job details extracted successfully",
        data=extraction.model_dump(mode="json"),
    )


@router.get("", response_model=APIResponse)
@handle_errors
async def list_job_posts_route(
    request: Request,
    status: Literal["new", "rejected_title", "extraction_failed", "rejected_rules", "matched"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
):
    data = await list_job_posts(session, status, limit, offset)
    return build_response(
        request,
        200,
        "Job posts retrieved successfully",
        data=data.model_dump(mode="json"),
    )


@router.get("/{source_id}", response_model=APIResponse)
@handle_errors
async def get_job_post_route(
    request: Request,
    source_id: int,
    source: str = Query(default="jobviareferral", min_length=1, max_length=64),
    session: AsyncSession = Depends(get_db),
):
    data = await get_job_post(session, source_id, source)
    return build_response(
        request,
        200,
        "Job post retrieved successfully",
        data=data.model_dump(mode="json"),
    )
