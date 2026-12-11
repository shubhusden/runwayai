-- =============================================================================
-- RunwayAI Phase 8: Reporting & Historical Comparison Storage Policies
-- License: GNU AGPL-3.0
--
-- * Allows inspection owners or admins to upload/overwrite generated ReportLab
--   PDFs in their own prefix of the private inspection-reports bucket even when
--   no service-role key is used.
-- =============================================================================

drop policy if exists "Owners can upload reports into their own prefix" on storage.objects;
create policy "Owners can upload reports into their own prefix"
on storage.objects for insert
to authenticated
with check (
    bucket_id = 'inspection-reports'
    and (auth.uid()::text = (storage.foldername(name))[1] or public.is_admin())
);

drop policy if exists "Owners can overwrite reports in their own prefix" on storage.objects;
create policy "Owners can overwrite reports in their own prefix"
on storage.objects for update
to authenticated
using (
    bucket_id = 'inspection-reports'
    and (auth.uid()::text = (storage.foldername(name))[1] or public.is_admin())
);
