import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  FilterX,
  PlusCircle,
  ScanSearch,
  Search,
  Trash2,
} from 'lucide-react'

import { AirportRunwaySelects, useAirportRunways } from '../components/AirfieldFilterBar'
import { CATEGORY_LABELS, CATEGORY_ORDER } from '../components/defectStyles'
import { SeverityBadge } from '../components/SeverityBadge'
import { SEVERITY_LABELS } from '../components/severityStyles'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type {
  DefectCategory,
  DefectHistoryItem,
  Inspection,
  ReviewStatus,
  Severity,
} from '../types/api'

type HistoryTab = 'inspections' | 'defects'
type InspectionSort = 'date_desc' | 'date_asc' | 'defects_desc' | 'urgent_desc'

const PAGE_SIZE = 25

export function InspectionHistoryPage() {
  const { user, profile } = useAuth()
  const [tab, setTab] = useState<HistoryTab>('inspections')

  // Shared airfield + date filters
  const [airportId, setAirportId] = useState('')
  const [runwayId, setRunwayId] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const { airports, runways } = useAirportRunways(airportId)

  // Inspections tab state
  const [search, setSearch] = useState('')
  const [mineOnly, setMineOnly] = useState(false)
  const [statusFilter, setStatusFilter] = useState('')
  const [sortBy, setSortBy] = useState<InspectionSort>('date_desc')
  const [inspections, setInspections] = useState<Inspection[]>([])

  // Defect log tab state
  const [defectCategory, setDefectCategory] = useState<DefectCategory | ''>('')
  const [severityFilter, setSeverityFilter] = useState<Severity | ''>('')
  const [reviewFilter, setReviewFilter] = useState<ReviewStatus | ''>('')
  const [includeDemo, setIncludeDemo] = useState(false)
  const [offset, setOffset] = useState(0)
  const [defects, setDefects] = useState<DefectHistoryItem[]>([])
  const [defectTotal, setDefectTotal] = useState(0)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadInspections = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const rows = await api.listInspections({
        search: search || undefined,
        mine_only: mineOnly || undefined,
        airport_id: airportId || undefined,
        runway_id: runwayId || undefined,
        status: statusFilter || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      })
      setInspections(rows)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inspections')
    } finally {
      setLoading(false)
    }
  }, [search, mineOnly, airportId, runwayId, statusFilter, dateFrom, dateTo])

  const loadDefects = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const page = await api.listDefects({
        airport_id: airportId || undefined,
        runway_id: runwayId || undefined,
        defect_category: defectCategory || undefined,
        severity: severityFilter || undefined,
        review_status: reviewFilter || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        include_demo: includeDemo,
        limit: PAGE_SIZE,
        offset,
      })
      setDefects(page.items)
      setDefectTotal(page.total)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load defect history')
    } finally {
      setLoading(false)
    }
  }, [
    airportId,
    runwayId,
    defectCategory,
    severityFilter,
    reviewFilter,
    dateFrom,
    dateTo,
    includeDemo,
    offset,
  ])

  useEffect(() => {
    if (tab === 'inspections') {
      loadInspections()
    } else {
      loadDefects()
    }
  }, [tab, loadInspections, loadDefects])

  useEffect(() => {
    setOffset(0)
  }, [airportId, runwayId, defectCategory, severityFilter, reviewFilter, dateFrom, dateTo, includeDemo])

  const sortedInspections = useMemo(() => {
    const items = [...inspections]
    if (sortBy === 'date_asc') {
      items.sort((a, b) => a.inspection_date.localeCompare(b.inspection_date))
    } else if (sortBy === 'defects_desc') {
      items.sort((a, b) => (b.defect_count ?? 0) - (a.defect_count ?? 0))
    } else if (sortBy === 'urgent_desc') {
      items.sort(
        (a, b) =>
          (b.critical_high_count ?? 0) - (a.critical_high_count ?? 0) ||
          (b.defect_count ?? 0) - (a.defect_count ?? 0),
      )
    }
    return items
  }, [inspections, sortBy])

  const clearFilters = () => {
    setSearch('')
    setMineOnly(false)
    setAirportId('')
    setRunwayId('')
    setStatusFilter('')
    setDateFrom('')
    setDateTo('')
    setDefectCategory('')
    setSeverityFilter('')
    setReviewFilter('')
    setIncludeDemo(false)
    setOffset(0)
  }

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
          <h1 className="text-xl font-semibold text-slate-100">Inspection &amp; Defect History</h1>
          <p className="text-sm text-slate-400">
            Search, filter, and audit historical runway inspections and persistent defect logs.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex rounded-lg border border-slate-700 bg-[#0F172A] p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setTab('inspections')}
              className={`rounded-md px-3 py-1.5 font-medium transition ${
                tab === 'inspections' ? 'bg-sky-500 text-slate-950' : 'text-slate-300 hover:text-white'
              }`}
            >
              Inspections ({inspections.length})
            </button>
            <button
              type="button"
              onClick={() => setTab('defects')}
              className={`rounded-md px-3 py-1.5 font-medium transition ${
                tab === 'defects' ? 'bg-sky-500 text-slate-950' : 'text-slate-300 hover:text-white'
              }`}
            >
              Defect Log
            </button>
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
      </div>

      {/* Filters */}
      <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0F172A] p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          {tab === 'inspections' ? (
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
          ) : (
            <>
              <select
                value={defectCategory}
                onChange={(e) => setDefectCategory(e.target.value as DefectCategory | '')}
                aria-label="Filter by category"
                className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
              >
                <option value="">All Categories</option>
                {CATEGORY_ORDER.map((c) => (
                  <option key={c} value={c}>
                    {CATEGORY_LABELS[c]}
                  </option>
                ))}
              </select>

              <select
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value as Severity | '')}
                aria-label="Filter by severity"
                className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
              >
                <option value="">All Severities</option>
                {(['critical', 'high', 'medium', 'low', 'unassessed'] as const).map((s) => (
                  <option key={s} value={s}>
                    {SEVERITY_LABELS[s]}
                  </option>
                ))}
              </select>
            </>
          )}

          <AirportRunwaySelects
            airports={airports}
            runways={runways}
            airportId={airportId}
            runwayId={runwayId}
            onAirportChange={setAirportId}
            onRunwayChange={setRunwayId}
          />

          <div className="flex gap-2 lg:col-span-2">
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
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 pt-3 text-xs">
          {tab === 'inspections' ? (
            <div className="flex flex-wrap items-center gap-3">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
              >
                <option value="">All Statuses</option>
                <option value="draft">Draft</option>
                <option value="uploaded">Uploaded</option>
                <option value="analyzing">Analyzing</option>
                <option value="analyzed">Analyzed</option>
                <option value="failed">Failed</option>
              </select>

              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as InspectionSort)}
                aria-label="Sort inspections"
                className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
              >
                <option value="date_desc">Sort: Newest date</option>
                <option value="date_asc">Sort: Oldest date</option>
                <option value="urgent_desc">Sort: Critical/High first</option>
                <option value="defects_desc">Sort: Most defects</option>
              </select>

              <label className="inline-flex items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  checked={mineOnly}
                  onChange={(e) => setMineOnly(e.target.checked)}
                  className="rounded border-slate-600 bg-[#070D19] text-sky-500"
                />
                Only my inspections
              </label>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <select
                value={reviewFilter}
                onChange={(e) => setReviewFilter(e.target.value as ReviewStatus | '')}
                aria-label="Filter by review status"
                className="rounded-lg border border-slate-700 bg-[#070D19] px-3 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
              >
                <option value="">All Review States</option>
                <option value="pending">Pending review</option>
                <option value="confirmed">Confirmed</option>
                <option value="false_positive">False positive</option>
              </select>

              <label className="inline-flex items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  checked={includeDemo}
                  onChange={(e) => setIncludeDemo(e.target.checked)}
                  className="rounded border-slate-600 bg-[#070D19] text-sky-500"
                />
                Include demo detections
              </label>
            </div>
          )}

          <button
            type="button"
            onClick={clearFilters}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
          >
            <FilterX className="h-3.5 w-3.5" />
            Clear filters
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          {error}
        </div>
      )}

      {tab === 'inspections' ? (
        <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#0F172A]">
          {loading ? (
            <p className="py-12 text-center text-xs text-slate-400">Loading inspection history...</p>
          ) : sortedInspections.length === 0 ? (
            <p className="py-12 text-center text-xs text-slate-400">No matching inspections found.</p>
          ) : (
            <>
              {/* Mobile Cards */}
              <div className="divide-y divide-slate-800 md:hidden">
                {sortedInspections.map((item) => {
                  const canModify = item.user_id === user?.id || profile?.role === 'admin'
                  return (
                    <div key={item.id} className="space-y-2 p-4 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-slate-300">{item.inspection_date}</span>
                        <StatusBadge status={item.status} />
                      </div>
                      <div className="font-medium text-slate-100">
                        {item.airport_name}
                        {item.airport_code ? (
                          <span className="ml-1 font-mono text-sky-400">({item.airport_code})</span>
                        ) : null}
                      </div>
                      <div className="text-slate-400">
                        RWY <span className="font-mono text-slate-200">{item.runway_identifier}</span> ·{' '}
                        {item.runway_section}
                      </div>
                      <div className="flex items-center justify-between pt-1">
                        <span className="font-mono text-slate-400">
                          {item.image_count} img · {item.defect_count ?? 0} defects
                        </span>
                        <div className="flex items-center gap-2">
                          <Link
                            to={`/inspections/${item.id}`}
                            className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-slate-200"
                          >
                            <Eye className="h-3.5 w-3.5" /> Open
                          </Link>
                          {canModify && (
                            <button
                              type="button"
                              onClick={() => handleDelete(item.id)}
                              className="rounded border border-slate-700 p-1 text-slate-400 hover:text-red-300"
                              aria-label="Delete inspection"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>

              {/* Desktop Table */}
              <div className="hidden overflow-x-auto md:block">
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
                    {sortedInspections.map((item) => {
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
                              {item.status === 'analyzed' && (
                                <Link
                                  to={`/analysis/${item.id}`}
                                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-slate-200 hover:border-sky-500/50 hover:text-sky-300"
                                  title="Open in Defect Analysis"
                                >
                                  <ScanSearch className="h-3.5 w-3.5" />
                                </Link>
                              )}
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
            </>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#0F172A]">
            {loading ? (
              <p className="py-12 text-center text-xs text-slate-400">Loading persistent defect log...</p>
            ) : defects.length === 0 ? (
              <p className="py-12 text-center text-xs text-slate-400">
                No defect records match these filters.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[780px] text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 bg-[#0B1324] text-slate-400">
                      <th className="px-4 py-3 font-medium">Date</th>
                      <th className="px-4 py-3 font-medium">Airfield / Section</th>
                      <th className="px-4 py-3 font-medium">Category</th>
                      <th className="px-4 py-3 font-medium">Severity</th>
                      <th className="px-4 py-3 font-medium">Source</th>
                      <th className="px-4 py-3 font-medium">Review</th>
                      <th className="px-4 py-3 text-right font-medium">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {defects.map((d) => (
                      <tr key={d.id} className="hover:bg-slate-800/30">
                        <td className="px-4 py-3 font-mono text-slate-300">{d.inspection_date || '—'}</td>
                        <td className="px-4 py-3 text-slate-200">
                          {d.airport_code ? `${d.airport_code} · ` : ''}
                          {d.airport_name || 'Unknown'} ·{' '}
                          <span className="font-mono text-sky-300">{d.runway_identifier}</span> ·{' '}
                          <span className="text-slate-400">{d.runway_section}</span>
                        </td>
                        <td className="px-4 py-3 font-medium text-slate-100">
                          {CATEGORY_LABELS[d.defect_category]}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-2">
                            <SeverityBadge severity={d.severity} verified={d.is_verified_criteria} source={d.severity_source} />
                            {d.severity_score != null && (
                              <span className="font-mono text-[11px] text-slate-400">
                                {d.severity_score}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-300">
                          {d.detection_source}
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-300">
                          {d.review_status}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Link
                            to={`/analysis/${d.inspection_id}?image=${d.image_id}`}
                            className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                          >
                            Open <ScanSearch className="h-3.5 w-3.5" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>
              Showing {defects.length ? offset + 1 : 0}–{offset + defects.length} of {defectTotal} defect(s)
            </span>
            <div className="inline-flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset((v) => Math.max(0, v - PAGE_SIZE))}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= defectTotal}
                onClick={() => setOffset((v) => v + PAGE_SIZE)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
