-- Run once in a new Supabase project. Supabase Auth owns auth.users.
begin;
create table public.profiles (
 user_id uuid primary key references auth.users(id) on delete cascade,
 education text, state text, income text, marks text, category text, gender text, religion text,
 language text not null default 'en' check (language in ('en','kn','hi')),
 created_at timestamptz not null default now()
);
alter table public.profiles enable row level security;
revoke all on public.profiles from anon, authenticated;
grant select, insert, update, delete on public.profiles to authenticated;
create policy "Users manage their own profile" on public.profiles for all to authenticated
 using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create table public.saved_scholarships (
 id uuid primary key default gen_random_uuid(),
 user_id uuid not null references auth.users(id) on delete cascade,
 name text not null, provider text, source_url text not null,
 scholarship_data jsonb not null default '{}'::jsonb,
 saved_at timestamptz not null default now(),
 unique(user_id,name,source_url)
);
create index saved_scholarships_user_idx on public.saved_scholarships(user_id);
alter table public.saved_scholarships enable row level security;
revoke all on public.saved_scholarships from anon, authenticated;
grant select, insert, update, delete on public.saved_scholarships to authenticated;
create policy "Users manage their own saved scholarships" on public.saved_scholarships for all to authenticated
 using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
commit;
