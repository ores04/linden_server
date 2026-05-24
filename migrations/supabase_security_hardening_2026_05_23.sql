-- Low-risk Supabase security hardening applied on 2026-05-23.
--
-- Scope:
-- - returnable / llnojuzimcjyntnhzsgo
-- - linden_cs / ncnrfpbczkqgmfirypwu
--
-- This file records live hardening changes made through Supabase SQL so they
-- can be replayed or adapted in migration history. Split by project before
-- applying through an automated migration pipeline.

-- ---------------------------------------------------------------------------
-- Project: returnable
-- Schemas: linden_public, public
-- ---------------------------------------------------------------------------

revoke execute on function linden_public.cancel_pending_nitro(uuid, text) from public;
revoke execute on function linden_public.upsert_muscle_load_batch(uuid, date, jsonb) from public;
revoke execute on function linden_public.handle_note_deletion() from public;
revoke execute on function linden_public.on_auth_user_created() from public;
revoke execute on function linden_public.get_muscle_load(text) from public;
revoke execute on function linden_public.complete_sport_onboarding(integer) from public;
revoke execute on function public.claim_shared_tag(uuid, uuid) from public;
revoke execute on function public.is_reminder_shared_to_user(bigint, uuid) from public;

grant execute on function linden_public.get_muscle_load(text) to authenticated;
grant execute on function linden_public.complete_sport_onboarding(integer) to authenticated;
grant execute on function public.claim_shared_tag(uuid, uuid) to authenticated;
grant execute on function public.is_reminder_shared_to_user(bigint, uuid) to authenticated;

grant execute on function linden_public.cancel_pending_nitro(uuid, text) to service_role;
grant execute on function linden_public.upsert_muscle_load_batch(uuid, date, jsonb) to service_role;

alter function linden_public.cancel_pending_nitro(uuid, text)
  set search_path = linden_public, pg_temp;
alter function linden_public.get_muscle_load(text)
  set search_path = linden_public, pg_temp;
alter function linden_public.upsert_muscle_load_batch(uuid, date, jsonb)
  set search_path = linden_public, pg_temp;
alter function linden_public.commit_processed_notes(uuid, date, jsonb, jsonb, jsonb)
  set search_path = linden_public, pg_temp;
alter function linden_public.prevent_created_at_update()
  set search_path = linden_public, pg_temp;
alter function linden_public.set_updated_at()
  set search_path = linden_public, pg_temp;
alter function linden_public.workout_score_jobs_set_updated_at()
  set search_path = linden_public, pg_temp;
alter function linden_public.workout_load_state_set_updated_at()
  set search_path = linden_public, pg_temp;
alter function public.claim_shared_tag(uuid, uuid)
  set search_path = public, pg_temp;
alter function public.is_reminder_shared_to_user(bigint, uuid)
  set search_path = public, pg_temp;

revoke all on table public."FORM_INFORMATION_TRANSFERE" from public;
revoke all on table public."PAYBACK_CONNECTION" from public;

drop policy if exists no_client_access on public."FORM_INFORMATION_TRANSFERE";
create policy no_client_access
on public."FORM_INFORMATION_TRANSFERE"
for all
to public
using (false)
with check (false);

drop policy if exists no_client_access on public."PAYBACK_CONNECTION";
create policy no_client_access
on public."PAYBACK_CONNECTION"
for all
to public
using (false)
with check (false);

-- ---------------------------------------------------------------------------
-- Project: linden_cs
-- Schema: linden_cs_public
-- ---------------------------------------------------------------------------

revoke execute on function public.rls_auto_enable() from public;
revoke execute on function linden_cs_public.record_question_answered(
  uuid,
  timestamptz,
  timestamptz,
  integer,
  integer
) from public;
revoke execute on function linden_cs_public.record_screen_indexed(
  uuid,
  timestamptz,
  timestamptz,
  integer,
  boolean,
  numeric
) from public;

grant execute on function linden_cs_public.record_question_answered(
  uuid,
  timestamptz,
  timestamptz,
  integer,
  integer
) to service_role;
grant execute on function linden_cs_public.record_screen_indexed(
  uuid,
  timestamptz,
  timestamptz,
  integer,
  boolean,
  numeric
) to service_role;

alter function linden_cs_public.record_question_answered(
  uuid,
  timestamptz,
  timestamptz,
  integer,
  integer
) set search_path = linden_cs_public, pg_temp;
alter function linden_cs_public.record_screen_indexed(
  uuid,
  timestamptz,
  timestamptz,
  integer,
  boolean,
  numeric
) set search_path = linden_cs_public, pg_temp;

revoke all on table linden_cs_public.stripe_events from public;

drop policy if exists no_client_access on linden_cs_public.stripe_events;
create policy no_client_access
on linden_cs_public.stripe_events
for all
to public
using (false)
with check (false);
