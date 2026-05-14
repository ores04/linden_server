create schema if not exists linden_cs_public;

grant usage on schema linden_cs_public to authenticated;
grant select, insert, update, delete on all tables in schema linden_cs_public to authenticated;

alter table linden_cs_public.projects enable row level security;
alter table linden_cs_public.cs_jobs enable row level security;
alter table linden_cs_public.cs_screens enable row level security;
alter table linden_cs_public.cs_elements enable row level security;
alter table linden_cs_public.cs_edges enable row level security;
alter table linden_cs_public.project_metrics enable row level security;

drop policy if exists "owner_access" on linden_cs_public.projects;
create policy "owner_access"
on linden_cs_public.projects
for all
to authenticated
using (owner_id = auth.uid())
with check (owner_id = auth.uid());

drop policy if exists "owner_access" on linden_cs_public.cs_jobs;
create policy "owner_access"
on linden_cs_public.cs_jobs
for all
to authenticated
using (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_jobs.project_id
      and projects.owner_id = auth.uid()
  )
)
with check (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_jobs.project_id
      and projects.owner_id = auth.uid()
  )
);

drop policy if exists "owner_access" on linden_cs_public.cs_screens;
create policy "owner_access"
on linden_cs_public.cs_screens
for all
to authenticated
using (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_screens.project_id
      and projects.owner_id = auth.uid()
  )
)
with check (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_screens.project_id
      and projects.owner_id = auth.uid()
  )
);

drop policy if exists "owner_access" on linden_cs_public.cs_elements;
create policy "owner_access"
on linden_cs_public.cs_elements
for all
to authenticated
using (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_elements.project_id
      and projects.owner_id = auth.uid()
  )
)
with check (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_elements.project_id
      and projects.owner_id = auth.uid()
  )
);

drop policy if exists "owner_access" on linden_cs_public.cs_edges;
create policy "owner_access"
on linden_cs_public.cs_edges
for all
to authenticated
using (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_edges.project_id
      and projects.owner_id = auth.uid()
  )
)
with check (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = cs_edges.project_id
      and projects.owner_id = auth.uid()
  )
);

drop policy if exists "owner_access" on linden_cs_public.project_metrics;
create policy "owner_access"
on linden_cs_public.project_metrics
for all
to authenticated
using (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = project_metrics.project_id
      and projects.owner_id = auth.uid()
  )
)
with check (
  exists (
    select 1
    from linden_cs_public.projects
    where projects.id = project_metrics.project_id
      and projects.owner_id = auth.uid()
  )
);
