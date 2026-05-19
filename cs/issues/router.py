from fastapi import APIRouter, Depends, status

from cs.auth import get_cs_user
from cs.issues.models import IssueReportRequest, IssueReportResponse
from cs.issues import service

router = APIRouter(tags=["cs-issues"])


@router.post("/issues", response_model=IssueReportResponse, status_code=status.HTTP_201_CREATED)
async def report_issue(
    request: IssueReportRequest,
    current_user=Depends(get_cs_user),
) -> IssueReportResponse:
    return await service.create_issue(current_user.id, request)
