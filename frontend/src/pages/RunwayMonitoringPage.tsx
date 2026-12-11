import React, { useEffect, useMemo, useState } from 'react'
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
import { Activity, AlertTriangle, Calendar, Plane, Plus, Trash2 } from 'lucide-react'

import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { Airport, Inspection, Runway } from '../types/api'

interface RunwayDraft {
  identifier: string
  length: string
  width: string
}

export function RunwayMonitoringPage() {
  const { profile } = useAuth()
  const [airports, setAirports] = useState<Airport[]>([])
  const [runwaysByAirport, setRunwaysByAirport] = useState<Record<string, Runway[]>>({})
  const [inspections, setInspections] = useState<Inspection[]>([])
  const [airportName, setAirportName] = useState('')
  const [airportCode, setAirportCode] = useState('')
  const [location, setLocation] = useState('')
  const [newRunways, setNewRunways] = useState<Record<string, RunwayDraft>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const canWrite = Boolean(profile && profile.role !== 'viewer')
  const isAdmin = profile?.role === 'admin'

  const loadAll = async () => {
    setLoading(true)
    setError(null)
    try {
      const [apts, inspRows] = await Promise.all([api.listAirports(), api.listInspections()])
      setAirports(apts)
      setInspections(inspRows)
      const pairs = await Promise.all(
        apts.map(async (apt) => [apt.id, await api.listRunways(apt.id)] as const),
      )
      setRunwaysByAirport(Object.fromEntries(pairs))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load airfield inventory')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  const statsByRunway = useMemo(() => {
    const map = new Map<
      string,
      {
        inspectionCount: number
        lastDate: string | null
        defectCount: number
        criticalHighCount: number
        sections: Set<string>
      }
    >()
    for (const insp of inspections) {
      const entry = map.get(insp.runway_id) ?? {
        inspectionCount: 0,
        lastDate: null,
        defectCount: 0,
        criticalHighCount: 0,
        sections: new Set<string>(),
      }
      entry.inspectionCount += 1
      if (!entry.lastDate || insp.inspection_date > entry.lastDate) {
        entry.lastDate = insp.inspection_date
      }
      entry.defectCount += insp.defect_count ?? 0
      entry.criticalHighCount += insp.critical_high_count ?? 0
      entry.sections.add(insp.runway_section)
      map.set(insp.runway_id, entry)
    }
    return map
  }, [inspections])

  const runwayChartData = useMemo(() => {
    const rows: { name: string; defects: number; criticalHigh: number; inspections: number }[] = []
    for (const apt of airports) {
      for (const rw of runwaysByAirport[apt.id] ?? []) {
        const st = statsByRunway.get(rw.id)
        rows.push({
          name: `${apt.airport_code || apt.airport_name.slice(0, 8)} · ${rw.runway_identifier}`,
          defects: st?.defectCount ?? 0,
          criticalHigh: st?.criticalHighCount ?? 0,
          inspections: st?.inspectionCount ?? 0,
        })
      }
    }
    return rows
      .filter((r) => r.inspections > 0 || r.defects > 0)
      .sort((a, b) => b.criticalHigh - a.criticalHigh || b.defects - a.defects)
      .slice(0, 12)
  }, [airports, runwaysByAirport, statsByRunway])

  const summary = useMemo(() => {
    const allRunways = Object.values(runwaysByAirport).flat()
    const inspectedRunways = allRunways.filter((rw) => (statsByRunway.get(rw.id)?.inspectionCount ?? 0) > 0).length
    const totalFindings = inspections.reduce((sum, i) => sum + (i.defect_count ?? 0), 0)
    const urgentFindings = inspections.reduce((sum, i) => sum + (i.critical_high_count ?? 0), 0)
    return {
      airports: airports.length,
      runways: allRunways.length,
      inspectedRunways,
      totalFindings,
      urgentFindings,
    }
  }, [airports.length, runwaysByAirport, statsByRunway, inspections])

  const handleAddAirport = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      await api.createAirport({
        airport_name: airportName,
        airport_code: airportCode || undefined,
        location: location || undefined,
      })
      setAirportName('')
      setAirportCode('')
      setLocation('')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create airport')
    }
  }

  const handleAddRunway = async (e: React.FormEvent, airportId: string) => {
    e.preventDefault()
    const draft = newRunways[airportId]
    const identifier = (draft?.identifier ?? '').trim()
    if (!identifier) return
    const length = draft?.length ? Number(draft.length) : undefined
    const width = draft?.width ? Number(draft.width) : undefined
    setError(null)
    try {
      await api.createRunway(airportId, {
        runway_identifier: identifier,
        runway_length: length && length > 0 ? length : undefined,
        runway_width: width && width > 0 ? width : undefined,
      })
      setNewRunways((prev) => ({ ...prev, [airportId]: { identifier: '', length: '', width: '' } }))
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add runway')
    }
  }

  const handleDeleteAirport = async (airportId: string) => {
    if (!window.confirm('Delete this airport and its runways?')) return
    setError(null)
    try {
      await api.deleteAirport(airportId)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete airport')
    }
  }

  const handleDeleteRunway = async (airportId: string, runwayId: string) => {
    if (!window.confirm('Delete this runway?')) return
    setError(null)
    try {
      await api.deleteRunway(airportId, runwayId)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete runway')
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">Runway Monitoring &amp; Health Matrix</h1>
        <p className="text-sm text-slate-400">
          Airfield infrastructure inventory, coverage recency, and defect distribution across runways.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          {error}
        </div>
      )}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Airports</span>
            <Plane className="h-4 w-4 text-sky-400" />
          </div>
          <p className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : summary.airports}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Runways Covered</span>
            <Activity className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : `${summary.inspectedRunways} / ${summary.runways}`}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Live Findings</span>
            <AlertTriangle className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : summary.totalFindings}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Critical / High</span>
            <Calendar className="h-4 w-4 text-red-400" />
          </div>
          <p className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {loading ? '—' : summary.urgentFindings}
          </p>
        </div>
      </div>

      {/* Findings by Runway Chart */}
      {runwayChartData.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
          <h2 className="text-sm font-semibold text-slate-100">Runway Defect Hotspot Comparison</h2>
          <p className="mb-4 text-xs text-slate-400">
            Live defects and Critical/High findings across inspected runways
          </p>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={runwayChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="name" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0F172A',
                    borderColor: '#334155',
                    borderRadius: '0.5rem',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="defects" name="Live Defects" fill="#38BDF8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="criticalHigh" name="Critical / High" fill="#EF4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {canWrite && (
        <form
          onSubmit={handleAddAirport}
          className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-[#0F172A] p-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <input
            type="text"
            required
            value={airportName}
            onChange={(e) => setAirportName(e.target.value)}
            placeholder="Airport Name"
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
          />
          <input
            type="text"
            value={airportCode}
            onChange={(e) => setAirportCode(e.target.value.toUpperCase())}
            placeholder="ICAO/IATA Code (opt)"
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 font-mono text-xs text-slate-100"
          />
          <input
            type="text"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="City / Region (opt)"
            className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-sky-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
          >
            <Plus className="h-3.5 w-3.5" />
            Register Airport
          </button>
        </form>
      )}

      <div className="space-y-4">
        {airports.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 py-10 text-center text-xs text-slate-500">
            No airports registered yet.
          </div>
        ) : (
          airports.map((apt) => {
            const rws = runwaysByAirport[apt.id] ?? []
            const draft = newRunways[apt.id] ?? { identifier: '', length: '', width: '' }
            return (
              <div key={apt.id} className="rounded-xl border border-slate-800 bg-[#0F172A] p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-100">{apt.airport_name}</h2>
                    <p className="text-xs text-slate-400">{apt.location || 'Location not specified'}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    {apt.airport_code && (
                      <span className="rounded bg-sky-500/10 px-2 py-0.5 font-mono text-xs text-sky-300 ring-1 ring-sky-500/30">
                        {apt.airport_code}
                      </span>
                    )}
                    {isAdmin && (
                      <button
                        type="button"
                        onClick={() => handleDeleteAirport(apt.id)}
                        title="Delete airport"
                        className="rounded p-1 text-slate-500 hover:bg-red-500/10 hover:text-red-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                {/* Runway Health Matrix Table */}
                <div className="mt-4 overflow-x-auto">
                  {rws.length === 0 ? (
                    <p className="text-xs text-slate-500">No runways recorded yet.</p>
                  ) : (
                    <table className="w-full min-w-[600px] text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-slate-400">
                          <th className="py-2 font-medium">Runway</th>
                          <th className="py-2 font-medium">Dimensions (m)</th>
                          <th className="py-2 font-medium">Last Inspected</th>
                          <th className="py-2 font-medium">Inspections</th>
                          <th className="py-2 font-medium">Live Findings</th>
                          <th className="py-2 font-medium">Sections Covered</th>
                          <th className="py-2 text-right font-medium">History</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {rws.map((rw) => {
                          const st = statsByRunway.get(rw.id)
                          const dims =
                            rw.runway_length || rw.runway_width
                              ? `${rw.runway_length ?? '—'} × ${rw.runway_width ?? '—'}`
                              : '—'
                          return (
                            <tr key={rw.id} className="hover:bg-slate-800/20">
                              <td className="py-2.5 font-mono text-slate-100">
                                <span className="inline-flex items-center gap-1.5">
                                  <Plane className="h-3.5 w-3.5 text-sky-400" />
                                  RWY {rw.runway_identifier}
                                </span>
                              </td>
                              <td className="py-2.5 font-mono text-slate-400">{dims}</td>
                              <td className="py-2.5 font-mono text-slate-300">
                                {st?.lastDate ?? 'Never'}
                              </td>
                              <td className="py-2.5 font-mono text-slate-300">
                                {st?.inspectionCount ?? 0}
                              </td>
                              <td className="py-2.5 font-mono text-slate-300">
                                {st?.defectCount ?? 0}
                                {(st?.criticalHighCount ?? 0) > 0 && (
                                  <span className="ml-1.5 rounded bg-red-500/15 px-1.5 py-0.5 text-[10px] text-red-300">
                                    {st?.criticalHighCount} crit/high
                                  </span>
                                )}
                              </td>
                              <td className="py-2.5 text-slate-400">
                                {st && st.sections.size > 0
                                  ? Array.from(st.sections).slice(0, 3).join(', ')
                                  : '—'}
                              </td>
                              <td className="py-2.5 text-right">
                                <div className="inline-flex items-center gap-2">
                                  <Link to="/inspections" className="text-sky-400 hover:underline">
                                    Logs
                                  </Link>
                                  {isAdmin && (
                                    <button
                                      type="button"
                                      onClick={() => handleDeleteRunway(apt.id, rw.id)}
                                      title="Delete runway"
                                      className="rounded p-1 text-slate-500 hover:text-red-300"
                                    >
                                      <Trash2 className="h-3 w-3" />
                                    </button>
                                  )}
                                </div>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  )}
                </div>

                {canWrite && (
                  <form
                    onSubmit={(e) => handleAddRunway(e, apt.id)}
                    className="mt-4 grid grid-cols-1 gap-2 border-t border-slate-800/80 pt-3 sm:grid-cols-4"
                  >
                    <input
                      type="text"
                      value={draft.identifier}
                      onChange={(e) =>
                        setNewRunways((prev) => ({
                          ...prev,
                          [apt.id]: { ...draft, identifier: e.target.value.toUpperCase() },
                        }))
                      }
                      placeholder="Runway ID (e.g. 09L/27R)"
                      className="rounded-lg border border-slate-700 bg-[#070D19] px-2.5 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-500"
                    />
                    <input
                      type="number"
                      min={1}
                      step="0.01"
                      value={draft.length}
                      onChange={(e) =>
                        setNewRunways((prev) => ({
                          ...prev,
                          [apt.id]: { ...draft, length: e.target.value },
                        }))
                      }
                      placeholder="Length m (opt)"
                      className="rounded-lg border border-slate-700 bg-[#070D19] px-2.5 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-500"
                    />
                    <input
                      type="number"
                      min={1}
                      step="0.01"
                      value={draft.width}
                      onChange={(e) =>
                        setNewRunways((prev) => ({
                          ...prev,
                          [apt.id]: { ...draft, width: e.target.value },
                        }))
                      }
                      placeholder="Width m (opt)"
                      className="rounded-lg border border-slate-700 bg-[#070D19] px-2.5 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-500"
                    />
                    <button
                      type="submit"
                      className="inline-flex items-center justify-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                    >
                      <Plus className="h-3 w-3" />
                      Add Runway
                    </button>
                  </form>
                )}
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
