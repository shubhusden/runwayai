-- =============================================================================
-- RunwayAI Initial Database Schema (Supabase PostgreSQL)
-- Phase 1 — Research and Architecture
-- License: GNU AGPL-3.0
-- =============================================================================

create extension if not exists "pgcrypto";

-- -----------------------------------------------------------------------------
-- 1. profiles (extends auth.users with role-based access metadata)
-- -----------------------------------------------------------------------------
create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    full_name text not null default '',
    email text not null unique,
    role text not null default 'inspector'
        check (role in ('inspector', 'admin', 'researcher', 'viewer')),
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now())
);

-- -----------------------------------------------------------------------------
-- 2. airports
-- -----------------------------------------------------------------------------
create table if not exists public.airports (
    id uuid primary key default gen_random_uuid(),
    airport_name text not null check (char_length(trim(airport_name)) >= 2),
    airport_code text null check (airport_code is null or char_length(trim(airport_code)) between 3 and 10),
    location text null,
    created_by uuid null references public.profiles (id) on delete set null,
    created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_airports_code on public.airports (airport_code);
create index if not exists idx_airports_name on public.airports (airport_name);

-- -----------------------------------------------------------------------------
-- 3. runways
-- -----------------------------------------------------------------------------
create table if not exists public.runways (
    id uuid primary key default gen_random_uuid(),
    airport_id uuid not null references public.airports (id) on delete cascade,
    runway_identifier text not null check (char_length(trim(runway_identifier)) >= 1),
    runway_length numeric(10, 2) null check (runway_length is null or runway_length > 0),
    runway_width numeric(10, 2) null check (runway_width is null or runway_width > 0),
    created_at timestamptz not null default timezone('utc', now()),
    constraint uq_runway_per_airport unique (airport_id, runway_identifier)
);

create index if not exists idx_runways_airport_id on public.runways (airport_id);

-- -----------------------------------------------------------------------------
-- 4. inspections
-- -----------------------------------------------------------------------------
create table if not exists public.inspections (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles (id) on delete restrict,
    airport_id uuid not null references public.airports (id) on delete restrict,
    runway_id uuid not null references public.runways (id) on delete restrict,
    inspection_date date not null default current_date,
    runway_section text not null check (char_length(trim(runway_section)) >= 1),
    notes text null,
    status text not null default 'draft'
        check (status in ('draft', 'uploaded', 'analyzing', 'analyzed', 'failed')),
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_inspections_user_id on public.inspections (user_id);
create index if not exists idx_inspections_airport_runway on public.inspections (airport_id, runway_id);
create index if not exists idx_inspections_date on public.inspections (inspection_date desc);
create index if not exists idx_inspections_status on public.inspections (status);

-- -----------------------------------------------------------------------------
-- 5. inspection_images
-- -----------------------------------------------------------------------------
create table if not exists public.inspection_images (
    id uuid primary key default gen_random_uuid(),
    inspection_id uuid not null references public.inspections (id) on delete cascade,
    original_image_path text not null,
    annotated_image_path text null,
    original_filename text not null,
    content_type text not null,
    file_size_bytes bigint not null check (file_size_bytes > 0),
    width_px integer null check (width_px is null or width_px > 0),
    height_px integer null check (height_px is null or height_px > 0),
    inference_mode text null check (inference_mode is null or inference_mode in ('demo', 'yolo')),
    model_version text null,
    uploaded_at timestamptz not null default timezone('utc', now()),
    analyzed_at timestamptz null
);

create index if not exists idx_inspection_images_inspection_id on public.inspection_images (inspection_id);

-- -----------------------------------------------------------------------------
-- 6. defects
-- -----------------------------------------------------------------------------
create table if not exists public.defects (
    id uuid primary key default gen_random_uuid(),
    inspection_id uuid not null references public.inspections (id) on delete cascade,
    image_id uuid not null references public.inspection_images (id) on delete cascade,
    defect_category text not null check (
        defect_category in (
            'surface_crack',
            'pothole_deterioration',
            'fod',
            'standing_water',
            'marking_deterioration'
        )
    ),
    confidence_score double precision not null check (confidence_score >= 0.0 and confidence_score <= 1.0),
    bounding_box jsonb not null,
    severity text not null default 'low'
        check (severity in ('critical', 'high', 'medium', 'low')),
    measured_dimensions jsonb null,
    is_verified_criteria boolean not null default false,
    severity_rationale text null,
    created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_defects_inspection_id on public.defects (inspection_id);
create index if not exists idx_defects_image_id on public.defects (image_id);
create index if not exists idx_defects_category on public.defects (defect_category);
create index if not exists idx_defects_severity on public.defects (severity);

-- -----------------------------------------------------------------------------
-- 7. inspection_comparisons
-- -----------------------------------------------------------------------------
create table if not exists public.inspection_comparisons (
    id uuid primary key default gen_random_uuid(),
    previous_inspection_id uuid not null references public.inspections (id) on delete cascade,
    current_inspection_id uuid not null references public.inspections (id) on delete cascade,
    comparison_results jsonb not null default '{}'::jsonb,
    created_by uuid null references public.profiles (id) on delete set null,
    created_at timestamptz not null default timezone('utc', now()),
    constraint uq_comparison_pair unique (previous_inspection_id, current_inspection_id),
    constraint chk_distinct_inspections check (previous_inspection_id <> current_inspection_id)
);

create index if not exists idx_comparisons_prev on public.inspection_comparisons (previous_inspection_id);
create index if not exists idx_comparisons_curr on public.inspection_comparisons (current_inspection_id);

-- -----------------------------------------------------------------------------
-- 8. reports
-- -----------------------------------------------------------------------------
create table if not exists public.reports (
    id uuid primary key default gen_random_uuid(),
    inspection_id uuid not null references public.inspections (id) on delete cascade,
    report_storage_path text not null,
    generated_by uuid null references public.profiles (id) on delete set null,
    generated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_reports_inspection_id on public.reports (inspection_id);

-- -----------------------------------------------------------------------------
-- Triggers: automatic updated_at & automatic profile creation on Supabase signup
-- -----------------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = timezone('utc', now());
    return new;
end;
$$;

drop trigger if exists trg_profiles_updated_at on public.profiles;
create trigger trg_profiles_updated_at
before update on public.profiles
for each row execute function public.set_updated_at();

drop trigger if exists trg_inspections_updated_at on public.inspections;
create trigger trg_inspections_updated_at
before update on public.inspections
for each row execute function public.set_updated_at();

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
    requested_role text;
begin
    requested_role := coalesce(new.raw_user_meta_data ->> 'role', 'inspector');
    -- Prevent self-assignment of admin during public signup
    if requested_role not in ('inspector', 'researcher', 'viewer') then
        requested_role := 'inspector';
    end if;

    insert into public.profiles (id, full_name, email, role)
    values (
        new.id,
        coalesce(new.raw_user_meta_data ->> 'full_name', ''),
        coalesce(new.email, ''),
        requested_role
    )
    on conflict (id) do update
    set email = excluded.email;

    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
after insert on auth.users
for each row execute function public.handle_new_user();
