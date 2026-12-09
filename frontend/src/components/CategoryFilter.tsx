import type { Defect, DefectCategory, ReviewStatus } from '../types/api'
import { CATEGORY_COLORS, CATEGORY_LABELS, CATEGORY_ORDER, REVIEW_LABELS } from './defectStyles'

export interface DefectFilterState {
  categories: Set<DefectCategory>
  reviews: Set<ReviewStatus>
  showMissed: boolean
  /** Display-only minimum confidence; the model's own thresholds are applied server side. */
  minConfidence: number
}

export const defaultFilter = (): DefectFilterState => ({
  categories: new Set(CATEGORY_ORDER),
  reviews: new Set<ReviewStatus>(['pending', 'confirmed', 'false_positive']),
  showMissed: true,
  minConfidence: 0,
})

export function applyFilter(defects: Defect[], f: DefectFilterState): Defect[] {
  return defects.filter((d) => {
    if (!f.categories.has(d.defect_category)) return false
    if (d.detection_source === 'manual') return f.showMissed
    if (!f.reviews.has(d.review_status)) return false
    if (d.confidence_score !== null && d.confidence_score < f.minConfidence) return false
    return true
  })
}

function toggle<T>(set: Set<T>, value: T): Set<T> {
  const next = new Set(set)
  if (next.has(value)) next.delete(value)
  else next.add(value)
  return next
}

/** Category chips (with counts), review-state chips and a confidence slider, in one row. */
export function CategoryFilter({
  defects,
  value,
  onChange,
}: {
  defects: Defect[]
  value: DefectFilterState
  onChange: (next: DefectFilterState) => void
}) {
  const counts = new Map<DefectCategory, number>()
  for (const d of defects) counts.set(d.defect_category, (counts.get(d.defect_category) ?? 0) + 1)
  const hasConfidence = defects.some((d) => d.confidence_score !== null)

  const chip = (active: boolean) =>
    `inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] transition ${
      active ? 'border-slate-500 bg-slate-800 text-slate-100' : 'border-slate-800 text-slate-500 line-through'
    }`

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Defect categories">
        {CATEGORY_ORDER.map((c) => (
          <button
            key={c}
            type="button"
            aria-pressed={value.categories.has(c)}
            onClick={() => onChange({ ...value, categories: toggle(value.categories, c) })}
            onDoubleClick={() => onChange({ ...value, categories: new Set([c]) })}
            title="Click to toggle, double-click to show only this category"
            className={chip(value.categories.has(c))}
          >
            <span className="h-2 w-2 rounded-sm" style={{ background: CATEGORY_COLORS[c] }} />
            {CATEGORY_LABELS[c]}
            <span className="font-mono text-slate-400">{counts.get(c) ?? 0}</span>
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Review status">
        {(['pending', 'confirmed', 'false_positive'] as ReviewStatus[]).map((r) => (
          <button
            key={r}
            type="button"
            aria-pressed={value.reviews.has(r)}
            onClick={() => onChange({ ...value, reviews: toggle(value.reviews, r) })}
            className={chip(value.reviews.has(r))}
          >
            {REVIEW_LABELS[r]}
          </button>
        ))}
        <button
          type="button"
          aria-pressed={value.showMissed}
          onClick={() => onChange({ ...value, showMissed: !value.showMissed })}
          className={chip(value.showMissed)}
        >
          Missed (manual)
        </button>
      </div>

      {hasConfidence && (
        <label className="flex items-center gap-2 text-[11px] text-slate-400">
          Min confidence
          <input
            type="range"
            min={0}
            max={0.95}
            step={0.05}
            value={value.minConfidence}
            onChange={(e) => onChange({ ...value, minConfidence: Number(e.target.value) })}
            className="w-28 accent-sky-500"
          />
          <span className="w-8 font-mono text-slate-200">{value.minConfidence.toFixed(2)}</span>
        </label>
      )}
    </div>
  )
}
