begin;
alter table public.reports add column if not exists lat double precision check(lat between 35 and 48), add column if not exists lon double precision check(lon between 6 and 19), add column if not exists services jsonb not null default '{}', add column if not exists photos jsonb not null default '[]', add column if not exists moderation_status text not null default 'pending' check(moderation_status in ('pending','approved','rejected'));
alter table public.reports drop constraint if exists reports_photos_limit;
alter table public.reports add constraint reports_photos_limit check(case when jsonb_typeof(photos)='array' then jsonb_array_length(photos)<=3 and octet_length(photos::text)<=1200100 else false end);
grant insert(lat,lon,services,photos) on public.reports to anon,authenticated;
notify pgrst, 'reload schema';
commit;
