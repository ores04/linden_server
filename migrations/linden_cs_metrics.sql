-- CS metrics tracking: unique constraint + atomic increment functions
-- Applied 2026-05-18

ALTER TABLE linden_cs_public.project_metrics
    ADD CONSTRAINT uq_project_metrics_project_period
    UNIQUE (project_id, period_start);

-- Atomically increment questions_answered for a period row.
-- Returns the new questions_answered total.
CREATE OR REPLACE FUNCTION linden_cs_public.record_question_answered(
    p_project_id   uuid,
    p_period_start timestamptz,
    p_period_end   timestamptz,
    p_duration_ms  integer,
    p_cost_cents   integer
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE v_count integer;
BEGIN
    INSERT INTO linden_cs_public.project_metrics
        (project_id, period_start, period_end,
         questions_answered, avg_answer_ms, cost_cents, updated_at)
    VALUES
        (p_project_id, p_period_start, p_period_end,
         1, p_duration_ms, p_cost_cents, now())
    ON CONFLICT (project_id, period_start) DO UPDATE SET
        questions_answered = project_metrics.questions_answered + 1,
        avg_answer_ms = CASE
            WHEN project_metrics.avg_answer_ms IS NULL THEN p_duration_ms
            ELSE ((project_metrics.avg_answer_ms::bigint
                    * project_metrics.questions_answered
                    + p_duration_ms)
                  / (project_metrics.questions_answered + 1))::integer
        END,
        cost_cents  = project_metrics.cost_cents + p_cost_cents,
        updated_at  = now()
    RETURNING questions_answered INTO v_count;
    RETURN v_count;
END;
$$;

-- Atomically increment screens_indexed for a period row.
-- Returns the new screens_indexed total.
CREATE OR REPLACE FUNCTION linden_cs_public.record_screen_indexed(
    p_project_id       uuid,
    p_period_start     timestamptz,
    p_period_end       timestamptz,
    p_screens_count    integer,
    p_job_failed       boolean,
    p_indexing_seconds numeric
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE v_count integer;
BEGIN
    INSERT INTO linden_cs_public.project_metrics
        (project_id, period_start, period_end,
         screens_indexed, indexing_jobs_total, indexing_jobs_failed,
         avg_indexing_seconds, updated_at)
    VALUES
        (p_project_id, p_period_start, p_period_end,
         CASE WHEN NOT p_job_failed THEN p_screens_count ELSE 0 END,
         1,
         CASE WHEN p_job_failed THEN 1 ELSE 0 END,
         p_indexing_seconds, now())
    ON CONFLICT (project_id, period_start) DO UPDATE SET
        screens_indexed      = project_metrics.screens_indexed
                               + CASE WHEN NOT p_job_failed THEN p_screens_count ELSE 0 END,
        indexing_jobs_total  = project_metrics.indexing_jobs_total + 1,
        indexing_jobs_failed = project_metrics.indexing_jobs_failed
                               + CASE WHEN p_job_failed THEN 1 ELSE 0 END,
        avg_indexing_seconds = CASE
            WHEN project_metrics.avg_indexing_seconds IS NULL THEN p_indexing_seconds
            ELSE (project_metrics.avg_indexing_seconds
                   * project_metrics.indexing_jobs_total
                   + p_indexing_seconds)
                  / (project_metrics.indexing_jobs_total + 1)
        END,
        updated_at = now()
    RETURNING screens_indexed INTO v_count;
    RETURN v_count;
END;
$$;
