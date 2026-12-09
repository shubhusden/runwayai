import { Check, Crosshair, Loader2, RotateCcw, Trash2, X } from 'lucide-react'

import type { Defect, ReviewStatus, SeverityLevel } from '../types/api'
import { SeverityBadge } from './SeverityBadge'
import { SeverityBreakdown } from './SeverityBreakdown'
import { CATEGORY_COLORS, REVIEW_LABELS, confidenceText, defectTitle } from './defectStyles'

const REVIEW_BADGE: Record<ReviewStatus, string> = {
  pending: 'border-slate-600 text-slate-300',
  confirmed: 'border-emerald-500/60 text-emerald-300',
  false_positive: 'border-red-500/60 text-red-300',
}

/** List of the visible defects with review actions (confirm / false positive / zoom to). */
export function DefectInspector({
  defects,
  numbers,
  selectedId,
  onSelect,
  onFocus,
  canReview,
  busyId,
  onReview,
  onDeleteMissed,
  onOverrideSeverity,
}: {
  defects: Defect[]
  numbers: Map<string, number>
  selectedId: string | null
  onSelect: (id: string | null) => void
  onFocus: (id: string) => void
  canReview: boolean
  busyId: string | null
  onReview: (d: Defect, status: ReviewStatus) => void
  onDeleteMissed: (d: Defect) => void
  onOverrideSeverity: (d: Defect, level: SeverityLevel | null, note?: string) => void
}) {
  if (defects.length === 0) {
    return (
      <p className="rounded-lg border border-dashed border-slate-800 py-6 text-center text-[11px] text-slate-500">
        No defects match the current filters.
      </p>
    )
  }

  return (
    <ul className="max-h-[560px] space-y-1.5 overflow-y-auto pr-1">
      {defects.map((d) => {
        const selected = d.id === selectedId
        const manual = d.detection_source === 'manual'
        const busy = busyId === d.id
        const b = d.bounding_box
        return (
          <li
            key={d.id}
            onClick={() => onSelect(selected ? null : d.id)}
            className={`cursor-pointer rounded-lg border p-2.5 text-[11px] ${
              selected ? 'border-sky-500/70 bg-sky-500/5' : 'border-slate-800 hover:border-slate-700'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 font-medium text-slate-100">
                <span className="h-2.5 w-2.5 rounded-sm" style={{ background: CATEGORY_COLORS[d.defect_category] }} />
                #{numbers.get(d.id)} {defectTitle(d)}
                {d.is_demo && <span className="font-mono text-amber-300">DEMO</span>}
              </span>
              <span className={`rounded-full border px-2 py-0.5 ${REVIEW_BADGE[d.review_status]}`}>
                {manual ? 'Missed · added by inspector' : REVIEW_LABELS[d.review_status]}
              </span>
            </div>
            <div className="mt-1.5">
              <SeverityBadge
                severity={d.severity}
                verified={d.is_verified_criteria}
                source={d.severity_source}
                score={d.severity_score}
                title={d.severity_rationale}
              />
            </div>
            <div className="mt-1 space-y-0.5 font-mono text-slate-400">
              <div>
                {confidenceText(d)} · {((d.measured_dimensions?.area_ratio ?? 0) * 100).toFixed(2)}% of frame
              </div>
              {b.x2 > 0 && (
                <div>
                  box px [{Math.round(b.x1)}, {Math.round(b.y1)}, {Math.round(b.x2)}, {Math.round(b.y2)}]
                </div>
              )}
              {d.review_note && <div className="font-sans text-slate-300">“{d.review_note}”</div>}
            </div>

            {selected && (
              <div className="mt-2">
                <SeverityBreakdown
                  key={`${d.id}-${d.severity}-${d.severity_source}`}
                  defect={d}
                  canOverride={canReview}
                  busy={busy}
                  onOverride={(level, note) => onOverrideSeverity(d, level, note)}
                />
              </div>
            )}

            <div className="mt-2 flex flex-wrap items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
              <button
                type="button"
                onClick={() => onFocus(d.id)}
                className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-slate-300 hover:bg-slate-800"
              >
                <Crosshair className="h-3 w-3" /> Zoom to
              </button>
              {canReview && !manual && !d.is_demo && (
                <>
                  <button
                    type="button"
                    disabled={busy || d.review_status === 'confirmed'}
                    onClick={() => onReview(d, 'confirmed')}
                    className="inline-flex items-center gap-1 rounded border border-emerald-500/40 px-2 py-1 text-emerald-300 hover:bg-emerald-500/10 disabled:opacity-40"
                  >
                    <Check className="h-3 w-3" /> Confirm
                  </button>
                  <button
                    type="button"
                    disabled={busy || d.review_status === 'false_positive'}
                    onClick={() => onReview(d, 'false_positive')}
                    className="inline-flex items-center gap-1 rounded border border-red-500/40 px-2 py-1 text-red-300 hover:bg-red-500/10 disabled:opacity-40"
                  >
                    <X className="h-3 w-3" /> False positive
                  </button>
                  {d.review_status !== 'pending' && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onReview(d, 'pending')}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-slate-400 hover:bg-slate-800 disabled:opacity-40"
                    >
                      <RotateCcw className="h-3 w-3" /> Undo
                    </button>
                  )}
                </>
              )}
              {canReview && manual && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onDeleteMissed(d)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-slate-400 hover:bg-slate-800 disabled:opacity-40"
                >
                  <Trash2 className="h-3 w-3" /> Remove box
                </button>
              )}
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />}
            </div>
          </li>
        )
      })}
    </ul>
  )
}
