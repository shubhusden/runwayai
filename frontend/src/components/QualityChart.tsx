import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis, ResponsiveContainer } from 'recharts'
import type { TooltipProps } from 'recharts'

import type { CategoryQuality } from '../types/api'
import { CATEGORY_LABELS } from './defectStyles'

const SURFACE = '#0F172A'

// Status colours (fixed status palette, validated for adjacent CVD separation in
// this stack order on the dark surface). Pending is deliberately neutral grey.
const SEGMENTS = [
  { key: 'confirmed', label: 'Confirmed (true positive)', color: '#0aac23' },
  { key: 'pending', label: 'Not reviewed', color: '#64748b' },
  { key: 'false_positives', label: 'False positive', color: '#dc3c3d' },
  { key: 'missed', label: 'Missed (false negative)', color: '#fbb315' },
] as const

type Row = { name: string } & Record<(typeof SEGMENTS)[number]['key'], number>

function pct(v: number | null): string {
  return v === null ? '—' : `${Math.round(v * 100)}%`
}

function QualityTooltip({ active, payload, label }: TooltipProps<number, string>) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-md border border-slate-700 bg-[#070D19] px-2.5 py-2 text-[11px] shadow-lg">
      <div className="mb-1 font-medium text-slate-100">{label}</div>
      {SEGMENTS.map((s) => {
        const item = payload.find((p) => p.dataKey === s.key)
        return (
          <div key={s.key} className="flex items-center justify-between gap-4 text-slate-300">
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm" style={{ background: s.color }} />
              {s.label}
            </span>
            <span className="font-mono text-slate-100">{item?.value ?? 0}</span>
          </div>
        )
      })}
    </div>
  )
}

/**
 * Field review outcome per category: one horizontal stacked bar each, plus a
 * table with the counts and the precision / recall estimates they imply.
 */
export function QualityChart({ categories }: { categories: CategoryQuality[] }) {
  const rows: Row[] = categories.map((c) => ({
    name: CATEGORY_LABELS[c.defect_category],
    confirmed: c.confirmed,
    pending: c.pending,
    false_positives: c.false_positives,
    missed: c.missed,
  }))
  const empty = rows.every((r) => SEGMENTS.every((s) => r[s.key] === 0))

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-300" aria-hidden="true">
        {SEGMENTS.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>

      {empty ? (
        <p className="rounded-lg border border-dashed border-slate-800 py-6 text-center text-[11px] text-slate-500">
          No reviewed detections yet. Confirm or reject boxes and add missed defects to build this chart.
        </p>
      ) : (
        <div className="h-56 w-full">
          <ResponsiveContainer>
            <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 12, bottom: 4, left: 4 }} barSize={16}>
              <CartesianGrid horizontal={false} stroke="#1E293B" />
              <XAxis type="number" allowDecimals={false} tick={{ fill: '#94A3B8', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="name" width={150} tick={{ fill: '#CBD5E1', fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip content={<QualityTooltip />} cursor={{ fill: 'rgba(148,163,184,0.08)' }} />
              {SEGMENTS.map((s, i) => (
                <Bar
                  key={s.key}
                  dataKey={s.key}
                  name={s.label}
                  stackId="review"
                  fill={s.color}
                  stroke={SURFACE}
                  strokeWidth={2}
                  radius={i === SEGMENTS.length - 1 ? [0, 4, 4, 0] : 0}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      <table className="w-full text-left text-[11px]">
        <thead className="text-slate-400">
          <tr>
            <th className="py-1 font-normal">Category</th>
            <th className="py-1 text-right font-normal">Detections</th>
            <th className="py-1 text-right font-normal">Confirmed</th>
            <th className="py-1 text-right font-normal">False pos.</th>
            <th className="py-1 text-right font-normal">Not reviewed</th>
            <th className="py-1 text-right font-normal">Missed</th>
            <th className="py-1 text-right font-normal">Precision*</th>
            <th className="py-1 text-right font-normal">Recall*</th>
          </tr>
        </thead>
        <tbody className="font-mono text-slate-200">
          {categories.map((c) => (
            <tr key={c.defect_category} className="border-t border-slate-800">
              <td className="py-1 font-sans">{CATEGORY_LABELS[c.defect_category]}</td>
              <td className="py-1 text-right">{c.detections}</td>
              <td className="py-1 text-right">{c.confirmed}</td>
              <td className="py-1 text-right">{c.false_positives}</td>
              <td className="py-1 text-right">{c.pending}</td>
              <td className="py-1 text-right">{c.missed}</td>
              <td className="py-1 text-right">{pct(c.precision_estimate)}</td>
              <td className="py-1 text-right">{pct(c.recall_estimate)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
