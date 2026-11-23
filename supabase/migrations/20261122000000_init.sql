-- EventDesk initial schema. Single organization today; organization_id is kept for later multi-org.
-- The backend uses the secret key (bypasses RLS) and enforces roles in code too.
-- RLS policies are defense in depth for any direct client access.

create table public.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text not null unique,
  timezone text not null default 'America/New_York',
  created_at timestamptz not null default now()
);

-- A profile is a stable person record. Seeded or imported profiles may have no auth user yet;
-- the first verified (OTP) check-in with a matching email attaches auth_user_id.
create table public.profiles (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations (id) on delete cascade,
  auth_user_id uuid unique references auth.users (id) on delete set null,
  full_name text not null,
  email text not null,
  role text not null default 'member' check (role in ('member', 'officer')),
  created_at timestamptz not null default now(),
  unique (organization_id, email)
);

create table public.events (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations (id) on delete cascade,
  title text not null,
  description text not null default '',
  location text not null default '',
  starts_at timestamptz not null,
  ends_at timestamptz not null,
  checkin_opens_at timestamptz not null,
  checkin_closes_at timestamptz not null,
  checkin_token text not null unique default replace(gen_random_uuid()::text, '-', ''),
  resources jsonb not null default '[]'::jsonb, -- [{label, url}]
  calendar_event_id text,
  status text not null default 'scheduled' check (status in ('scheduled', 'completed', 'cancelled')),
  created_by uuid references public.profiles (id),
  created_at timestamptz not null default now(),
  check (ends_at > starts_at),
  check (checkin_closes_at > checkin_opens_at)
);
create index events_org_starts_idx on public.events (organization_id, starts_at desc);

-- Raw evidence: every submission is logged, including duplicates and unverified rows.
create table public.checkin_submissions (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.events (id) on delete cascade,
  profile_id uuid references public.profiles (id) on delete set null,
  submitted_email text,
  verified boolean not null default false,
  source text not null default 'qr' check (source in ('qr', 'import', 'officer')),
  submitted_at timestamptz not null default now()
);
create index checkin_submissions_event_idx on public.checkin_submissions (event_id);

-- One row per verified person per event. The primary key makes duplicate check-ins harmless.
create table public.attendance (
  event_id uuid not null references public.events (id) on delete cascade,
  profile_id uuid not null references public.profiles (id) on delete cascade,
  first_checked_in_at timestamptz not null default now(),
  primary key (event_id, profile_id)
);
create index attendance_profile_idx on public.attendance (profile_id);

create table public.agent_runs (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations (id) on delete cascade,
  task text not null,
  task_type text not null default 'general',
  status text not null default 'running'
    check (status in ('running', 'completed', 'partial', 'needs_clarification', 'failed')),
  plan jsonb not null default '[]'::jsonb,
  steps jsonb not null default '[]'::jsonb,
  final_output text,
  model text,
  input_tokens integer not null default 0,
  output_tokens integer not null default 0,
  latency_ms integer,
  langfuse_trace_id text,
  created_by uuid references public.profiles (id),
  created_at timestamptz not null default now()
);

-- A proposed external action. Approval binds to payload_sha256 of (kind, channel_id, body).
create table public.action_proposals (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations (id) on delete cascade,
  run_id uuid references public.agent_runs (id) on delete set null,
  event_id uuid references public.events (id) on delete set null,
  kind text not null check (kind in ('slack_post')),
  channel_id text not null,
  body text not null,
  payload_sha256 text not null,
  status text not null default 'pending'
    check (status in ('pending', 'approved', 'rejected', 'sent', 'failed', 'unknown')),
  approved_by uuid references public.profiles (id),
  approved_at timestamptz,
  created_at timestamptz not null default now()
);
create index action_proposals_status_idx on public.action_proposals (organization_id, status);

create table public.action_deliveries (
  id uuid primary key default gen_random_uuid(),
  proposal_id uuid not null references public.action_proposals (id) on delete cascade,
  status text not null check (status in ('sent', 'failed', 'unknown')),
  provider_ref text, -- Slack message ts
  error text,
  created_at timestamptz not null default now()
);

-- Helpers for RLS.
create or replace function public.current_profile_id() returns uuid
language sql stable security definer set search_path = public as $$
  select id from public.profiles where auth_user_id = auth.uid() limit 1
$$;

create or replace function public.is_officer() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.profiles where auth_user_id = auth.uid() and role = 'officer')
$$;

alter table public.organizations enable row level security;
alter table public.profiles enable row level security;
alter table public.events enable row level security;
alter table public.checkin_submissions enable row level security;
alter table public.attendance enable row level security;
alter table public.agent_runs enable row level security;
alter table public.action_proposals enable row level security;
alter table public.action_deliveries enable row level security;

create policy "read orgs" on public.organizations for select to authenticated using (true);
create policy "read own profile or officer" on public.profiles for select to authenticated
  using (auth_user_id = auth.uid() or public.is_officer());
create policy "read events" on public.events for select to authenticated using (true);
create policy "officer reads submissions" on public.checkin_submissions for select to authenticated
  using (public.is_officer());
create policy "read own attendance or officer" on public.attendance for select to authenticated
  using (profile_id = public.current_profile_id() or public.is_officer());
create policy "officer reads runs" on public.agent_runs for select to authenticated
  using (public.is_officer());
create policy "officer reads proposals" on public.action_proposals for select to authenticated
  using (public.is_officer());
create policy "officer reads deliveries" on public.action_deliveries for select to authenticated
  using (public.is_officer());
-- No insert/update/delete policies: all writes go through the backend.
