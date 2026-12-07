-- =============================================================================
-- RunwayAI Phase 3: store AI detections honestly
-- License: GNU AGPL-3.0
--
-- * confidence_score becomes nullable: demo-mode boxes have no model confidence.
--   (The existing CHECK still bounds non-null values to [0, 1].)
-- * severity gains 'unassessed' and defaults to it. Phase 3 never derives a
--   severity, and confidence is never mapped to severity. Phase 5 fills it.
-- * is_demo / class_name / detection_source make demo output impossible to
--   confuse with model output in queries, the UI and PDF reports.
-- * Annotated images: owners (or admins) may write into their own prefix of the
--   private inspection-annotated bucket (when no service-role key is used).
-- =============================================================================

alter table public.defects alter column confidence_score drop not null;

alter table public.defects drop constraint if exists defects_severity_check;
alter table public.defects
    add constraint defects_severity_check
    check (severity in ('critical', 'high', 'medium', 'low', 'unassessed'));
alter table public.defects alter column severity set default 'unassessed';

alter table public.defects add column if not exists is_demo boolean not null default false;
alter table public.defects add column if not exists class_name text null;
alter table public.defects add column if not exists model_version text null;

-- A demo row must never carry a model confidence.
alter table public.defects drop constraint if exists defects_demo_has_no_confidence;
alter table public.defects
    add constraint defects_demo_has_no_confidence
    check (not is_demo or confidence_score is null);

create index if not exists idx_defects_is_demo on public.defects (is_demo);

drop policy if exists "Owners can upload annotated images into their own prefix" on storage.objects;
create policy "Owners can upload annotated images into their own prefix"
on storage.objects for insert
to authenticated
with check (
    bucket_id = 'inspection-annotated'
    and (auth.uid()::text = (storage.foldername(name))[1] or public.is_admin())
);

drop policy if exists "Owners can overwrite annotated images in their own prefix" on storage.objects;
create policy "Owners can overwrite annotated images in their own prefix"
on storage.objects for update
to authenticated
using (
    bucket_id = 'inspection-annotated'
    and (auth.uid()::text = (storage.foldername(name))[1] or public.is_admin())
);
