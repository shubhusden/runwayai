import { useEffect, useMemo, useState } from 'react'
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
import { ArrowRight, Camera, ClipboardCheck, Plane, PlusCircle, ShieldAlert } from 'lucide-react'

import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { Airport, Inspection, SeveritySummary } from '../types/api'

export function OverviewPage() {
  const { profile } = useAuth()
  const [inspections, setInspections] = useState<Inspection[]>([])
  const [airports, setAirports] = useState<Airport[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [severity, setSeverity] = useState<SeveritySummary | null>(null)

  useEffect(() => {
    // Optional tile: the dashboard still works before migration 0005 is applied.
    api.getSeveritySummary().then(setSeverity).catch(() => setSeverity(null))
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([api.listInspections(), api.listAirports()])
      .then(([inspRows, aptRows]) => {
        if (!active) return
        setInspections(inspRows)
        setAirports(aptRows)
      })
      .catch((err) => {
        if (!active) return
        setError(err instanceof Error ? err.message : 'Failed to load dashboard telemetry')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const stats = useMemo(() => {
    const totalImages = inspections.reduce((sum, item) => sum + item.image_count, 0)
    const uniqueRunways = new Set(inspections.map((i) => i.runway_id)).size
    const uploadedCount = inspections.filter((i) => i.status !== 'draft').length
    return { totalImages, uniqueRunways, uploadedCount }
  }, [inspections])

  const activitySeries = useMemo(() => {
    const countsByDate = new Map<string, { date: string; inspections: number; images: number }>()
    for (const insp of inspections) {
      const existing = countsByDate.get(insp.inspection_date) ?? {
        date: insp.inspection_date,
        inspections: 0,
        images: 0,
      }
      existing.inspections += 1
      existing.images += insp.image_count
      countsByDate.set(insp.inspection_date, existing)
    }
    return Array.from(countsByDate.values()).sort((a, b) => a.date.localeCompare(b.date)).slice(-10)
  }, [inspections])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">
            Operations Overview
          </h1>
          <p className="text-sm text-slate-400">
            Runway surface inspection telemetry · Phase 2 Foundation (Auth, Metadata & Storage)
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
            {stats.uploadedCount} with uploaded imagery
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Stored Runway Images</span>
            <Camera className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-3 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : stats.totalImages}
          </p>
          <p className="mt-1 text-xs text-slate-500">Private Supabase Storage bucket</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Monitored Airports / Runways</span>
            <Plane className="h-4 w-4 text-sky-400" />
          </div>
          <p className="mt-3 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : `${airports.length} / ${stats.uniqueRunways}`}
          </p>
          <p className="mt-1 text-xs text-slate-500">Registered airfield infrastructure</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>AI Defect Findings</span>
            <ShieldAlert className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-3 font-mono text-2xl font-semibold text-slate-100">
            {severity ? `${severity.totals.critical} / ${severity.totals.high}` : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Critical / High preliminary severity (false positives and demo excluded).{' '}
            <Link to="/severity" className="text-sky-400 hover:underline">
              Severity dashboard
            </Link>
          </p>
        </div>
      </div>

      {/* Activity Chart & Recent Inspections */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5 xl:col-span-2">
          <h2 className="text-sm font-semibold text-slate-100">Inspection Activity Over Time</h2>
          <p className="mb-4 text-xs text-slate-400">
            Inspections and images uploaded per inspection date
          </p>
          {activitySeries.length === 0 ? (
            <div className="flex h-60 items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
              Create your first inspection to populate activity telemetry.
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
                </BarChart>
              </ResponsiveContainer>
            </div>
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
              No inspections recorded yet. Start by creating an inspection.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="pb-2.5 font-medium">Date</th>
                    <th className="pb-2.5 font-medium">Airport</th>
                    <th className="pb-2.5 font-medium">Runway / Section</th>
                    <th className="pb-2.5 font-medium">Images</th>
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
                      <td className="py-3 font-mono text-slate-300">{item.image_count}</td>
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
