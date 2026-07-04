-- TripLoop / Tourist Companion AI — initial Supabase schema
-- Run in Supabase Dashboard → SQL Editor (once per project).

-- Travel profile linked to Supabase Auth users.
create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    email text,
    nationality text,
    traveller_type text check (traveller_type in ('local', 'foreign')),
    budget numeric(12, 2),
    currency char(3) default 'LKR',
    trip_days integer check (trip_days between 1 and 90),
    interests jsonb not null default '[]'::jsonb,
    travel_style text,
    disliked_activities jsonb not null default '[]'::jsonb,
    food_preferences jsonb not null default '[]'::jsonb,
    mobility_constraints jsonb not null default '[]'::jsonb,
    previous_feedback jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Consented behavioural signals used by planning personalization.
create table if not exists public.user_context_signals (
    user_id uuid primary key references public.profiles (id) on delete cascade,
    recent_searches jsonb not null default '[]'::jsonb,
    saved_places jsonb not null default '[]'::jsonb,
    inferred_interests jsonb not null default '[]'::jsonb,
    travel_style_hint text,
    transport_preference text,
    avoid_expensive_hotels boolean not null default false,
    avoid_tiring_activities boolean not null default false,
    food_signals jsonb not null default '[]'::jsonb,
    updated_at timestamptz not null default now()
);

-- Historical user feedback for monitoring and replanning.
create table if not exists public.feedback_entries (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    trip_id text,
    activity_or_location text not null,
    rating text not null,
    reason text not null,
    sentiment text not null,
    created_at timestamptz not null default now()
);

-- Saved agent outputs (planning drafts, commerce proposals, etc.).
create table if not exists public.trip_history (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete cascade,
    trip_id text,
    record_type text not null default 'planning',
    request_summary text not null,
    payload jsonb not null,
    created_at timestamptz not null default now()
);

create index if not exists feedback_entries_user_id_idx on public.feedback_entries (user_id);
create index if not exists trip_history_user_id_idx on public.trip_history (user_id);

alter table public.profiles enable row level security;
alter table public.user_context_signals enable row level security;
alter table public.feedback_entries enable row level security;
alter table public.trip_history enable row level security;

create policy profiles_select_own on public.profiles
    for select using (auth.uid() = id);

create policy profiles_insert_own on public.profiles
    for insert with check (auth.uid() = id);

create policy profiles_update_own on public.profiles
    for update using (auth.uid() = id);

create policy user_context_select_own on public.user_context_signals
    for select using (auth.uid() = user_id);

create policy user_context_insert_own on public.user_context_signals
    for insert with check (auth.uid() = user_id);

create policy user_context_update_own on public.user_context_signals
    for update using (auth.uid() = user_id);

create policy feedback_select_own on public.feedback_entries
    for select using (auth.uid() = user_id);

create policy feedback_insert_own on public.feedback_entries
    for insert with check (auth.uid() = user_id);

create policy trip_history_select_own on public.trip_history
    for select using (auth.uid() = user_id);

create policy trip_history_insert_own on public.trip_history
    for insert with check (auth.uid() = user_id);

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.profiles (id, email)
    values (new.id, new.email)
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
    before update on public.profiles
    for each row execute function public.set_updated_at();

drop trigger if exists user_context_set_updated_at on public.user_context_signals;
create trigger user_context_set_updated_at
    before update on public.user_context_signals
    for each row execute function public.set_updated_at();
