create schema if not exists linden_public;

create table if not exists linden_public.workout_load_state (
  user_id uuid primary key,
  posterior double precision not null default 0,
  quad_knee double precision not null default 0,
  upper_front double precision not null default 0,
  upper_back double precision not null default 0,
  cns double precision not null default 0,
  confidence double precision not null default 0,
  score_version text not null default 'workout-score-v1',
  last_updated_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists linden_public.workout_score_events (
  id uuid primary key,
  user_id uuid not null,
  workout_score_job_id uuid references linden_public.workout_score_jobs(id),
  bucket_load_delta jsonb not null,
  bucket_load_state_before jsonb not null,
  bucket_load_state_after jsonb not null,
  readiness_before double precision,
  readiness_after double precision,
  confidence double precision,
  cns_modifier double precision,
  score_version text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_workout_score_events_user_created
  on linden_public.workout_score_events(user_id, created_at desc);

create or replace function linden_public.workout_load_state_set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists workout_load_state_set_updated_at on linden_public.workout_load_state;
create trigger workout_load_state_set_updated_at
before update on linden_public.workout_load_state
for each row
execute function linden_public.workout_load_state_set_updated_at();

alter table linden_public.workout_load_state enable row level security;
alter table linden_public.workout_score_events enable row level security;
