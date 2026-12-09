import { useState } from 'react'
import { Loader2, RotateCcw, ShieldAlert } from 'lucide-react'

import type { Defect, SeverityLevel } from '../types/api'
import { severityFootnote } from './SeverityBadge'
import { SEVERITY_LABELS, SEVERITY_LEVELS } from './severityStyles'

/** "Why this severity?": every rule factor with its points, plus the inspector override form. */
export function SeverityBreakdown({
  defect,
  canOverride,
  busy,
  onOverride,
}: {
  defect: Defect
  canOverride: boolean
  busy: boolean
  onOverride: (level: SeverityLevel | null, note?: string) => void
}) {
  const [level, setLevel] = useState<SeverityLevel>(
    defect.severity === 'unassessed' ? 'medium' : (defect.severity as SeverityLevel),
  )
  const [note, setNote] = useState('')
  const factors = defect.severity_factors ?? []
  const total = factors.reduce((s, f) => s + f.points, 0)
  const overridden = defect.severity_source === 'inspector'
  const allowed = canOverride && !defect.is_demo && defect.review_status !== 'false_positive'

  return (
    <div className="space-y-2 rounded-md border border-slate-800 bg-[#070D19] p-2.5" onClick={(e) => e.stopPropagation()}>
      <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-200">
        <ShieldAlert className="h-3.5 w-3.5 text-amber-400" /> Why this severity?
      </div>

      {factors.length > 0 ? (
        <table className="w-full text-[11px]">
          <tbody>
            {factors.map((f) => (
              <tr key={f.key} className="border-t border-slate-800 align-top">
                <td className="py-1 pr-2 text-slate-300">
                  <div>{f.label}</div>
                  <div className="text-[10px] text-slate-500">{f.detail}</div>
                </td>
                <td className="whitespace-nowrap py-1 pr-2 font-mono text-slate-400">{f.value ?? '—'}</td>
                <td className="py-1 text-right font-mono text-slate-100">{f.points >= 0 ? `+${f.points}` : f.points}</td>
              </tr>
            ))}
            <tr className="border-t border-slate-700">
              <td className="py-1 font-semibold text-slate-200" colSpan={2}>
                Rule score (0–100){total !== defect.severity_score ? ' after clamping' : ''}
              </td>
              <td className="py-1 text-right font-mono font-semibold text-slate-100">{defect.severity_score ?? '—'}</td>
            </tr>
          </tbody>
        </table>
      ) : (
        <p className="text-[11px] text-slate-500">{defect.severity_rationale ?? 'No rule result stored.'}</p>
      )}

      <p className="text-[10px] text-slate-500">
        Criteria {defect.severity_criteria_version ?? '—'}. Detection confidence is not an input.{' '}
        {severityFootnote(defect.is_verified_criteria)}
      </p>

      {overridden && (
        <p className="rounded border border-sky-500/30 bg-sky-500/5 p-1.5 text-[11px] text-sky-200">
          Inspector set {SEVERITY_LABELS[defect.severity]}: “{defect.severity_override_note}”
        </p>
      )}

      {allowed && (
        <div className="flex flex-wrap items-end gap-1.5 border-t border-slate-800 pt-2 text-[11px]">
          <label className="space-y-0.5">
            <span className="block text-slate-500">Inspector severity</span>
            <select
              value={level}
              onChange={(e) => setLevel(e.target.value as SeverityLevel)}
              className="rounded border border-slate-700 bg-[#0F172A] px-1.5 py-1 text-slate-100"
            >
              {SEVERITY_LEVELS.map((l) => (
                <option key={l} value={l}>
                  {SEVERITY_LABELS[l]}
                </option>
              ))}
            </select>
          </label>
          <input
            value={note}
            maxLength={1000}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Reason (required)"
            className="min-w-[140px] flex-1 rounded border border-slate-700 bg-[#0F172A] px-1.5 py-1 text-slate-100"
          />
          <button
            type="button"
            disabled={busy || !note.trim()}
            onClick={() => onOverride(level, note.trim())}
            className="rounded border border-sky-500/50 px-2 py-1 text-sky-300 hover:bg-sky-500/10 disabled:opacity-40"
          >
            Set
          </button>
          {overridden && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onOverride(null)}
              className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-slate-400 hover:bg-slate-800 disabled:opacity-40"
            >
              <RotateCcw className="h-3 w-3" /> Back to rules
            </button>
          )}
          {busy && <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-400" />}
        </div>
      )}
    </div>
  )
}

