import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  AlertTriangle,
  ArrowRight,
  ClipboardCheck,
  FilterX,
  Plane,
  PlusCircle,
  ShieldAlert,
} from 'lucide-react'

import { AirportRunwaySelects, useAirportRunways } from '../components/AirfieldFilterBar'
import { CATEGORY_LABELS } from '../components/defectStyles'
import { SeverityBadge } from '../components/SeverityBadge'
import { SeverityChart, SeverityLegend } from '../components/SeverityChart'
import type { SeverityRow } from '../components/SeverityChart'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { Inspection, SeveritySummary } from '../types/api'

export function OverviewPage() {
  const { profile } = useAuth()
  const [airportId, setAirportId] = useState('')
  const [runwayId, setRunwayId] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [includeDemo, setIncludeDemo] = useState(false)

  const { airports, runways } = useAirportRunways(airportId)
  const [inspections, setInspections] = useState<Inspection[]>([])
  const [severity, setSeverity] = useState<SeveritySummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const filters = {
        airport_id: airportId || undefined,
        runway_id: runwayId || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      }
      const [inspRows, sevSummary] = await Promise.all([
        api.listInspections(filters),
        api
          .getSeveritySummary({ ...filters, include_demo: includeDemo })
          .catch(() => null),
      ])
      setInspections(inspRows)
      setSeverity(sevSummary)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard telemetry')
    } finally {
      setLoading(false)
    }
  }, [airportId, runwayId, dateFrom, dateTo, includeDemo])

  useEffect(() => {
    loadDashboard()
  }, [loadDashboard])

  const hasFilters = Boolean(airportId || runwayId || dateFrom || dateTo || includeDemo)

  const clearFilters = () => {
    setAirportId('')
    setRunwayId('')
    setDateFrom('')
    setDateTo('')
    setIncludeDemo(false)
  }

  const stats = useMemo(() => {
    const totalImages = inspections.reduce((sum, item) => sum + item.image_count, 0)
    const uniqueRunways = new Set(inspections.map((i) => i.runway_id)).size
    const analyzedCount = inspections.filter((i) => i.status === 'analyzed').length
    const totalDefects = severity
      ? severity.totals.critical +
        severity.totals.high +
        severity.totals.medium +
        severity.totals.low +
        severity.totals.unassessed
      : inspections.reduce((sum, item) => sum + (item.defect_count ?? 0), 0)
    const criticalCount = severity?.totals.critical ?? 0
    const highCount = severity?.totals.high ?? 0
    return { totalImages, uniqueRunways, analyzedCount, totalDefects, criticalCount, highCount }
  }, [inspections, severity])

  const activitySeries = useMemo(() => {
    const countsByDate = new Map<
      string,
      { date: string; inspections: number; images: number; defects: number }
    >()
    for (const insp of inspections) {
      const existing = countsByDate.get(insp.inspection_date) ?? {
        date: insp.inspection_date,
        inspections: 0,
        images: 0,
        defects: 0,
      }
      existing.inspections += 1
      existing.images += insp.image_count
      existing.defects += insp.defect_count ?? 0
      countsByDate.set(insp.inspection_date, existing)
    }
    return Array.from(countsByDate.values())
      .sort((a, b) => a.date.localeCompare(b.date))
      .slice(-12)
  }, [inspections])

  const categoryRows: SeverityRow[] = useMemo(
    () =>
      (severity?.categories ?? []).map((c) => ({
        ...c,
        name: CATEGORY_LABELS[c.defect_category],
      })),
    [severity],
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Operations Overview
          </h1>
          <p className="text-sm text-slate-400">
            Airport runway surface telemetry, defect distribution, and inspection activity
          </p>
        </div>
        {profile?.role !== 'viewer' && (
          <Link
            to="/inspections/new"
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-sky-400"
          >
            <PlusCircle className="h-4 w-4" />
            New Inspection
          </Link>
        )}
      </div>

      {/* Telemetry Filter Bar */}
      <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-[#0F172A] p-4 sm:grid-cols-2 lg:grid-cols-6">
        <AirportRunwaySelects
          airports={airports}
          runways={runways}
          airportId={airportId}
          runwayId={runwayId}
          onAirportChange={setAirportId}
          onRunwayChange={setRunwayId}
        />

        <input
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          aria-label="Date from"
          className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-2.5 py-2 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
        />
        <input
          type="date"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          aria-label="Date to"
          className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-2.5 py-2 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
        />

        <label className="inline-flex items-center gap-2 rounded-lg border border-slate-800 bg-[#070D19] px-3 py-2 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={includeDemo}
            onChange={(e) => setIncludeDemo(e.target.checked)}
            className="rounded border-slate-600 bg-[#070D19] text-sky-500"
          />
          Include demo
        </label>

        <button
          type="button"
          onClick={clearFilters}
          disabled={!hasFilters}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-40"
        >
          <FilterX className="h-3.5 w-3.5" />
          Reset
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-200">
          {error}
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Total Inspections</span>
            <ClipboardCheck className="h-4 w-4 text-sky-400" />
          </div>
          <p className="mt-3 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : inspections.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {stats.analyzedCount} analyzed · {stats.totalImages} stored images
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Live Defect Findings</span>
            <AlertTriangle className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-3 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : stats.totalDefects}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {includeDemo ? 'Includes demo output' : 'False positives & demo excluded'}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Critical / High Severity</span>
            <ShieldAlert className="h-4 w-4 text-red-400" />
          </div>
          <p className="mt-3 font-mono text-2xl font-semibold text-slate-100">
            {severity ? `${stats.criticalCount} / ${stats.highCount}` : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Preliminary rule assessment ·{' '}
            <Link to="/severity" className="text-sky-400 hover:underline">
              Severity dashboard
            </Link>
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Monitored Airports / Runways</span>
            <Plane className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-3 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : `${airports.length} / ${stats.uniqueRunways}`}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            <Link to="/monitoring" className="text-sky-400 hover:underline">
              Open Runway Health Matrix
            </Link>
          </p>
        </div>
      </div>

      {/* Recharts Analytics Row */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <h2 className="text-sm font-semibold text-slate-100">Inspection Activity Over Time</h2>
          <p className="mb-4 text-xs text-slate-400">
            Inspections, images uploaded, and live defects per inspection date
          </p>
          {activitySeries.length === 0 ? (
            <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
              No inspections match these filters yet.
            </div>
          ) : (
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={activitySeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="date" stroke="#64748B" fontSize={11} />
                  <YAxis stroke="#64748B" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0F172A',
                      borderColor: '#334155',
                      borderRadius: '0.5rem',
                      fontSize: '12px',
                    }}
                  />
                  <Bar dataKey="inspections" name="Inspections" fill="#38BDF8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="images" name="Images" fill="#10B981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="defects" name="Live Defects" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Defect Category &amp; Severity Distribution
              </h2>
              <p className="text-xs text-slate-400">
                Stacked preliminary severity across surface distress classes
              </p>
            </div>
            <Link to="/severity" className="text-xs text-sky-400 hover:underline">
              Full breakdown
            </Link>
          </div>
          <SeverityLegend />
          <SeverityChart rows={categoryRows} layout="vertical" height={212} />
        </div>
      </div>

      {/* Priority Findings & Recent Inspections */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5 xl:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Priority Findings Queue</h2>
              <p className="text-xs text-slate-400">Highest preliminary rule scores</p>
            </div>
            <Link to="/severity" className="text-xs text-sky-400 hover:underline">
              All priority
            </Link>
          </div>

          {!severity || severity.priority.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-800 py-10 text-center text-xs text-slate-500">
              No assessed defects in scope. Run AI analysis on an inspection to populate priority findings.
            </div>
          ) : (
            <ul className="divide-y divide-slate-800/80">
              {severity.priority.slice(0, 5).map((d) => (
                <li key={d.id} className="flex items-start justify-between gap-3 py-3 text-xs">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={d.severity} verified={d.is_verified_criteria} source={d.severity_source} />
                      <span className="font-medium text-slate-100">
                        {CATEGORY_LABELS[d.defect_category]}
                      </span>
                      {d.severity_score != null && (
                        <span className="font-mono text-[11px] text-slate-400">
                          {d.severity_score}/100
                        </span>
                      )}
                    </div>
                    <p className="truncate text-[11px] text-slate-400">
                      {[d.inspection_date, d.airport, d.runway, d.runway_section]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                  </div>
                  <Link
                    to={`/analysis/${d.inspection_id}?image=${d.image_id}`}
                    className="shrink-0 text-sky-400 hover:underline"
                  >
                    Inspect
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5 xl:col-span-3">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Recent Inspections</h2>
              <p className="text-xs text-slate-400">Latest runway surface logs in Supabase</p>
            </div>
            <Link
              to="/inspections"
              className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 hover:underline"
            >
              View All <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {loading ? (
            <p className="py-8 text-center text-xs text-slate-400">Loading inspections...</p>
          ) : inspections.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-800 py-10 text-center text-xs text-slate-400">
              No inspections recorded for these filters.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="pb-2.5 font-medium">Date</th>
                    <th className="pb-2.5 font-medium">Airport</th>
                    <th className="pb-2.5 font-medium">Runway / Section</th>
                    <th className="pb-2.5 font-medium">Defects</th>
                    <th className="pb-2.5 font-medium">Status</th>
                    <th className="pb-2.5 text-right font-medium">Open</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {inspections.slice(0, 6).map((item) => (
                    <tr key={item.id} className="hover:bg-slate-800/30">
                      <td className="py-3 font-mono text-slate-300">{item.inspection_date}</td>
                      <td className="py-3 text-slate-200">
                        {item.airport_name || 'Unknown'}
                        {item.airport_code ? (
                          <span className="ml-1.5 font-mono text-[11px] text-sky-400">
                            ({item.airport_code})
                          </span>
                        ) : null}
                      </td>
                      <td className="py-3 text-slate-300">
                        <span className="font-mono text-slate-100">{item.runway_identifier}</span> ·{' '}
                        {item.runway_section}
                      </td>
                      <td className="py-3 font-mono text-slate-300">
                        {item.defect_count ?? 0}
                        {(item.critical_high_count ?? 0) > 0 && (
                          <span className="ml-1.5 rounded bg-red-500/15 px-1.5 py-0.5 text-[10px] text-red-300">
                            {item.critical_high_count} crit/high
                          </span>
                        )}
                      </td>
                      <td className="py-3">
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="py-3 text-right">
                        <Link
                          to={`/inspections/${item.id}`}
                          className="text-sky-400 hover:underline"
                        >
                          Details
                        </Link>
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
  )
}
