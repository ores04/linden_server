create schema if not exists linden_public;

create table if not exists linden_public.workout_score_jobs (
  id uuid primary key,
  user_id uuid not null,
  status text not null default 'pending',
  input_note text not null,
  session_type text,
  training_extraction jsonb,
  user_weight_kg double precision,
  result jsonb,
  error_message text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz
);

create index if not exists idx_workout_score_jobs_user_created
  on linden_public.workout_score_jobs(user_id, created_at desc);

create or replace function linden_public.workout_score_jobs_set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists workout_score_jobs_set_updated_at on linden_public.workout_score_jobs;
create trigger workout_score_jobs_set_updated_at
before update on linden_public.workout_score_jobs
for each row
execute function linden_public.workout_score_jobs_set_updated_at();
