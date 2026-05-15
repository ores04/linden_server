create extension if not exists vector;

create table if not exists public.products (
  code text primary key,
  url text,
  brands text,
  product_name text,
  brand_name text,
  energy_kcal_100g double precision,
  proteins_100g double precision,
  carbohydrates_100g double precision,
  fat_100g double precision,
  serving_size text,
  image_url text,
  embedding vector(768) not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.products
  add column if not exists origin text not null default 'open_food_facts',
  add column if not exists needs_revision boolean not null default false,
  add column if not exists lookup_name text,
  add column if not exists source_url text;

create index if not exists products_embedding_hnsw_idx
  on public.products
  using hnsw (embedding vector_cosine_ops);

create or replace function public.match_products(
  query_embedding vector(768),
  match_count int default 10
)
returns table (
  code text,
  url text,
  brands text,
  product_name text,
  brand_name text,
  energy_kcal_100g double precision,
  proteins_100g double precision,
  carbohydrates_100g double precision,
  fat_100g double precision,
  serving_size text,
  image_url text,
  similarity double precision
)
language sql
stable
as $$
  select
    p.code,
    p.url,
    p.brands,
    p.product_name,
    p.brand_name,
    p.energy_kcal_100g,
    p.proteins_100g,
    p.carbohydrates_100g,
    p.fat_100g,
    p.serving_size,
    p.image_url,
    1 - (p.embedding <=> query_embedding) as similarity
  from public.products as p
  where p.embedding is not null
  order by p.embedding <=> query_embedding
  limit match_count;
$$;

create or replace function public.products_set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists products_set_updated_at on public.products;
create trigger products_set_updated_at
before update on public.products
for each row
execute function public.products_set_updated_at();
