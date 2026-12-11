-- =============================================================================
-- RunwayAI Phase 6: Backend & Database Integration (RBAC, History, Signed URLs)
-- License: GNU AGPL-3.0
--
-- * Aligns private storage read policy with inspection visibility so any
--   authenticated team member (including viewers and researchers) can obtain
--   signed URLs for inspections they are allowed to view, even when the backend
--   signs with the caller's JWT instead of the service-role key. Uploads and
--   deletes remain strictly owner-or-admin.
-- * Adds indexes for persistent defect history and "my inspections" queries.
-- =============================================================================

create index if not exists idx_inspections_user_date
    on public.inspections (user_id, inspection_date desc);

create index if not exists idx_defects_created_at
    on public.defects (created_at desc);

create index if not exists idx_defects_live_severity
    on public.defects (inspection_id, severity)
    where review_status <> 'false_positive';

drop policy if exists "Authenticated users can read private inspection objects via signed URLs" on storage.objects;
create policy "Authenticated users can read private inspection objects via signed URLs"
on storage.objects for select
to authenticated
using (
    bucket_id in ('inspection-originals', 'inspection-annotated', 'inspection-reports')
    and (
        auth.uid()::text = (storage.foldername(name))[1]
        or public.is_admin()
        or exists (
            select 1 from public.inspections i
            where i.id::text = (storage.foldername(name))[2]
        )
    )
);
