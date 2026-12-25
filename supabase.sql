-- Optional. Run in the Supabase SQL editor; no credentials belong in this file.
create table if not exists public.leo_custom_state (
  scope text primary key,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
alter table public.leo_custom_state enable row level security;
revoke all on public.leo_custom_state from anon, authenticated;
-- Intentionally no public RLS policy. A backend service_role key bypasses RLS.
-- For least privilege, provision a dedicated JWT role with select/insert/update
-- permissions and a scope-limited RLS policy; configure its API token privately.
