from fastapi import APIRouter, Depends, Query, status

from auth import get_current_user
from issues.models import IssueCreateRequest, IssueResponse, PublicIssueListResponse
from issues.service import NotionIssueService

router = APIRouter(tags=["issues"])

_issue_service = NotionIssueService()


@router.post("/issues", response_model=IssueResponse, status_code=status.HTTP_201_CREATED)
async def create_issue(
    request: IssueCreateRequest,
    current_user=Depends(get_current_user),
) -> IssueResponse:
    return await _issue_service.create_issue(request, current_user)


@router.get("/issues", response_model=PublicIssueListResponse)
async def list_issues(
    page_size: int = Query(default=50, ge=1, le=100),
    start_cursor: str | None = None,
) -> PublicIssueListResponse:
    return await _issue_service.list_issues(
        page_size=page_size,
        start_cursor=start_cursor,
    )
