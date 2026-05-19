import asyncio

from cs.issues.models import IssueReportRequest, IssueReportResponse
from cs.supabase_client import get_supabase_client


def _row_to_response(r: dict) -> IssueReportResponse:
    return IssueReportResponse(
        id=r["id"],
        reporter_id=r["reporter_id"],
        project_id=r.get("project_id"),
        title=r["title"],
        description=r.get("description"),
        severity=r["severity"],
        source=r.get("source"),
        app_version=r.get("app_version"),
        platform=r.get("platform"),
        metadata=r.get("metadata") or {},
        status=r["status"],
        created_at=r["created_at"],
        updated_at=r["updated_at"],
    )


async def create_issue(user_id: str, request: IssueReportRequest) -> IssueReportResponse:
    row: dict = {
        "reporter_id": user_id,
        "title": request.title.strip(),
        "severity": request.severity,
        "metadata": request.metadata,
    }
    if request.description is not None:
        row["description"] = request.description.strip() or None
    if request.source is not None:
        row["source"] = request.source.strip() or None
    if request.app_version is not None:
        row["app_version"] = request.app_version.strip() or None
    if request.platform is not None:
        row["platform"] = request.platform.strip() or None
    if request.project_id is not None:
        row["project_id"] = str(request.project_id)

    def _insert() -> dict:
        result = get_supabase_client().table("cs_issues").insert(row).execute()
        return result.data[0]

    return _row_to_response(await asyncio.to_thread(_insert))
