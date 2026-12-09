-- =============================================================================
-- RunwayAI Phase 5: preliminary severity assessment
-- License: GNU AGPL-3.0
--
-- Severity is computed by explicit, inspectable rules (category baseline,
-- relative size in the frame, same-category cluster count, runway section
-- keywords). Detection confidence is never an input.
--
-- defects gains:
-- * severity_score            0..100 rule score behind the level
-- * severity_factors          jsonb list of {key, label, value, points, detail}
-- * severity_criteria_version label of the criteria that produced the score
-- * severity_source           'rules' | 'inspector' (null while unassessed)
-- * severity_assessed_at      when the level was last set
-- * severity_override_by/note an inspector's override and the reason for it
--
-- severity_criteria holds per-airport rule overrides. Without one, the built-in
-- default criteria apply and rows stay is_verified_criteria = false
-- ("Preliminary / Unverified"). A row is only marked verified when the airport's
-- criteria were approved by an admin with a reference to the operator's own
-- standard (approval_reference).
-- =============================================================================

alter table public.defects add column if not exists severity_score smallint null;
alter table public.defects add column if not exists severity_factors jsonb null;
alter table public.defects add column if not exists severity_criteria_version text null;
alter table public.defects add column if not exists severity_source text null;
alter table public.defects add column if not exists severity_assessed_at timestamptz null;
alter table public.defects add column if not exists severity_override_by uuid null
    references public.profiles (id) on delete set null;
alter table public.defects add column if not exists severity_override_note text null;

alter table public.defects drop constraint if exists defects_severity_score_range;
alter table public.defects
    add constraint defects_severity_score_range
    check (severity_score is null or severity_score between 0 and 100);

alter table public.defects drop constraint if exists defects_severity_source_check;
alter table public.defects
    add constraint defects_severity_source_check
    check (severity_source is null or severity_source in ('rules', 'inspector'));

-- A level always says where it came from; 'unassessed' has no source.
alter table public.defects drop constraint if exists defects_severity_has_source;
alter table public.defects
    add constraint defects_severity_has_source
    check ((severity = 'unassessed') = (severity_source is null));

-- An inspector override names who made it and why.
alter table public.defects drop constraint if exists defects_severity_override_complete;
alter table public.defects
    add constraint defects_severity_override_complete
    check (
        severity_source is distinct from 'inspector'
        or (severity_override_by is not null and char_length(trim(coalesce(severity_override_note, ''))) > 0)
    );

alter table public.defects drop constraint if exists defects_severity_override_note_length;
alter table public.defects
    add constraint defects_severity_override_note_length
    check (severity_override_note is null or char_length(severity_override_note) <= 1000);

-- A detection rejected as a false positive is not a defect, so it has no severity.
alter table public.defects drop constraint if exists defects_false_positive_unassessed;
alter table public.defects
    add constraint defects_false_positive_unassessed
    check (review_status <> 'false_positive' or severity = 'unassessed');

-- "Verified criteria" only makes sense for an assessed row.
alter table public.defects drop constraint if exists defects_verified_needs_assessment;
alter table public.defects
    add constraint defects_verified_needs_assessment
    check (not is_verified_criteria or severity <> 'unassessed');

create index if not exists idx_defects_severity_source on public.defects (severity_source);

-- -----------------------------------------------------------------------------
-- Per-airport severity criteria (admin managed)
-- -----------------------------------------------------------------------------
create table if not exists public.severity_criteria (
    id uuid primary key default gen_random_uuid(),
    airport_id uuid not null unique references public.airports (id) on delete cascade,
    criteria jsonb not null,
    version integer not null default 1 check (version >= 1),
    approval_reference text null
        check (approval_reference is null or char_length(trim(approval_reference)) between 3 and 300),
    approved_by uuid null references public.profiles (id) on delete set null,
    approved_at timestamptz null,
    created_by uuid null references public.profiles (id) on delete set null,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    -- Approval is all-or-nothing: a reference, who approved, and when.
    constraint severity_criteria_approval_complete check (
        (approval_reference is null) = (approved_at is null)
        and (approved_by is null or approved_at is not null)
    )
);

drop trigger if exists trg_severity_criteria_updated_at on public.severity_criteria;
create trigger trg_severity_criteria_updated_at
before update on public.severity_criteria
for each row execute function public.set_updated_at();

alter table public.severity_criteria enable row level security;

drop policy if exists "Authenticated users can read severity criteria" on public.severity_criteria;
create policy "Authenticated users can read severity criteria"
on public.severity_criteria for select
to authenticated
using (true);

drop policy if exists "Admins can insert severity criteria" on public.severity_criteria;
create policy "Admins can insert severity criteria"
on public.severity_criteria for insert
to authenticated
with check (public.is_admin());

drop policy if exists "Admins can update severity criteria" on public.severity_criteria;
create policy "Admins can update severity criteria"
on public.severity_criteria for update
to authenticated
using (public.is_admin())
with check (public.is_admin());

drop policy if exists "Admins can delete severity criteria" on public.severity_criteria;
create policy "Admins can delete severity criteria"
on public.severity_criteria for delete
to authenticated
using (public.is_admin());
