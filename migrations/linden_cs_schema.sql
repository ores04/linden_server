create schema if not exists linden_cs_public;

create table linden_cs_public.cs_jobs (
  id uuid primary key,
  app_name text,
  status text default 'pending',  -- pending|processing|complete|failed
  screen_count int default 0,
  processed_count int default 0,
  error_message text,
  created_at timestamp default now()
);

create table linden_cs_public.cs_screens (
  id uuid primary key,
  job_id uuid references linden_cs_public.cs_jobs(id),
  screen_id text,        -- snake_case from LLM e.g. "home_feed"
  label text,
  screen_type text,
  platform text,
  screenshot_url text,   -- Supabase Storage public URL
  raw_json jsonb,
  created_at timestamp default now()
);

create table linden_cs_public.cs_elements (
  id uuid primary key,
  screen_id uuid references linden_cs_public.cs_screens(id),
  element_id text,
  type text,
  label text,
  bbox jsonb,            -- normalized 0-1000 coords {x,y,width,height}
  is_primary boolean default false,
  predicted_action text,
  leads_to_description text
);

create table linden_cs_public.cs_edges (
  id uuid primary key,
  from_screen_id uuid references linden_cs_public.cs_screens(id),
  from_element_id text,
  to_screen_id uuid references linden_cs_public.cs_screens(id),  -- null until resolved
  predicted_destination text,
  resolved boolean default false,
  confidence float,
  created_at timestamp default now()
);

-- Add soft-archive support to cs_screens
alter table linden_cs_public.cs_screens
  add column if not exists archived boolean not null default false;

create index if not exists idx_cs_screens_project_archived
  on linden_cs_public.cs_screens(project_id, archived);
