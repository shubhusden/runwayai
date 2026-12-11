import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Eye, PlusCircle, Search, Trash2 } from 'lucide-react'

import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { Airport, Inspection } from '../types/api'

export function InspectionHistoryPage() {
  const { user, profile } = useAuth()
  const [inspections, setInspections] = useState<Inspection[]>([])
  const [airports, setAirports] = useState<Airport[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [search, setSearch] = useState('')
  const [mineOnly, setMineOnly] = useState(false)
  const [airportId, setAirportId] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [rows, apts] = await Promise.all([
        api.listInspections({
          search: search || undefined,
          mine_only: mineOnly || undefined,
          airport_id: airportId || undefined,
          status: statusFilter || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
        }),
        api.listAirports(),
      ])
      setInspections(rows)
      setAirports(apts)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inspections')
    } finally {
      setLoading(false)
    }
  }, [search, mineOnly, airportId, statusFilter, dateFrom, dateTo])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleDelete = async (id: string) => {
    if (!window.confirm('Delete this inspection and its stored Supabase images?')) return
    try {
      await api.deleteInspection(id)
      setInspections((prev) => prev.filter((item) => item.id !== id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">Inspection History</h1>
          <p className="text-sm text-slate-400">
            Search, filter, and inspect historical runway inspection records.
          </p>
        </div>
        {profile?.role !== 'viewer' && (
          <Link
            to="/inspections/new"
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400"
          >
            <PlusCircle className="h-4 w-4" />
            New Inspection
          </Link>
        )}
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-[#0F172A] p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search airport, runway, section, notes..."
            className="w-full rounded-lg border border-slate-700 bg-[#070D19] py-2 pl-9 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
          />
        </div>

        <select
          value={airportId}
          onChange={(e) => setAirportId(e.target.value)}
          className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
        >
          <option value="">All Airports</option>
          {airports.map((a) => (
            <option key={a.id} value={a.id}>
              {a.airport_name} {a.airport_code ? `(${a.airport_code})` : ''}
            </option>
          ))}
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="uploaded">Uploaded</option>
          <option value="analyzing">Analyzing</option>
          <option value="analyzed">Analyzed</option>
          <option value="failed">Failed</option>
        </select>

        <div className="flex gap-2">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="Date from"
            className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-2 py-2 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="Date to"
            className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-2 py-2 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
          />
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-slate-300 lg:col-span-5">
          <input
            type="checkbox"
            checked={mineOnly}
            onChange={(e) => setMineOnly(e.target.checked)}
            className="rounded border-slate-600 bg-[#070D19] text-sky-500"
          />
          Show only inspections I created
        </label>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#0F172A]">
        {loading ? (
          <p className="py-12 text-center text-xs text-slate-400">Loading inspection history...</p>
        ) : inspections.length === 0 ? (
          <p className="py-12 text-center text-xs text-slate-400">
            No matching inspections found.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-[#0B1324] text-slate-400">
                  <th className="px-4 py-3 font-medium">Date</th>
                  <th className="px-4 py-3 font-medium">Airport</th>
                  <th className="px-4 py-3 font-medium">Runway</th>
                  <th className="px-4 py-3 font-medium">Section</th>
                  <th className="px-4 py-3 font-medium">Images</th>
                  <th className="px-4 py-3 font-medium">Defects</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {inspections.map((item) => {
                  const canModify = item.user_id === user?.id || profile?.role === 'admin'
                  return (
                    <tr key={item.id} className="hover:bg-slate-800/30">
                      <td className="px-4 py-3 font-mono text-slate-300">{item.inspection_date}</td>
                      <td className="px-4 py-3 text-slate-100">
                        {item.airport_name}
                        {item.airport_code ? (
                          <span className="ml-1.5 font-mono text-sky-400">
                            ({item.airport_code})
                          </span>
                        ) : null}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-200">
                        {item.runway_identifier}
                      </td>
                      <td className="px-4 py-3 text-slate-300">{item.runway_section}</td>
                      <td className="px-4 py-3 font-mono text-slate-300">{item.image_count}</td>
                      <td className="px-4 py-3 font-mono text-slate-300">
                        {item.defect_count ?? 0}
                        {(item.critical_high_count ?? 0) > 0 && (
                          <span className="ml-1.5 rounded bg-red-500/15 px-1.5 py-0.5 text-[10px] text-red-300">
                            {item.critical_high_count} crit/high
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <Link
                            to={`/inspections/${item.id}`}
                            className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-slate-200 hover:border-sky-500/50 hover:text-sky-300"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Open
                          </Link>
                          {canModify && (
                            <button
                              type="button"
                              onClick={() => handleDelete(item.id)}
                              className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-slate-400 hover:border-red-500/50 hover:text-red-300"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
