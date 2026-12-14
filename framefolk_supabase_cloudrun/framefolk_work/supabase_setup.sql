-- Run this entire script once in Supabase: SQL Editor -> New query -> Run.
create table if not exists public.profiles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references auth.users(id) on delete cascade,
  username text not null,
  full_name text not null,
  age integer,
  work_role text not null,
  experience integer not null default 0,
  availability text not null,
  available_from date,
  booking_duration text,
  location text,
  phone text,
  contact_email text,
  instagram text,
  portfolio_url text,
  drive_url text,
  photos_url text,
  videos_url text,
  bio text,
  image_url text,
  pending boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists profiles_username_lower_unique
  on public.profiles (lower(username));

alter table public.profiles enable row level security;

grant select, insert, update, delete on public.profiles to authenticated;

-- Any signed-in creator or employer can browse the shared directory.
drop policy if exists "Signed-in users can view creator profiles" on public.profiles;
create policy "Signed-in users can view creator profiles"
  on public.profiles for select to authenticated using (true);

-- A creator can create only their own profile.
drop policy if exists "Creators can insert their own profile" on public.profiles;
create policy "Creators can insert their own profile"
  on public.profiles for insert to authenticated
  with check (auth.uid() = user_id);

-- A creator can edit only their own profile.
drop policy if exists "Creators can update their own profile" on public.profiles;
create policy "Creators can update their own profile"
  on public.profiles for update to authenticated
  using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- A creator can delete only their own profile.
drop policy if exists "Creators can delete their own profile" on public.profiles;
create policy "Creators can delete their own profile"
  on public.profiles for delete to authenticated
  using (auth.uid() = user_id);
