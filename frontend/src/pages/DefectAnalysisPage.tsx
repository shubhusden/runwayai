import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Info, Loader2, PenSquare, RefreshCw, ScanSearch, ShieldAlert } from 'lucide-react'

import { CategoryFilter, applyFilter, defaultFilter } from '../components/CategoryFilter'
import type { DefectFilterState } from '../components/CategoryFilter'
import { DefectCanvas } from '../components/DefectCanvas'
import type { NormBox } from '../components/DefectCanvas'
import { DemoBanner } from '../components/DetectionOverlay'
import { DefectInspector } from '../components/DefectInspector'
import { QualityChart } from '../components/QualityChart'
import { CATEGORY_LABELS, CATEGORY_ORDER } from '../components/defectStyles'
import { severityFootnote } from '../components/SeverityBadge'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type {
  Defect,
  DefectCategory,
  Inspection,
  InspectionDetail,
  QualitySummary,
  ReviewStatus,
  SeverityLevel,
} from '../types/api'

const SEVERITY_RANK: Record<Defect['severity'], number> = { critical: 0, high: 1, medium: 2, low: 3, unassessed: 4 }

/**
 * 'detector': detector output first (by confidence), then inspector-added missed boxes.
 * 'severity': most severe first (by level, then rule score). Numbering follows the order.
 */
function orderDefects(defects: Defect[], by: 'detector' | 'severity'): Defect[] {
  const rank = (d: Defect) => (d.detection_source === 'manual' ? 1 : 0)
  return [...defects].sort(
    (a, b) =>
      (by === 'severity'
        ? SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity] ||
          (b.severity_score ?? -1) - (a.severity_score ?? -1)
        : 0) ||
      rank(a) - rank(b) ||
      (b.confidence_score ?? -1) - (a.confidence_score ?? -1) ||
      (a.created_at ?? '').localeCompare(b.created_at ?? '') ||
      a.id.localeCompare(b.id),
  )
}

export function DefectAnalysisPage() {
  const { inspectionId } = useParams<{ inspectionId?: string }>()
  const [search, setSearch] = useSearchParams()
  const navigate = useNavigate()
  const { user, profile } = useAuth()

  const [inspections, setInspections] = useState<Inspection[]>([])
  const [inspection, setInspection] = useState<InspectionDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [filter, setFilter] = useState<DefectFilterState>(defaultFilter)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focus, setFocus] = useState<{ id: string; nonce: number } | null>(null)
  const [view, setView] = useState<'original' | 'annotated'>('original')
  const [drawMode, setDrawMode] = useState(false)
  const [pendingBox, setPendingBox] = useState<NormBox | null>(null)
  const [newCategory, setNewCategory] = useState<DefectCategory>('surface_crack')
  const [newNote, setNewNote] = useState('')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [sortBy, setSortBy] = useState<'detector' | 'severity'>('detector')
  const [reassessing, setReassessing] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)

  const [quality, setQuality] = useState<QualitySummary | null>(null)
  const [qualityScope, setQualityScope] = useState<'inspection' | 'all'>('inspection')
  const [modelVersion, setModelVersion] = useState('')

  useEffect(() => {
    api
      .listInspections()
      .then(setInspections)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load inspections'))
  }, [])

  const loadInspection = useCallback(async () => {
    if (!inspectionId) {
      setInspection(null)
      return
    }
    setLoading(true)
    setError(null)
    try {
      setInspection(await api.getInspection(inspectionId))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load inspection')
    } finally {
      setLoading(false)
    }
  }, [inspectionId])

  useEffect(() => {
    loadInspection()
  }, [loadInspection])

  /** Reload without the spinner: reviews rescore the image's other defects (clusters). */
  const refreshInspection = useCallback(async () => {
    if (!inspectionId) return
    try {
      setInspection(await api.getInspection(inspectionId))
    } catch {
      // keep what is shown
    }
  }, [inspectionId])

  const [refreshedIds, setRefreshedIds] = useState<Set<string>>(new Set())
  const refreshSignedUrls = useCallback(
    async (imgId: string) => {
      if (!inspectionId || refreshedIds.has(imgId)) return
      setRefreshedIds((prev) => new Set(prev).add(imgId))
      try {
        const fresh = await api.refreshImageSignedUrls(inspectionId, imgId)
        setInspection((prev) =>
          prev
            ? {
                ...prev,
                images: prev.images.map((img) =>
                  img.id === imgId
                    ? {
                        ...img,
                        original_signed_url: fresh.original_signed_url ?? img.original_signed_url,
                        annotated_signed_url: fresh.annotated_signed_url ?? img.annotated_signed_url,
                        signed_url_expires_at: fresh.expires_at,
                      }
                    : img,
                ),
              }
            : prev,
        )
      } catch {
        // leave current URL as-is
      }
    },
    [inspectionId, refreshedIds],
  )

  const loadQuality = useCallback(async () => {
    try {
      setQuality(
        await api.getQualitySummary({
          inspection_id: qualityScope === 'inspection' ? inspectionId : undefined,
          model_version: modelVersion || undefined,
        }),
      )
    } catch {
      setQuality(null)
    }
  }, [qualityScope, inspectionId, modelVersion])

  useEffect(() => {
    loadQuality()
  }, [loadQuality])

  const analyzedImages = useMemo(
    () => (inspection?.images ?? []).filter((i) => i.analyzed_at),
    [inspection],
  )
  const imageId = search.get('image') ?? analyzedImages[0]?.id ?? null
  const image = analyzedImages.find((i) => i.id === imageId) ?? analyzedImages[0] ?? null

  const ordered = useMemo(() => orderDefects(image?.defects ?? [], sortBy), [image, sortBy])
  const numbers = useMemo(() => new Map(ordered.map((d, i) => [d.id, i + 1])), [ordered])
  const visible = useMemo(() => applyFilter(ordered, filter), [ordered, filter])

  const isDemo = image?.inference_mode === 'demo'
  const canReview = Boolean(inspection) && (inspection?.user_id === user?.id || profile?.role === 'admin')

  useEffect(() => {
    setSelectedId(null)
    setDrawMode(false)
    setPendingBox(null)
    setView('original')
  }, [image?.id])

  const replaceDefect = (updated: Defect | null, removedId?: string) => {
    setInspection((prev) => {
      if (!prev) return prev
      return {
        ...prev,
        images: prev.images.map((img) => {
          if (!image || img.id !== image.id) return img
          let defects = (img.defects ?? []).filter((d) => d.id !== removedId)
          if (updated) {
            defects = defects.some((d) => d.id === updated.id)
              ? defects.map((d) => (d.id === updated.id ? updated : d))
              : [...defects, updated]
          }
          return { ...img, defects }
        }),
      }
    })
  }

  const handleReview = async (d: Defect, status: ReviewStatus) => {
    if (!inspectionId) return
    setBusyId(d.id)
    setError(null)
    try {
      replaceDefect(await api.reviewDefect(inspectionId, d.id, status))
      loadQuality()
      refreshInspection()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Review failed')
    } finally {
      setBusyId(null)
    }
  }

  const handleDeleteMissed = async (d: Defect) => {
    if (!inspectionId || !window.confirm('Remove this missed-defect box?')) return
    setBusyId(d.id)
    try {
      await api.deleteMissedDefect(inspectionId, d.id)
      replaceDefect(null, d.id)
      if (selectedId === d.id) setSelectedId(null)
      loadQuality()
      refreshInspection()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed')
    } finally {
      setBusyId(null)
    }
  }

  const handleOverride = async (d: Defect, level: SeverityLevel | null, note?: string) => {
    if (!inspectionId) return
    setBusyId(d.id)
    setError(null)
    try {
      replaceDefect(await api.overrideSeverity(inspectionId, d.id, level, note))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Severity override failed')
    } finally {
      setBusyId(null)
    }
  }

  const handleReassess = async () => {
    if (!inspectionId) return
    setReassessing(true)
    setError(null)
    setNotice(null)
    try {
      const r = await api.reassessSeverity(inspectionId)
      setNotice(
        `Severity rescored with ${r.criteria_version}${r.is_verified_criteria ? ' (verified)' : ' (preliminary)'}: ` +
          `${r.assessed} assessed, ${r.updated} changed, ${r.skipped_overrides} inspector override(s) kept.`,
      )
      await refreshInspection()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reassessment failed')
    } finally {
      setReassessing(false)
    }
  }

  const saveMissed = async () => {
    if (!inspectionId || !image || !pendingBox) return
    setBusyId('new')
    setError(null)
    try {
      const created = await api.addMissedDefect(inspectionId, image.id, {
        defect_category: newCategory,
        ...pendingBox,
        review_note: newNote.trim() || undefined,
      })
      replaceDefect(created)
      setSelectedId(created.id)
      setPendingBox(null)
      setNewNote('')
      setDrawMode(false)
      loadQuality()
      refreshInspection()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save the missed defect')
    } finally {
      setBusyId(null)
    }
  }

  const analyzedInspections = inspections.filter((i) => i.status === 'analyzed' || i.id === inspectionId)

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-xl font-semibold text-slate-100">Defect Analysis</h1>
          <p className="text-xs text-slate-400">
            Inspect detections, filter by category, confirm or reject them, and record defects the detector missed.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={inspectionId ?? ''}
            onChange={(e) => navigate(e.target.value ? `/analysis/${e.target.value}` : '/analysis')}
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
            aria-label="Inspection"
          >
            <option value="">Select an analyzed inspection…</option>
            {analyzedInspections.map((i) => (
              <option key={i.id} value={i.id}>
                {i.inspection_date} · {i.airport_name} · {i.runway_identifier} · {i.runway_section}
              </option>
            ))}
          </select>
          {inspectionId && canReview && (
            <button
              type="button"
              onClick={handleReassess}
              disabled={reassessing}
              title="Rescore every defect with the severity criteria now in force (inspector overrides are kept)"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${reassessing ? 'animate-spin' : ''}`} /> Reassess severity
            </button>
          )}
          <Link
            to="/severity"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
          >
            <ShieldAlert className="h-3.5 w-3.5" /> Severity dashboard
          </Link>
          {inspectionId && (
            <Link
              to={`/inspections/${inspectionId}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Inspection
            </Link>
          )}
        </div>
      </div>

      {notice && (
        <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-3 text-xs text-sky-200">{notice}</div>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-200">{error}</div>
      )}

      {!inspectionId && (
        <p className="rounded-xl border border-dashed border-slate-800 py-10 text-center text-xs text-slate-500">
          Pick an inspection above. Only inspections with AI analysis results are listed; run the analysis from
          the inspection page first.
        </p>
      )}

      {loading && (
        <p className="flex items-center justify-center gap-2 py-10 text-xs text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading inspection…
        </p>
      )}

      {inspection && !loading && analyzedImages.length === 0 && (
        <p className="rounded-xl border border-dashed border-slate-800 py-10 text-center text-xs text-slate-500">
          No analyzed images in this inspection yet.{' '}
          <Link to={`/inspections/${inspection.id}`} className="text-sky-400 hover:underline">
            Run AI analysis
          </Link>
          .
        </p>
      )}

      {inspection && image && (
        <>
          {analyzedImages.length > 1 && (
            <div className="flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label="Images">
              {analyzedImages.map((img) => (
                <button
                  key={img.id}
                  type="button"
                  role="tab"
                  aria-selected={img.id === image.id}
                  onClick={() => setSearch({ image: img.id })}
                  className={`shrink-0 overflow-hidden rounded-lg border text-left ${
                    img.id === image.id ? 'border-sky-500' : 'border-slate-800 hover:border-slate-600'
                  }`}
                >
                  {img.original_signed_url ? (
                    <img src={img.original_signed_url} alt="" className="h-14 w-24 object-cover" />
                  ) : (
                    <div className="h-14 w-24 bg-slate-900" />
                  )}
                  <div className="w-24 truncate px-1.5 py-0.5 text-[10px] text-slate-300">
                    {img.original_filename} · {img.defects?.length ?? 0}
                  </div>
                </button>
              ))}
            </div>
          )}

          {isDemo && <DemoBanner />}

          <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
            <CategoryFilter defects={ordered} value={filter} onChange={setFilter} />
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <div className="space-y-3 xl:col-span-8">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="inline-flex rounded-lg border border-slate-700 p-0.5 text-[11px]">
                  {(['original', 'annotated'] as const).map((v) => (
                    <button
                      key={v}
                      type="button"
                      disabled={v === 'annotated' && !image.annotated_signed_url}
                      onClick={() => setView(v)}
                      className={`rounded-md px-2.5 py-1 ${
                        view === v ? 'bg-slate-700 text-slate-100' : 'text-slate-400 hover:text-slate-200'
                      } disabled:opacity-40`}
                    >
                      {v === 'original' ? 'Original + boxes' : 'Server-annotated'}
                    </button>
                  ))}
                </div>
                <span className="font-mono text-[11px] text-slate-400">
                  {image.original_filename} · {image.inference_mode === 'demo' ? 'DEMO' : 'YOLO'}{' '}
                  {image.model_version ?? ''} · showing {visible.length}/{ordered.length}
                </span>
                {canReview && !isDemo && (
                  <button
                    type="button"
                    onClick={() => {
                      setDrawMode((m) => !m)
                      setPendingBox(null)
                    }}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
                      drawMode
                        ? 'bg-emerald-500 text-slate-950'
                        : 'border border-emerald-500/50 text-emerald-300 hover:bg-emerald-500/10'
                    }`}
                  >
                    <PenSquare className="h-3.5 w-3.5" />
                    {drawMode ? 'Cancel drawing' : 'Mark missed defect'}
                  </button>
                )}
              </div>

              {image.original_signed_url ? (
                <DefectCanvas
                  imageUrl={
                    view === 'annotated' && image.annotated_signed_url
                      ? image.annotated_signed_url
                      : image.original_signed_url
                  }
                  onImageError={() => refreshSignedUrls(image.id)}
                  alt={image.original_filename}
                  defects={visible}
                  numbers={numbers}
                  selectedId={selectedId}
                  onSelect={setSelectedId}
                  focus={focus}
                  drawMode={drawMode}
                  onDrawn={setPendingBox}
                  hideBoxes={view === 'annotated'}
                />
              ) : (
                <p className="py-10 text-center text-xs text-slate-500">Signed URL unavailable.</p>
              )}

              {pendingBox && (
                <div className="flex flex-wrap items-end gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/5 p-3 text-xs">
                  <label className="space-y-1">
                    <span className="block text-[11px] text-slate-400">Missed defect category</span>
                    <select
                      value={newCategory}
                      onChange={(e) => setNewCategory(e.target.value as DefectCategory)}
                      className="rounded-lg border border-slate-700 bg-[#070D19] px-2 py-1.5 text-slate-100"
                    >
                      {CATEGORY_ORDER.map((c) => (
                        <option key={c} value={c}>
                          {CATEGORY_LABELS[c]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="min-w-[200px] flex-1 space-y-1">
                    <span className="block text-[11px] text-slate-400">Note (optional)</span>
                    <input
                      value={newNote}
                      maxLength={1000}
                      onChange={(e) => setNewNote(e.target.value)}
                      placeholder="e.g. small bolt near centreline"
                      className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-2 py-1.5 text-slate-100"
                    />
                  </label>
                  <button
                    type="button"
                    onClick={saveMissed}
                    disabled={busyId === 'new'}
                    className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                  >
                    {busyId === 'new' ? 'Saving…' : 'Save missed defect'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingBox(null)}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-300 hover:bg-slate-800"
                  >
                    Discard
                  </button>
                </div>
              )}
            </div>

            <div className="space-y-2 xl:col-span-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-100">Detected Defects Inspector</h2>
                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as 'detector' | 'severity')}
                  className="rounded border border-slate-700 bg-[#070D19] px-1.5 py-1 text-[11px] text-slate-200"
                  aria-label="Sort defects"
                >
                  <option value="detector">Sort: detector order</option>
                  <option value="severity">Sort: most severe first</option>
                </select>
              </div>
              <p className="text-[10px] text-slate-500">
                Select a defect to see why it got its severity. {severityFootnote(false)}
              </p>
              <DefectInspector
                defects={visible}
                numbers={numbers}
                selectedId={selectedId}
                onSelect={setSelectedId}
                onFocus={(id) => {
                  setSelectedId(id)
                  setFocus({ id, nonce: Date.now() })
                }}
                canReview={canReview}
                busyId={busyId}
                onReview={handleReview}
                onDeleteMissed={handleDeleteMissed}
                onOverrideSeverity={handleOverride}
              />
            </div>
          </div>
        </>
      )}

      <section className="space-y-3 rounded-xl border border-slate-800 bg-[#0F172A] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <ScanSearch className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-slate-100">False positive / false negative review</h2>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <div className="inline-flex rounded-lg border border-slate-700 p-0.5">
              {(['inspection', 'all'] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  disabled={s === 'inspection' && !inspectionId}
                  onClick={() => setQualityScope(s)}
                  className={`rounded-md px-2.5 py-1 ${
                    qualityScope === s ? 'bg-slate-700 text-slate-100' : 'text-slate-400'
                  } disabled:opacity-40`}
                >
                  {s === 'inspection' ? 'This inspection' : 'All inspections'}
                </button>
              ))}
            </div>
            <select
              value={modelVersion}
              onChange={(e) => setModelVersion(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#070D19] px-2 py-1 text-slate-100"
              aria-label="Model version"
            >
              <option value="">All model versions</option>
              {(quality?.model_versions ?? []).map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </div>
        </div>

        {quality ? (
          <>
            <QualityChart categories={quality.categories} />
            <p className="flex items-start gap-1.5 text-[11px] text-slate-400">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>
                *{quality.note}{' '}
                {quality.reviewed_fraction !== null &&
                  `Reviewed: ${Math.round(quality.reviewed_fraction * 100)}% of detections.`}{' '}
                Demo output is excluded.
              </span>
            </p>
          </>
        ) : (
          <p className="text-[11px] text-slate-500">Review statistics unavailable.</p>
        )}
      </section>
    </div>
  )
}
