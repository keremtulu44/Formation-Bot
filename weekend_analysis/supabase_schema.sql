-- Kullanıcı/operatör ayrıca uygulamadan çalışmaz. Mevcut tablolara dokunmaz.
-- Uygulama yalnız INSERT ve SELECT kullanır; kararlar güncellenmez/silinmez.
create table if not exists public.weekend_decisions (
  id text primary key check (id ~ '^[0-9a-f]{64}$'),
  content jsonb not null,
  digest text not null check (digest ~ '^[0-9a-f]{64}$'),
  created_at timestamptz not null default now()
);
alter table public.weekend_decisions enable row level security;
revoke all on public.weekend_decisions from public, anon, authenticated, service_role;
grant select, insert on public.weekend_decisions to service_role;
