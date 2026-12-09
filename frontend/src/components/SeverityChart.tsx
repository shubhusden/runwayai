import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { TooltipProps } from 'recharts'

import type { Severity, SeverityCounts } from '../types/api'
import { SEVERITY_COLORS, SEVERITY_LABELS } from './severityStyles'

const SURFACE = '#0F172A'
/** Stack from the baseline: least urgent first so the urgent end is the visible tip. */
const STACK: Severity[] = ['unassessed', 'low', 'medium', 'high', 'critical']
const LEGEND: Severity[] = ['critical', 'high', 'medium', 'low', 'unassessed']

export type SeverityRow = { name: string } & SeverityCounts

function SeverityTooltip({ active, payload, label }: TooltipProps<number, string>) {
  if (!active || !payload?.length) return null
  const total = payload.reduce((s, p) => s + (Number(p.value) || 0), 0)
  return (
    <div className="rounded-md border border-slate-700 bg-[#070D19] px-2.5 py-2 text-[11px] shadow-lg">
      <div className="mb-1 font-medium text-slate-100">{label}</div>
      {LEGEND.map((k) => {
        const item = payload.find((p) => p.dataKey === k)
        return (
          <div key={k} className="flex items-center justify-between gap-4 text-slate-300">
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm" style={{ background: SEVERITY_COLORS[k] }} />
              {SEVERITY_LABELS[k]}
            </span>
            <span className="font-mono text-slate-100">{item?.value ?? 0}</span>
          </div>
        )
      })}
      <div className="mt-1 flex justify-between border-t border-slate-800 pt-1 text-slate-400">
        <span>Total</span>
        <span className="font-mono text-slate-100">{total}</span>
      </div>
    </div>
  )
}

export function SeverityLegend() {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-300" aria-hidden="true">
      {LEGEND.map((k) => (
        <span key={k} className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ background: SEVERITY_COLORS[k] }} />
          {SEVERITY_LABELS[k]}
        </span>
      ))}
    </div>
  )
}

/** Stacked severity counts per row: horizontal (categories) or vertical (inspections over time). */
export function SeverityChart({
  rows,
  layout,
  height = 224,
}: {
  rows: SeverityRow[]
  layout: 'horizontal' | 'vertical'
  height?: number
}) {
  const empty = rows.every((r) => STACK.every((k) => r[k] === 0))
  if (empty) {
    return (
      <p className="rounded-lg border border-dashed border-slate-800 py-6 text-center text-[11px] text-slate-500">
        No assessed defects for these filters yet.
      </p>
    )
  }
  const horizontalBars = layout === 'vertical'
  return (
    <div className="w-full" style={{ height }}>
      <ResponsiveContainer>
        <BarChart
          data={rows}
          layout={layout}
          margin={{ top: 4, right: 12, bottom: 4, left: 4 }}
          barSize={horizontalBars ? 16 : 22}
        >
          <CartesianGrid horizontal={!horizontalBars} vertical={horizontalBars} stroke="#1E293B" />
          {horizontalBars ? (
            <>
              <XAxis type="number" allowDecimals={false} tick={{ fill: '#94A3B8', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="name" width={150} tick={{ fill: '#CBD5E1', fontSize: 11 }} axisLine={false} tickLine={false} />
            </>
          ) : (
            <>
              <XAxis dataKey="name" tick={{ fill: '#CBD5E1', fontSize: 10 }} axisLine={{ stroke: '#334155' }} tickLine={false} interval="preserveStartEnd" />
              <YAxis allowDecimals={false} tick={{ fill: '#94A3B8', fontSize: 11 }} axisLine={false} tickLine={false} width={28} />
            </>
          )}
          <Tooltip content={<SeverityTooltip />} cursor={{ fill: 'rgba(148,163,184,0.08)' }} />
          {STACK.map((k, i) => (
            <Bar
              key={k}
              dataKey={k}
              name={SEVERITY_LABELS[k]}
              stackId="severity"
              fill={SEVERITY_COLORS[k]}
              stroke={SURFACE}
              strokeWidth={2}
              radius={i === STACK.length - 1 ? (horizontalBars ? [0, 4, 4, 0] : [4, 4, 0, 0]) : 0}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
