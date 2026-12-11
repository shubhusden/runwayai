import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, GitCompare, Loader2, ShieldAlert, Trash2 } from 'lucide-react'

import { CATEGORY_LABELS } from '../components/defectStyles'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type {
  AlignmentStatus,
  Inspection,
  InspectionComparison,
  InspectionDetail,
} from '../types/api'

const ALIGNMENT_BADGE: Record<AlignmentStatus, { label: string; cls: string }> = {
  aligned: {
    label: 'ALIGNED (RANSAC)',
    cls: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200',
  },
  uncertain: {
    label: 'UNCERTAIN ALIGNMENT',
    cls: 'border-amber-500/40 bg-amber-500/10 text-amber-200',
  },
  unreliable: {
    label: 'UNRELIABLE ALIGNMENT',
    cls: 'border-red-500/40 bg-red-500/10 text-red-200',
  },
  unavailable: {
    label: 'ALIGNMENT UNAVAILABLE',
    cls: 'border-slate-700 bg-slate-800/70 text-slate-300',
  },
}

export function ComparisonsPage() {
  const { user, profile } = useAuth()
  const canWrite = Boolean(profile && profile.role !== 'viewer')

  const [inspections, setInspections] = useState<Inspection[]>([])
  const [comparisons, setComparisons] = useState<InspectionComparison[]>([])
  const [selected, setSelected] = useState<InspectionComparison | null>(null)

  const [prevId, setPrevId] = useState('')
  const [currId, setCurrId] = useState('')
  const [prevDetail, setPrevDetail] = useState<InspectionDetail | null>(null)
  const [currDetail, setCurrDetail] = useState<InspectionDetail | null>(null)
  const [prevImgId, setPrevImgId] = useState('')
  const [currImgId, setCurrImgId] = useState('')
  const [method, setMethod] = useState<'auto' | 'orb' | 'akaze'>('auto')

  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [inspRows, compRows] = await Promise.all([api.listInspections(), api.listComparisons()])
      setInspections(inspRows)
      setComparisons(compRows)
      if (compRows.length > 0 && !selected) {
        setSelected(compRows[0])
      }
      if (inspRows.length >= 2 && !prevId && !currId) {
        setCurrId(inspRows[0].id)
        setPrevId(inspRows[1].id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load historical comparisons')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  useEffect(() => {
    if (!prevId) {
      setPrevDetail(null)
      setPrevImgId('')
      return
    }
    api
      .getInspection(prevId)
      .then((d) => {
        setPrevDetail(d)
        setPrevImgId(d.images[0]?.id ?? '')
      })
      .catch(() => setPrevDetail(null))
  }, [prevId])

  useEffect(() => {
    if (!currId) {
      setCurrDetail(null)
      setCurrImgId('')
      return
    }
    api
      .getInspection(currId)
      .then((d) => {
        setCurrDetail(d)
        setCurrImgId(d.images[0]?.id ?? '')
      })
      .catch(() => setCurrDetail(null))
  }, [currId])

  const handleRunComparison = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!prevId || !currId) return
    setSubmitting(true)
    setError(null)
    try {
      const created = await api.createComparison({
        previous_inspection_id: prevId,
        current_inspection_id: currId,
        previous_image_id: prevImgId || undefined,
        current_image_id: currImgId || undefined,
        method,
      })
      setSelected(created)
      setComparisons((prev) => [created, ...prev.filter((c) => c.id !== created.id)])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Comparison failed')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (id: string) => {
    if (!window.confirm('Delete this saved comparison?')) return
    setError(null)
    try {
      await api.deleteComparison(id)
      setComparisons((prev) => prev.filter((c) => c.id !== id))
      if (selected?.id === id) setSelected(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete comparison')
    }
  }

  const alignmentBadge = useMemo(
    () => (selected ? ALIGNMENT_BADGE[selected.alignment.alignment_status] : null),
    [selected],
  )

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">Historical Inspection Comparison</h1>
        <p className="text-sm text-slate-400">
          Cross-date runway comparison with OpenCV ORB/AKAZE + RANSAC alignment validation and explicit uncertainty reporting.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          {error}
        </div>
      )}

      {canWrite && (
        <form
          onSubmit={handleRunComparison}
          className="space-y-4 rounded-xl border border-slate-800 bg-[#0F172A] p-5"
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
            <div className="xl:col-span-2">
              <label className="mb-1 block text-xs text-slate-400">Baseline Inspection (Date A)</label>
              <select
                value={prevId}
                onChange={(e) => setPrevId(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
              >
                <option value="">Select baseline inspection...</option>
                {inspections.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.inspection_date} · {i.airport_code || i.airport_name} · {i.runway_identifier} · {i.runway_section}
                  </option>
                ))}
              </select>
              {prevDetail && prevDetail.images.length > 1 && (
                <select
                  value={prevImgId}
                  onChange={(e) => setPrevImgId(e.target.value)}
                  className="mt-2 w-full rounded-lg border border-slate-800 bg-[#070D19] px-2.5 py-1.5 text-[11px] text-slate-300"
                >
                  {prevDetail.images.map((img) => (
                    <option key={img.id} value={img.id}>
                      Baseline image: {img.original_filename}
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="xl:col-span-2">
              <label className="mb-1 block text-xs text-slate-400">Current Inspection (Date B)</label>
              <select
                value={currId}
                onChange={(e) => setCurrId(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
              >
                <option value="">Select current inspection...</option>
                {inspections.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.inspection_date} · {i.airport_code || i.airport_name} · {i.runway_identifier} · {i.runway_section}
                  </option>
                ))}
              </select>
              {currDetail && currDetail.images.length > 1 && (
                <select
                  value={currImgId}
                  onChange={(e) => setCurrImgId(e.target.value)}
                  className="mt-2 w-full rounded-lg border border-slate-800 bg-[#070D19] px-2.5 py-1.5 text-[11px] text-slate-300"
                >
                  {currDetail.images.map((img) => (
                    <option key={img.id} value={img.id}>
                      Current image: {img.original_filename}
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="flex flex-col justify-between gap-2">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Matcher</label>
                <select
                  value={method}
                  onChange={(e) => setMethod(e.target.value as 'auto' | 'orb' | 'akaze')}
                  className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
                >
                  <option value="auto">Auto (ORB / fallback)</option>
                  <option value="orb">ORB</option>
                  <option value="akaze">AKAZE / SIFT</option>
                </select>
              </div>
              <button
                type="submit"
                disabled={submitting || !prevId || !currId || prevId === currId}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
              >
                {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <GitCompare className="h-3.5 w-3.5" />}
                {submitting ? 'Comparing...' : 'Run Comparison'}
              </button>
            </div>
          </div>
          {prevId && currId && prevId === currId && (
            <p className="text-xs text-amber-300">Select two different inspections to compare.</p>
          )}
        </form>
      )}

      {selected && alignmentBadge && (
        <div className="space-y-5">
          {/* Alignment Quality & Uncertainty Banner */}
          <div className={`rounded-xl border p-4 text-xs ${alignmentBadge.cls}`}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2 font-mono font-semibold">
                {selected.alignment.alignment_status === 'aligned' ? (
                  <CheckCircle2 className="h-4 w-4" />
                ) : (
                  <ShieldAlert className="h-4 w-4" />
                )}
                <span>{alignmentBadge.label}</span>
                <span className="opacity-75">· method: {selected.alignment.method.toUpperCase()}</span>
              </div>
              <div className="flex flex-wrap gap-3 font-mono text-[11px]">
                <span>Matches: {selected.alignment.good_matches}</span>
                <span>
                  Inliers: {selected.alignment.inlier_count} ({Math.round(selected.alignment.inlier_ratio * 100)}%)
                </span>
                {selected.alignment.reprojection_error_px != null && (
                  <span>Reproj Err: {selected.alignment.reprojection_error_px}px</span>
                )}
                {selected.alignment.luminance_delta != null && (
                  <span>Luminance Δ: {selected.alignment.luminance_delta}</span>
                )}
              </div>
            </div>
            {selected.alignment.uncertainty_notice && (
              <p className="mt-2">{selected.alignment.uncertainty_notice}</p>
            )}
            {(selected.alignment.warnings.length > 0 || selected.summary_notes.length > 0) && (
              <ul className="mt-2 list-disc space-y-0.5 pl-4 opacity-90">
                {[...selected.alignment.warnings, ...selected.summary_notes].map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            )}
          </div>

          {/* Side-by-side Baseline vs Current Imagery */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
              <p className="mb-2 font-mono text-xs text-slate-300">
                Baseline · {selected.previous_inspection_date || '—'} · {selected.previous_section || '—'}
              </p>
              {selected.previous_signed_url ? (
                <img
                  src={selected.previous_signed_url}
                  alt="Baseline runway capture"
                  className="max-h-72 w-full rounded-lg bg-black object-contain"
                />
              ) : (
                <div className="flex h-48 items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
                  No baseline image available
                </div>
              )}
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
              <p className="mb-2 font-mono text-xs text-slate-300">
                Current · {selected.current_inspection_date || '—'} · {selected.current_section || '—'}
              </p>
              {selected.current_signed_url ? (
                <img
                  src={selected.current_signed_url}
                  alt="Current runway capture"
                  className="max-h-72 w-full rounded-lg bg-black object-contain"
                />
              ) : (
                <div className="flex h-48 items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
                  No current image available
                </div>
              )}
            </div>
          </div>

          {/* Matched Candidate Pairs & Category Deltas */}
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-100">
                Matched Candidate Defect Pairs ({selected.matched_pairs.length})
              </h2>
              {selected.matched_pairs.length === 0 ? (
                <p className="text-xs text-slate-400">
                  No 1:1 projected matches found (unmatched baseline: {selected.unmatched_baseline_count}, unmatched current:{' '}
                  {selected.unmatched_current_count}).
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 font-medium">Category</th>
                        <th className="py-2 font-medium">IoU</th>
                        <th className="py-2 font-medium">Area % (A → B)</th>
                        <th className="py-2 font-medium">Severity</th>
                        <th className="py-2 font-medium">Trend</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {selected.matched_pairs.map((p) => (
                        <tr key={`${p.baseline_defect_id}-${p.current_defect_id}`}>
                          <td className="py-2 text-slate-100">{CATEGORY_LABELS[p.defect_category]}</td>
                          <td className="py-2 font-mono text-slate-300">{p.iou.toFixed(2)}</td>
                          <td className="py-2 font-mono text-slate-300">
                            {p.baseline_area_ratio != null ? `${(p.baseline_area_ratio * 100).toFixed(2)}%` : '—'} →{' '}
                            {p.current_area_ratio != null ? `${(p.current_area_ratio * 100).toFixed(2)}%` : '—'}
                            {p.area_delta_pct != null && (
                              <span className="ml-1 text-[11px] text-slate-400">
                                ({p.area_delta_pct >= 0 ? '+' : ''}
                                {p.area_delta_pct}%)
                              </span>
                            )}
                          </td>
                          <td className="py-2 font-mono text-[11px] text-slate-300">
                            {p.baseline_severity} → {p.current_severity}
                          </td>
                          <td className="py-2 font-mono text-[11px] uppercase">
                            <span
                              className={
                                p.progression === 'worsened'
                                  ? 'text-red-300'
                                  : p.progression === 'improved'
                                    ? 'text-emerald-300'
                                    : 'text-slate-300'
                              }
                            >
                              {p.progression}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-100">Category Count &amp; Area Deltas</h2>
              {selected.category_deltas.length === 0 ? (
                <p className="text-xs text-slate-400">No live defects recorded in either inspection.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 font-medium">Category</th>
                        <th className="py-2 font-medium">Count (A → B)</th>
                        <th className="py-2 font-medium">Δ Count</th>
                        <th className="py-2 font-medium">Δ Area Share</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {selected.category_deltas.map((c) => (
                        <tr key={c.defect_category}>
                          <td className="py-2 text-slate-100">{CATEGORY_LABELS[c.defect_category]}</td>
                          <td className="py-2 font-mono text-slate-300">
                            {c.baseline_count} → {c.current_count}
                          </td>
                          <td className="py-2 font-mono text-slate-200">
                            {c.count_delta >= 0 ? `+${c.count_delta}` : c.count_delta}
                          </td>
                          <td className="py-2 font-mono text-slate-300">
                            {c.area_ratio_delta >= 0 ? '+' : ''}
                            {(c.area_ratio_delta * 100).toFixed(2)}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Saved Comparisons Archive */}
      <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-100">Saved Comparisons ({comparisons.length})</h2>
        {loading ? (
          <p className="py-6 text-center text-xs text-slate-400">Loading comparisons...</p>
        ) : comparisons.length === 0 ? (
          <div className="flex items-center justify-center gap-2 rounded-lg border border-dashed border-slate-800 py-8 text-xs text-slate-500">
            <AlertTriangle className="h-4 w-4" /> No saved comparisons yet. Select two inspections above to run one.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 font-medium">Airfield / Runway</th>
                  <th className="py-2 font-medium">Dates (A → B)</th>
                  <th className="py-2 font-medium">Alignment</th>
                  <th className="py-2 font-medium">Matched Pairs</th>
                  <th className="py-2 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {comparisons.map((c) => {
                  const canDelete = c.created_by === user?.id || profile?.role === 'admin'
                  return (
                    <tr key={c.id} className={selected?.id === c.id ? 'bg-sky-500/10' : 'hover:bg-slate-800/30'}>
                      <td className="py-2.5 text-slate-100">
                        {c.airport_code ? `${c.airport_code} · ` : ''}
                        {c.airport_name || 'Unknown'} ·{' '}
                        <span className="font-mono text-sky-300">{c.runway_identifier || '—'}</span>
                      </td>
                      <td className="py-2.5 font-mono text-slate-300">
                        {c.previous_inspection_date || '—'} → {c.current_inspection_date || '—'}
                      </td>
                      <td className="py-2.5 font-mono text-[11px] uppercase text-slate-200">
                        {c.alignment.alignment_status} ({Math.round(c.alignment.inlier_ratio * 100)}%)
                      </td>
                      <td className="py-2.5 font-mono text-slate-300">{c.matched_pairs.length}</td>
                      <td className="py-2.5 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setSelected(c)}
                            className="rounded border border-slate-700 px-2.5 py-1 text-slate-200 hover:border-sky-500/50 hover:text-sky-300"
                          >
                            View
                          </button>
                          {canDelete && (
                            <button
                              type="button"
                              onClick={() => handleDelete(c.id)}
                              className="rounded border border-slate-700 p-1 text-slate-400 hover:border-red-500/50 hover:text-red-300"
                              aria-label="Delete comparison"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
