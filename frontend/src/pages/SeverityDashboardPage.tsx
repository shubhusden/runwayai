import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Info, Loader2, ShieldAlert, ShieldCheck } from 'lucide-react'

import { CATEGORY_LABELS, CATEGORY_ORDER } from '../components/defectStyles'
import { SeverityBadge } from '../components/SeverityBadge'
import { SeverityChart, SeverityLegend } from '../components/SeverityChart'
import type { SeverityRow } from '../components/SeverityChart'
import { SEVERITY_COLORS, SEVERITY_LABELS, SEVERITY_LEVELS } from '../components/severityStyles'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { Airport, EffectiveCriteria, Runway, Severity, SeverityCriteria, SeveritySummary } from '../types/api'

function pct(v: number): string {
  return `${Math.round(v * 1000) / 10}%`
}

function StatTile({ level, count }: { level: Severity; count: number }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
      <div className="flex items-center gap-2 text-[11px] uppercase tracking-wide text-slate-400">
        <span className="h-2.5 w-2.5 rounded-full" style={{ background: SEVERITY_COLORS[level] }} />
        {SEVERITY_LABELS[level]}
      </div>
      <div className="mt-1 font-mono text-2xl font-semibold text-slate-100">{count}</div>
    </div>
  )
}

/** Human-readable view of the exact thresholds in force (threshold transparency). */
function CriteriaTables({ criteria }: { criteria: SeverityCriteria }) {
  const lv = criteria.levels
  const bands = (metric: string, list: { below: number | null; points: number }[]) => {
    let lower = 0
    return list
      .map((b) => {
        const range = b.below === null ? `≥ ${pct(lower)}` : `${pct(lower)}–${pct(b.below)}`
        lower = b.below ?? lower
        return `${range}: ${b.points >= 0 ? '+' : ''}${b.points}`
      })
      .join(' · ')
      .concat(metric === 'area_ratio' ? ' (box area)' : ' (longest side)')
  }
  return (
    <div className="space-y-3 text-[11px]">
      <div className="flex flex-wrap gap-2">
        {(['low', 'medium', 'high', 'critical'] as const).map((l) => (
          <span key={l} className="rounded border border-slate-800 px-2 py-1 text-slate-300">
            <span className="mr-1 inline-block h-2 w-2 rounded-full" style={{ background: SEVERITY_COLORS[l] }} />
            {SEVERITY_LABELS[l]}:{' '}
            <span className="font-mono text-slate-100">
              {l === 'low' && `< ${lv.medium}`}
              {l === 'medium' && `${lv.medium}–${lv.high - 1}`}
              {l === 'high' && `${lv.high}–${lv.critical - 1}`}
              {l === 'critical' && `≥ ${lv.critical}`}
            </span>
          </span>
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left">
          <thead className="text-slate-400">
            <tr>
              <th className="py-1 font-normal">Category</th>
              <th className="py-1 text-right font-normal">Base</th>
              <th className="py-1 pl-3 font-normal">Size points (share of the photo)</th>
              <th className="py-1 pl-3 font-normal">Cluster points</th>
            </tr>
          </thead>
          <tbody className="text-slate-200">
            {CATEGORY_ORDER.map((c) => {
              const r = criteria.categories[c]
              return (
                <tr key={c} className="border-t border-slate-800 align-top">
                  <td className="py-1.5 pr-2">
                    <div>{CATEGORY_LABELS[c]}</div>
                    <div className="text-[10px] text-slate-500">{r.base_reason}</div>
                  </td>
                  <td className="py-1.5 text-right font-mono">{r.base_points}</td>
                  <td className="py-1.5 pl-3 font-mono text-slate-300">{bands(r.size_metric, r.size_bands)}</td>
                  <td className="py-1.5 pl-3 font-mono text-slate-300">
                    {r.cluster_bands.length
                      ? r.cluster_bands.map((b) => `≥${b.min_count}: +${b.points}`).join(' · ')
                      : '—'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div>
        <div className="mb-1 text-slate-400">Runway section keywords (highest match applies)</div>
        <ul className="space-y-0.5 text-slate-300">
          {criteria.zones.map((z) => (
            <li key={z.label}>
              <span className="font-mono text-slate-100">{z.points >= 0 ? `+${z.points}` : z.points}</span>{' '}
              {z.label}: <span className="text-slate-400">{z.keywords.join(', ')}</span>
            </li>
          ))}
        </ul>
      </div>
      {criteria.notes && <p className="text-slate-500">{criteria.notes}</p>}
    </div>
  )
}

export function SeverityDashboardPage() {
  const { profile } = useAuth()
  const isAdmin = profile?.role === 'admin'

  const [airports, setAirports] = useState<Airport[]>([])
  const [runways, setRunways] = useState<Runway[]>([])
  const [airportId, setAirportId] = useState('')
  const [runwayId, setRunwayId] = useState('')
  const [includeDemo, setIncludeDemo] = useState(false)

  const [summary, setSummary] = useState<SeveritySummary | null>(null)
  const [criteria, setCriteria] = useState<EffectiveCriteria | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [approvalRef, setApprovalRef] = useState('')
  const [saving, setSaving] = useState(false)
  const [editError, setEditError] = useState<string | null>(null)

  useEffect(() => {
    api.listAirports().then(setAirports).catch(() => setAirports([]))
  }, [])

  useEffect(() => {
    setRunwayId('')
    if (!airportId) {
      setRunways([])
      return
    }
    api.listRunways(airportId).then(setRunways).catch(() => setRunways([]))
  }, [airportId])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [s, c] = await Promise.all([
        api.getSeveritySummary({
          airport_id: airportId || undefined,
          runway_id: runwayId || undefined,
          include_demo: includeDemo,
        }),
        api.getSeverityCriteria(airportId || undefined),
      ])
      setSummary(s)
      setCriteria(c)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load severity data')
    } finally {
      setLoading(false)
    }
  }, [airportId, runwayId, includeDemo])

  useEffect(() => {
    load()
  }, [load])

  const categoryRows: SeverityRow[] = useMemo(
    () => (summary?.categories ?? []).map((c) => ({ ...c, name: CATEGORY_LABELS[c.defect_category] })),
    [summary],
  )
  const inspectionRows: SeverityRow[] = useMemo(
    () => (summary?.inspections ?? []).map((i) => ({ ...i, name: i.inspection_date ?? i.label })),
    [summary],
  )

  const startEdit = () => {
    if (!criteria) return
    setDraft(JSON.stringify(criteria.criteria, null, 2))
    setApprovalRef(criteria.approval_reference ?? '')
    setEditError(null)
    setEditing(true)
  }

  const saveCriteria = async () => {
    if (!airportId) return
    let parsed: SeverityCriteria
    try {
      parsed = JSON.parse(draft) as SeverityCriteria
    } catch {
      setEditError('The criteria are not valid JSON.')
      return
    }
    setSaving(true)
    setEditError(null)
    try {
      setCriteria(await api.saveSeverityCriteria(airportId, parsed, approvalRef.trim() || undefined))
      setEditing(false)
    } catch (err) {
      setEditError(err instanceof Error ? err.message : 'Could not save the criteria')
    } finally {
      setSaving(false)
    }
  }

  const revertCriteria = async () => {
    if (!airportId || !window.confirm('Remove this airport’s criteria and fall back to the defaults?')) return
    setSaving(true)
    try {
      await api.deleteSeverityCriteria(airportId)
      setEditing(false)
      await load()
    } catch (err) {
      setEditError(err instanceof Error ? err.message : 'Could not remove the criteria')
    } finally {
      setSaving(false)
    }
  }

  const assessedTotal = summary ? SEVERITY_LEVELS.reduce((s, l) => s + summary.totals[l], 0) : 0

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-xl font-semibold text-slate-100">Severity Dashboard</h1>
          <p className="max-w-2xl text-xs text-slate-400">
            Preliminary severity from explicit rules: category baseline, size relative to the photo, clustering
            and runway section. Detection confidence is never used. Decision support only: every result needs
            an inspector’s confirmation.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            value={airportId}
            onChange={(e) => setAirportId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-slate-100"
            aria-label="Airport"
          >
            <option value="">All airports</option>
            {airports.map((a) => (
              <option key={a.id} value={a.id}>
                {a.airport_code ? `${a.airport_code} · ` : ''}
                {a.airport_name}
              </option>
            ))}
          </select>
          <select
            value={runwayId}
            onChange={(e) => setRunwayId(e.target.value)}
            disabled={!airportId}
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-slate-100 disabled:opacity-40"
            aria-label="Runway"
          >
            <option value="">All runways</option>
            {runways.map((r) => (
              <option key={r.id} value={r.id}>
                {r.runway_identifier}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-1.5 text-slate-300">
            <input type="checkbox" checked={includeDemo} onChange={(e) => setIncludeDemo(e.target.checked)} />
            Include demo output
          </label>
          {loading && <Loader2 className="h-4 w-4 animate-spin text-slate-400" />}
        </div>
      </div>

      {error && <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-200">{error}</div>}

      {summary && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {SEVERITY_LEVELS.map((l) => (
              <StatTile key={l} level={l} count={summary.totals[l]} />
            ))}
            <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4 text-[11px] text-slate-400">
              <div className="flex items-center justify-between">
                <span>Preliminary*</span>
                <span className="font-mono text-slate-100">{summary.preliminary}</span>
              </div>
              <div className="flex items-center justify-between">
                <span>Verified criteria</span>
                <span className="font-mono text-slate-100">{summary.verified}</span>
              </div>
              <div className="flex items-center justify-between">
                <span>Inspector overrides</span>
                <span className="font-mono text-slate-100">{summary.inspector_overrides}</span>
              </div>
              <div className="flex items-center justify-between">
                <span>Not assessed</span>
                <span className="font-mono text-slate-100">{summary.totals.unassessed}</span>
              </div>
              <div className="flex items-center justify-between">
                <span>False positives excluded</span>
                <span className="font-mono text-slate-100">{summary.false_positives_excluded}</span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <section className="space-y-3 rounded-xl border border-slate-800 bg-[#0F172A] p-5">
              <h2 className="text-sm font-semibold text-slate-100">Severity by defect category</h2>
              <SeverityLegend />
              <SeverityChart rows={categoryRows} layout="vertical" />
            </section>
            <section className="space-y-3 rounded-xl border border-slate-800 bg-[#0F172A] p-5">
              <h2 className="text-sm font-semibold text-slate-100">Severity by inspection (last 20, oldest first)</h2>
              <SeverityLegend />
              <SeverityChart rows={inspectionRows} layout="horizontal" />
            </section>
          </div>

          <section className="space-y-3 rounded-xl border border-slate-800 bg-[#0F172A] p-5">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              <h2 className="text-sm font-semibold text-slate-100">Highest-priority defects</h2>
              <span className="text-[11px] text-slate-500">
                {assessedTotal} assessed · showing top {summary.priority.length}
              </span>
            </div>
            {summary.priority.length === 0 ? (
              <p className="text-[11px] text-slate-500">No assessed defects for these filters.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-left text-[11px]">
                  <thead className="text-slate-400">
                    <tr>
                      <th className="py-1 font-normal">Severity</th>
                      <th className="py-1 font-normal">Defect</th>
                      <th className="py-1 font-normal">Inspection</th>
                      <th className="py-1 font-normal">Review</th>
                      <th className="py-1 font-normal">Why</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.priority.map((p) => (
                      <tr key={p.id} className="border-t border-slate-800 align-top">
                        <td className="py-1.5 pr-2">
                          <SeverityBadge
                            severity={p.severity}
                            verified={p.is_verified_criteria}
                            source={p.severity_source}
                            score={p.severity_score}
                          />
                        </td>
                        <td className="py-1.5 pr-2 text-slate-200">
                          {CATEGORY_LABELS[p.defect_category]}
                          {p.is_demo && <span className="ml-1 font-mono text-amber-300">DEMO</span>}
                          {p.detection_source === 'manual' && <span className="ml-1 text-slate-500">(missed box)</span>}
                        </td>
                        <td className="py-1.5 pr-2">
                          <Link
                            to={`/analysis/${p.inspection_id}?image=${p.image_id}`}
                            className="text-sky-400 hover:underline"
                          >
                            {[p.inspection_date, p.airport, p.runway, p.runway_section].filter(Boolean).join(' · ')}
                          </Link>
                        </td>
                        <td className="py-1.5 pr-2 text-slate-400">
                          {p.review_status === 'confirmed' ? 'Confirmed' : 'Not reviewed'}
                        </td>
                        <td className="max-w-md py-1.5 text-slate-400">{p.severity_rationale}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="flex items-start gap-1.5 text-[11px] text-slate-400">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>
                {summary.note} {summary.includes_demo ? 'Demo output is included.' : 'Demo output is excluded.'}
              </span>
            </p>
          </section>
        </>
      )}

      {criteria && (
        <section className="space-y-3 rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {criteria.is_verified ? (
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
              ) : (
                <ShieldAlert className="h-4 w-4 text-amber-400" />
              )}
              <h2 className="text-sm font-semibold text-slate-100">Severity criteria in force</h2>
              <span className="rounded-full border border-slate-700 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                {criteria.version_label}
              </span>
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] ${
                  criteria.is_verified ? 'border-emerald-500/50 text-emerald-300' : 'border-amber-500/50 text-amber-300'
                }`}
              >
                {criteria.is_verified ? 'Verified' : 'Preliminary / unverified'}
              </span>
            </div>
            {isAdmin && airportId && !editing && (
              <div className="flex gap-2 text-xs">
                <button
                  type="button"
                  onClick={startEdit}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 hover:bg-slate-800"
                >
                  {criteria.source === 'airport' ? 'Edit airport criteria' : 'Customise for this airport'}
                </button>
                {criteria.source === 'airport' && (
                  <button
                    type="button"
                    onClick={revertCriteria}
                    disabled={saving}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-400 hover:bg-slate-800"
                  >
                    Revert to defaults
                  </button>
                )}
              </div>
            )}
          </div>
          <p className="text-[11px] text-slate-400">
            {criteria.notice}
            {criteria.approval_reference && ` Approval reference: ${criteria.approval_reference}.`}
            {!airportId && ' Pick an airport to see (or, as an admin, set) its own criteria.'}
          </p>

          {editing ? (
            <div className="space-y-2 text-xs">
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                spellCheck={false}
                rows={22}
                className="w-full rounded-lg border border-slate-700 bg-[#070D19] p-2 font-mono text-[11px] text-slate-100"
                aria-label="Criteria JSON"
              />
              <label className="block space-y-1">
                <span className="text-[11px] text-slate-400">
                  Approval reference (optional): the operator standard these thresholds implement. Filling it marks
                  results from these criteria as verified.
                </span>
                <input
                  value={approvalRef}
                  maxLength={300}
                  onChange={(e) => setApprovalRef(e.target.value)}
                  placeholder="e.g. Aerodrome Manual §7.3 pavement inspection, rev 4"
                  className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-2 py-1.5 text-slate-100"
                />
              </label>
              {editError && <p className="text-red-300">{editError}</p>}
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={saveCriteria}
                  disabled={saving}
                  className="rounded-lg bg-sky-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
                >
                  {saving ? 'Saving…' : 'Save criteria'}
                </button>
                <button
                  type="button"
                  onClick={() => setEditing(false)}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
              </div>
              <p className="text-[11px] text-slate-500">
                Saved criteria apply to new analyses. Use “Reassess severity” on an inspection’s analysis page to
                rescore defects already stored.
              </p>
            </div>
          ) : (
            <CriteriaTables criteria={criteria.criteria} />
          )}
        </section>
      )}
    </div>
  )
}
