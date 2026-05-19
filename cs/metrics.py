import asyncio
import logging
from datetime import UTC, datetime

from cs.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)


def _current_month_bounds() -> tuple[datetime, datetime]:
    now = datetime.now(UTC)
    start = datetime(now.year, now.month, 1, tzinfo=UTC)
    end = (
        datetime(now.year + 1, 1, 1, tzinfo=UTC)
        if now.month == 12
        else datetime(now.year, now.month + 1, 1, tzinfo=UTC)
    )
    return start, end


async def record_question_answered(
    *,
    project_id: str,
    duration_ms: int,
    cost_cents: int,
) -> int | None:
    """
    Atomically increment questions_answered for the current calendar month.
    Returns the new running total, or None on failure.
    """
    period_start, period_end = _current_month_bounds()

    def _rpc() -> int | None:
        result = get_supabase_client().rpc(
            "record_question_answered",
            {
                "p_project_id": project_id,
                "p_period_start": period_start.isoformat(),
                "p_period_end": period_end.isoformat(),
                "p_duration_ms": duration_ms,
                "p_cost_cents": cost_cents,
            },
        ).execute()
        return result.data if result.data is not None else None

    return await asyncio.to_thread(_rpc)


async def record_screen_indexed(
    *,
    project_id: str,
    screens_count: int,
    job_failed: bool,
    indexing_seconds: float,
) -> int | None:
    """
    Atomically increment screens_indexed for the current calendar month.
    Returns the new running total, or None on failure.
    """
    period_start, period_end = _current_month_bounds()

    def _rpc() -> int | None:
        result = get_supabase_client().rpc(
            "record_screen_indexed",
            {
                "p_project_id": project_id,
                "p_period_start": period_start.isoformat(),
                "p_period_end": period_end.isoformat(),
                "p_screens_count": screens_count,
                "p_job_failed": job_failed,
                "p_indexing_seconds": round(indexing_seconds, 3),
            },
        ).execute()
        return result.data if result.data is not None else None

    return await asyncio.to_thread(_rpc)
