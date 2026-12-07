-- =============================================================================
-- RunwayAI Row Level Security (RLS) & Private Storage Bucket Policies
-- Phase 1 — Research and Architecture
-- License: GNU AGPL-3.0
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Helper functions (SECURITY DEFINER avoids recursive RLS evaluation on profiles)
-- -----------------------------------------------------------------------------
create or replace function public.current_user_role()
returns text
language sql
stable
security definer
set search_path = public
as $$
    select role from public.profiles where id = auth.uid();
$$;

create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select coalesce((select role = 'admin' from public.profiles where id = auth.uid()), false);
$$;

create or replace function public.can_write_inspections()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select coalesce((select role in ('admin', 'inspector', 'researcher') from public.profiles where id = auth.uid()), false);
$$;

-- -----------------------------------------------------------------------------
-- Enable Row Level Security on all domain tables
-- -----------------------------------------------------------------------------
alter table public.profiles enable row level security;
alter table public.airports enable row level security;
alter table public.runways enable row level security;
alter table public.inspections enable row level security;
alter table public.inspection_images enable row level security;
alter table public.defects enable row level security;
alter table public.inspection_comparisons enable row level security;
alter table public.reports enable row level security;

-- -----------------------------------------------------------------------------
-- profiles policies
-- -----------------------------------------------------------------------------
create policy "Users can view their own profile"
on public.profiles for select
to authenticated
using (id = auth.uid() or public.is_admin());

create policy "Users can update their own non-role profile fields"
on public.profiles for update
to authenticated
using (id = auth.uid() or public.is_admin())
with check (
    public.is_admin()
    or (id = auth.uid() and role = public.current_user_role())
);

-- -----------------------------------------------------------------------------
-- airports & runways policies
-- -----------------------------------------------------------------------------
create policy "Authenticated users can read airports"
on public.airports for select
to authenticated
using (true);

create policy "Writers can create airports"
on public.airports for insert
to authenticated
with check (public.can_write_inspections());

create policy "Admins or creators can update airports"
on public.airports for update
to authenticated
using (created_by = auth.uid() or public.is_admin())
with check (created_by = auth.uid() or public.is_admin());

create policy "Admins can delete airports"
on public.airports for delete
to authenticated
using (public.is_admin());

create policy "Authenticated users can read runways"
on public.runways for select
to authenticated
using (true);

create policy "Writers can create runways"
on public.runways for insert
to authenticated
with check (public.can_write_inspections());

create policy "Admins can update or delete runways"
on public.runways for all
to authenticated
using (public.is_admin())
with check (public.is_admin());

-- -----------------------------------------------------------------------------
-- inspections policies
-- Authenticated team members can read inspection records for monitoring/comparison;
-- only owners (non-viewer) or admins can modify/delete.
-- -----------------------------------------------------------------------------
create policy "Authenticated users can view inspections"
on public.inspections for select
to authenticated
using (true);

create policy "Writers can create their own inspections"
on public.inspections for insert
to authenticated
with check (user_id = auth.uid() and public.can_write_inspections());

create policy "Owners or admins can update inspections"
on public.inspections for update
to authenticated
using (user_id = auth.uid() or public.is_admin())
with check (user_id = auth.uid() or public.is_admin());

create policy "Owners or admins can delete inspections"
on public.inspections for delete
to authenticated
using (user_id = auth.uid() or public.is_admin());

-- -----------------------------------------------------------------------------
-- inspection_images policies
-- -----------------------------------------------------------------------------
create policy "Authenticated users can view inspection images"
on public.inspection_images for select
to authenticated
using (true);

create policy "Inspection owners or admins can insert images"
on public.inspection_images for insert
to authenticated
with check (
    exists (
        select 1 from public.inspections i
        where i.id = inspection_id
          and (i.user_id = auth.uid() or public.is_admin())
    )
);

create policy "Inspection owners or admins can update images"
on public.inspection_images for update
to authenticated
using (
    exists (
        select 1 from public.inspections i
        where i.id = inspection_id
          and (i.user_id = auth.uid() or public.is_admin())
    )
);

create policy "Inspection owners or admins can delete images"
on public.inspection_images for delete
to authenticated
using (
    exists (
        select 1 from public.inspections i
        where i.id = inspection_id
          and (i.user_id = auth.uid() or public.is_admin())
    )
);

-- -----------------------------------------------------------------------------
-- defects policies
-- -----------------------------------------------------------------------------
create policy "Authenticated users can view defects"
on public.defects for select
to authenticated
using (true);

create policy "Inspection owners or admins can manage defects"
on public.defects for all
to authenticated
using (
    exists (
        select 1 from public.inspections i
        where i.id = inspection_id
          and (i.user_id = auth.uid() or public.is_admin())
    )
)
with check (
    exists (
        select 1 from public.inspections i
        where i.id = inspection_id
          and (i.user_id = auth.uid() or public.is_admin())
    )
);

-- -----------------------------------------------------------------------------
-- inspection_comparisons policies
-- -----------------------------------------------------------------------------
create policy "Authenticated users can view comparisons"
on public.inspection_comparisons for select
to authenticated
using (true);

create policy "Writers can create comparisons"
on public.inspection_comparisons for insert
to authenticated
with check (public.can_write_inspections() and (created_by is null or created_by = auth.uid()));

create policy "Creators or admins can delete comparisons"
on public.inspection_comparisons for delete
to authenticated
using (created_by = auth.uid() or public.is_admin());

-- -----------------------------------------------------------------------------
-- reports policies
-- -----------------------------------------------------------------------------
create policy "Authenticated users can view reports"
on public.reports for select
to authenticated
using (true);

create policy "Inspection owners or admins can create reports"
on public.reports for insert
to authenticated
with check (
    exists (
        select 1 from public.inspections i
        where i.id = inspection_id
          and (i.user_id = auth.uid() or public.is_admin())
    )
);

create policy "Inspection owners or admins can delete reports"
on public.reports for delete
to authenticated
using (
    exists (
        select 1 from public.inspections i
        where i.id = inspection_id
          and (i.user_id = auth.uid() or public.is_admin())
    )
);

-- -----------------------------------------------------------------------------
-- Private Supabase Storage Buckets & Path-Scoped RLS Policies
-- Object paths follow: <user_id>/<inspection_id>/<filename>
-- -----------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
    ('inspection-originals', 'inspection-originals', false, 26214400, array['image/jpeg', 'image/png', 'image/webp']),
    ('inspection-annotated', 'inspection-annotated', false, 26214400, array['image/jpeg', 'image/png', 'image/webp']),
    ('inspection-reports', 'inspection-reports', false, 52428800, array['application/pdf'])
on conflict (id) do update
set public = excluded.public,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

create policy "Users can upload original images into their own prefix"
on storage.objects for insert
to authenticated
with check (
    bucket_id = 'inspection-originals'
    and auth.uid()::text = (storage.foldername(name))[1]
);

create policy "Authenticated users can read private inspection objects via signed URLs"
on storage.objects for select
to authenticated
using (
    bucket_id in ('inspection-originals', 'inspection-annotated', 'inspection-reports')
    and (
        auth.uid()::text = (storage.foldername(name))[1]
        or public.is_admin()
    )
);

create policy "Owners or admins can delete their storage objects"
on storage.objects for delete
to authenticated
using (
    bucket_id in ('inspection-originals', 'inspection-annotated', 'inspection-reports')
    and (
        auth.uid()::text = (storage.foldername(name))[1]
        or public.is_admin()
    )
);
