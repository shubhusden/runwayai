import React, { useCallback, useEffect, useState } from 'react'
import { Download, FileText, Loader2, Plus, Trash2 } from 'lucide-react'

import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { Inspection, InspectionReport } from '../types/api'

export function ReportsPage() {
  const { user, profile } = useAuth()
  const [inspections, setInspections] = useState<Inspection[]>([])
  const [reports, setReports] = useState<InspectionReport[]>([])
  const [inspectionId, setInspectionId] = useState('')
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [inspRows, repRows] = await Promise.all([api.listInspections(), api.listReports()])
      setInspections(inspRows)
      setReports(repRows)
      if (inspRows.length > 0 && !inspectionId) {
        setInspectionId(inspRows[0].id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load PDF reports')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const modifiableInspections = inspections.filter(
    (i) => profile?.role === 'admin' || i.user_id === user?.id,
  )

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inspectionId) return
    setGenerating(true)
    setError(null)
    try {
      const created = await api.generateReport(inspectionId)
      setReports((prev) => [created, ...prev])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate PDF report')
    } finally {
      setGenerating(false)
    }
  }

  const handleDownload = async (report: InspectionReport) => {
    setError(null)
    try {
      const fresh = await api.refreshReportDownload(report.id)
      if (fresh.download_signed_url) {
        window.open(fresh.download_signed_url, '_blank', 'noopener,noreferrer')
      } else {
        setError('Signed download URL unavailable')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to fetch signed download URL')
    }
  }

  const handleDelete = async (id: string) => {
    if (!window.confirm('Delete this PDF report from Supabase Storage?')) return
    setError(null)
    try {
      await api.deleteReport(id)
      setReports((prev) => prev.filter((r) => r.id !== id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete report')
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">Automated PDF Reports</h1>
        <p className="text-sm text-slate-400">
          Generate aviation-styled ReportLab inspection PDFs stored in the private{' '}
          <code className="font-mono text-sky-400">inspection-reports</code> Supabase bucket.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          {error}
        </div>
      )}

      {profile?.role !== 'viewer' && (
        <form
          onSubmit={handleGenerate}
          className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-[#0F172A] p-5"
        >
          <div className="min-w-[260px] flex-1">
            <label className="mb-1 block text-xs text-slate-400">Select Inspection</label>
            <select
              value={inspectionId}
              onChange={(e) => setInspectionId(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-xs text-slate-100"
            >
              <option value="">Choose an inspection you own...</option>
              {modifiableInspections.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.inspection_date} · {i.airport_code || i.airport_name} · {i.runway_identifier} · {i.runway_section} ({i.status})
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={generating || !inspectionId}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            {generating ? 'Building PDF...' : 'Generate PDF Report'}
          </button>
        </form>
      )}

      <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#0F172A]">
        {loading ? (
          <p className="py-12 text-center text-xs text-slate-400">Loading PDF reports archive...</p>
        ) : reports.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2 py-12 text-xs text-slate-500">
            <FileText className="h-6 w-6 text-slate-600" />
            <span>No inspection PDF reports generated yet.</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-[#0B1324] text-slate-400">
                  <th className="px-4 py-3 font-medium">Inspection Date</th>
                  <th className="px-4 py-3 font-medium">Airfield / Runway</th>
                  <th className="px-4 py-3 font-medium">Storage Path</th>
                  <th className="px-4 py-3 font-medium">Generated At</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {reports.map((r) => {
                  const canDelete = profile?.role === 'admin' || r.generated_by === user?.id
                  return (
                    <tr key={r.id} className="hover:bg-slate-800/30">
                      <td className="px-4 py-3 font-mono text-slate-300">{r.inspection_date || '—'}</td>
                      <td className="px-4 py-3 text-slate-100">
                        {r.airport_code ? `${r.airport_code} · ` : ''}
                        {r.airport_name || 'Inspection'} ·{' '}
                        <span className="font-mono text-sky-300">{r.runway_identifier || '—'}</span> ·{' '}
                        <span className="text-slate-400">{r.runway_section || '—'}</span>
                        {r.includes_demo && (
                          <span className="ml-2 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                            DEMO
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-slate-400">
                        {r.report_storage_path}
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-slate-400">
                        {r.generated_at ? new Date(r.generated_at).toLocaleString() : '—'}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleDownload(r)}
                            className="inline-flex items-center gap-1 rounded border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-sky-300 hover:bg-sky-500/20"
                          >
                            <Download className="h-3.5 w-3.5" /> Download PDF
                          </button>
                          {canDelete && (
                            <button
                              type="button"
                              onClick={() => handleDelete(r.id)}
                              className="rounded border border-slate-700 p-1 text-slate-400 hover:border-red-500/50 hover:text-red-300"
                              aria-label="Delete report"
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
