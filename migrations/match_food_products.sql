create or replace function public.match_food_products(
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
    p.energy_kcal_100g::double precision,
    p.proteins_100g::double precision,
    p.carbohydrates_100g::double precision,
    p.fat_100g::double precision,
    p.serving_size,
    p.image_url,
    1 - (p.embedding <=> query_embedding) as similarity
  from public.food_products as p
  where p.embedding is not null
  order by p.embedding <=> query_embedding
  limit match_count;
$$;
