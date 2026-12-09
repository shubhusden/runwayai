import type { Defect, Severity } from '../types/api'
import { SEVERITY_COLORS, SEVERITY_LABELS } from './severityStyles'

/**
 * Preliminary severity badge. Kept visually apart from confidence: it never
 * shows a confidence number, and an asterisk marks unverified criteria.
 */
export function SeverityBadge({
  severity,
  verified = false,
  source,
  score,
  title,
  size = 'sm',
}: {
  severity: Severity
  verified?: boolean
  source?: Defect['severity_source']
  score?: number | null
  title?: string | null
  size?: 'sm' | 'md'
}) {
  const color = SEVERITY_COLORS[severity]
  const assessed = severity !== 'unassessed'
  const pad = size === 'md' ? 'px-2.5 py-1 text-xs' : 'px-2 py-0.5 text-[10px]'
  return (
    <span
      title={title ?? undefined}
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold uppercase tracking-wide ${pad}`}
      style={{ borderColor: color, color: assessed ? '#F1F5F9' : '#94A3B8', background: `${color}26` }}
    >
      <span className="h-2 w-2 rounded-full" style={{ background: color }} aria-hidden="true" />
      {assessed ? `${SEVERITY_LABELS[severity]}${verified ? '' : '*'}` : SEVERITY_LABELS[severity]}
      {assessed && score != null && <span className="font-mono font-normal normal-case text-slate-300">{score}</span>}
      {source === 'inspector' && <span className="font-normal normal-case text-sky-300">inspector</span>}
    </span>
  )
}

export function severityFootnote(verified: boolean): string {
  return verified
    ? 'Severity from airport criteria approved by an admin. Still decision support: confirm on site.'
    : '* Preliminary / unverified: default rule thresholds, not an aviation standard. Confirm on site.'
}
