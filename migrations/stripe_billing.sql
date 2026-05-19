create schema if not exists linden_cs_public;

create table if not exists linden_cs_public.billing_accounts (
  owner_id uuid primary key,
  stripe_customer_id text unique,
  stripe_subscription_id text unique,
  subscription_status text not null default 'inactive',
  plan_id text not null default 'starter' check (plan_id in ('starter', 'growth', 'business')),
  billing text check (billing in ('monthly', 'yearly')),
  stripe_price_id text,
  current_period_start timestamptz,
  current_period_end timestamptz,
  amount_due_cents int not null default 0,
  currency text not null default 'EUR',
  latest_invoice_id text,
  last_payment_status text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists linden_cs_public.stripe_events (
  id text primary key,
  type text not null,
  processed_at timestamptz not null default now()
);

create index if not exists idx_billing_accounts_customer
  on linden_cs_public.billing_accounts(stripe_customer_id);

create index if not exists idx_billing_accounts_subscription
  on linden_cs_public.billing_accounts(stripe_subscription_id);

grant select, insert, update, delete on linden_cs_public.billing_accounts to authenticated;
grant select, insert, update, delete on linden_cs_public.stripe_events to authenticated;

alter table linden_cs_public.billing_accounts enable row level security;
alter table linden_cs_public.stripe_events enable row level security;

drop policy if exists "owner_access" on linden_cs_public.billing_accounts;
create policy "owner_access"
on linden_cs_public.billing_accounts
for all
to authenticated
using (owner_id = auth.uid())
with check (owner_id = auth.uid());
