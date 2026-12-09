-- =============================================================================
-- RunwayAI Phase 4: human review of detections (field FP/FN analysis)
-- License: GNU AGPL-3.0
--
-- * detection_source: 'model' (trained YOLO), 'demo' (labelled heuristic) or
--   'manual' (a defect the inspector drew because the model MISSED it, i.e. a
--   false negative). Existing rows are backfilled from is_demo.
-- * review_status: 'pending' | 'confirmed' (true positive) | 'false_positive'.
--   Manual rows are inspector-asserted, so they are always 'confirmed'.
-- * reviewed_by / reviewed_at / review_note: who decided, when and why.
-- * inspection_images.analysis_params: thresholds, tiling, TTA used for the
--   stored analysis, so results can be reproduced and compared.
--
-- RLS is unchanged: the 0002 policy already lets only the inspection owner or
-- an admin insert/update/delete defects, and every authenticated user read them.
-- =============================================================================

alter table public.defects add column if not exists detection_source text not null default 'model';
update public.defects set detection_source = 'demo' where is_demo and detection_source <> 'demo';

alter table public.defects drop constraint if exists defects_detection_source_check;
alter table public.defects
    add constraint defects_detection_source_check
    check (detection_source in ('model', 'demo', 'manual'));

-- is_demo and detection_source must agree, so neither can be used to pass demo
-- output off as a model result.
alter table public.defects drop constraint if exists defects_demo_source_consistent;
alter table public.defects
    add constraint defects_demo_source_consistent
    check (is_demo = (detection_source = 'demo'));

-- A manual (missed-defect) row has no model behind it: no confidence, no model version.
alter table public.defects drop constraint if exists defects_manual_has_no_model_output;
alter table public.defects
    add constraint defects_manual_has_no_model_output
    check (detection_source <> 'manual' or (confidence_score is null and model_version is null));

alter table public.defects add column if not exists review_status text not null default 'pending';
alter table public.defects drop constraint if exists defects_review_status_check;
alter table public.defects
    add constraint defects_review_status_check
    check (review_status in ('pending', 'confirmed', 'false_positive'));

alter table public.defects drop constraint if exists defects_manual_is_confirmed;
alter table public.defects
    add constraint defects_manual_is_confirmed
    check (detection_source <> 'manual' or review_status = 'confirmed');

alter table public.defects add column if not exists reviewed_by uuid null references public.profiles (id) on delete set null;
alter table public.defects add column if not exists reviewed_at timestamptz null;
alter table public.defects add column if not exists review_note text null;

alter table public.defects drop constraint if exists defects_review_note_length;
alter table public.defects
    add constraint defects_review_note_length
    check (review_note is null or char_length(review_note) <= 1000);

create index if not exists idx_defects_review_status on public.defects (review_status);
create index if not exists idx_defects_detection_source on public.defects (detection_source);
create index if not exists idx_defects_model_version on public.defects (model_version);

alter table public.inspection_images add column if not exists analysis_params jsonb null;
