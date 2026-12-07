import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertCircle, CheckCircle2, Loader2, Upload } from 'lucide-react'

import { ImageDropzone, type QueuedImageFile } from '../components/ImageDropzone'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import { uploadInspectionImageToStorage } from '../services/supabase'
import type { Airport, Runway } from '../types/api'

export function NewInspectionPage() {
  const { user, profile } = useAuth()
  const navigate = useNavigate()

  const [airports, setAirports] = useState<Airport[]>([])
  const [runways, setRunways] = useState<Runway[]>([])
  const [useExistingAirport, setUseExistingAirport] = useState(false)

  const [airportId, setAirportId] = useState('')
  const [runwayId, setRunwayId] = useState('')
  const [airportName, setAirportName] = useState('')
  const [airportCode, setAirportCode] = useState('')
  const [runwayIdentifier, setRunwayIdentifier] = useState('')
  const [inspectionDate, setInspectionDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [runwaySection, setRunwaySection] = useState('')
  const [notes, setNotes] = useState('')

  const [queuedFiles, setQueuedFiles] = useState<QueuedImageFile[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [progressMsg, setProgressMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .listAirports()
      .then((rows) => {
        setAirports(rows)
        if (rows.length > 0) {
          setUseExistingAirport(true)
          setAirportId(rows[0].id)
        }
      })
      .catch(() => {
        setAirports([])
      })
  }, [])

  useEffect(() => {
    if (!useExistingAirport || !airportId) {
      setRunways([])
      setRunwayId('')
      return
    }
    api
      .listRunways(airportId)
      .then((rows) => {
        setRunways(rows)
        setRunwayId(rows[0]?.id ?? '')
      })
      .catch(() => setRunways([]))
  }, [useExistingAirport, airportId])

  if (profile?.role === 'viewer') {
    return (
      <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-6 text-sm text-amber-200">
        Viewer accounts have read-only permissions and cannot create new inspections.
      </div>
    )
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!user) return
    setError(null)
    setSubmitting(true)

    try {
      setProgressMsg('Creating inspection record in Supabase...')
      const created = await api.createInspection(
        useExistingAirport && airportId && runwayId
          ? {
              airport_id: airportId,
              runway_id: runwayId,
              inspection_date: inspectionDate,
              runway_section: runwaySection,
              notes: notes || undefined,
            }
          : {
              airport_name:
                useExistingAirport && airportId
                  ? airports.find((a) => a.id === airportId)?.airport_name
                  : airportName,
              airport_code:
                useExistingAirport && airportId
                  ? (airports.find((a) => a.id === airportId)?.airport_code ?? undefined)
                  : airportCode || undefined,
              runway_identifier: runwayIdentifier,
              inspection_date: inspectionDate,
              runway_section: runwaySection,
              notes: notes || undefined,
            },
      )

      for (let i = 0; i < queuedFiles.length; i += 1) {
        const item = queuedFiles[i]
        setProgressMsg(`Uploading image ${i + 1} of ${queuedFiles.length} directly to Supabase...`)
        const uploaded = await uploadInspectionImageToStorage(user.id, created.id, item.file)
        await api.registerInspectionImage(created.id, {
          storage_path: uploaded.storagePath,
          original_filename: uploaded.originalFilename,
          content_type: uploaded.contentType,
          file_size_bytes: uploaded.fileSizeBytes,
          width_px: uploaded.widthPx,
          height_px: uploaded.heightPx,
        })
      }

      navigate(`/inspections/${created.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create inspection')
    } finally {
      setSubmitting(false)
      setProgressMsg(null)
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-100">New Runway Inspection</h1>
        <p className="text-sm text-slate-400">
          Record runway metadata and upload high-resolution imagery directly to private Supabase Storage.
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <span>{error}</span>
        </div>
      )}

      {progressMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-sky-500/40 bg-sky-500/10 p-4 text-xs text-sky-200">
          <Loader2 className="h-4 w-4 animate-spin text-sky-400" />
          <span>{progressMsg}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 rounded-xl border border-slate-800 bg-[#0F172A] p-5 lg:col-span-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">Inspection Metadata</h2>
            {airports.length > 0 && (
              <button
                type="button"
                onClick={() => setUseExistingAirport((v) => !v)}
                className="text-xs font-medium text-sky-400 hover:underline"
              >
                {useExistingAirport ? '+ Enter New Airport' : 'Choose Existing Airport'}
              </button>
            )}
          </div>

          {useExistingAirport && airports.length > 0 ? (
            <>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Airport</label>
                <select
                  value={airportId}
                  onChange={(e) => setAirportId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
                >
                  {airports.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.airport_name} {a.airport_code ? `(${a.airport_code})` : ''}
                    </option>
                  ))}
                </select>
              </div>
              {runways.length > 0 ? (
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">Runway</label>
                  <select
                    value={runwayId}
                    onChange={(e) => setRunwayId(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
                  >
                    {runways.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.runway_identifier}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Runway Identifier
                  </label>
                  <input
                    type="text"
                    required
                    value={runwayIdentifier}
                    onChange={(e) => setRunwayIdentifier(e.target.value)}
                    placeholder="09L/27R"
                    className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                  />
                </div>
              )}
            </>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Airport Name
                  </label>
                  <input
                    type="text"
                    required
                    value={airportName}
                    onChange={(e) => setAirportName(e.target.value)}
                    placeholder="Metro Regional Airport"
                    className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Airport Code (opt)
                  </label>
                  <input
                    type="text"
                    maxLength={10}
                    value={airportCode}
                    onChange={(e) => setAirportCode(e.target.value.toUpperCase())}
                    placeholder="KMRT"
                    className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 font-mono text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Runway Identifier
                </label>
                <input
                  type="text"
                  required
                  value={runwayIdentifier}
                  onChange={(e) => setRunwayIdentifier(e.target.value)}
                  placeholder="09L/27R"
                  className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 font-mono text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                />
              </div>
            </>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Runway Section / Location
              </label>
              <input
                type="text"
                required
                value={runwaySection}
                onChange={(e) => setRunwaySection(e.target.value)}
                placeholder="Touchdown Zone 09L"
                className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Inspection Date
              </label>
              <input
                type="date"
                required
                value={inspectionDate}
                onChange={(e) => setInspectionDate(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 font-mono text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Inspection Notes
            </label>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Weather, lighting conditions, or visual observations..."
              className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex flex-col justify-between space-y-4 rounded-xl border border-slate-800 bg-[#0F172A] p-5 lg:col-span-6">
          <div>
            <h2 className="mb-1 text-sm font-semibold text-slate-100">Runway Surface Imagery</h2>
            <p className="mb-4 text-xs text-slate-400">
              Files upload directly from your browser into Supabase&apos;s private{' '}
              <code className="font-mono text-sky-400">inspection-originals</code> bucket.
            </p>
            <ImageDropzone
              files={queuedFiles}
              onAddFiles={(next) => setQueuedFiles((prev) => [...prev, ...next])}
              onRemoveFile={(id) => setQueuedFiles((prev) => prev.filter((item) => item.id !== id))}
              disabled={submitting}
            />
          </div>

          <div className="border-t border-slate-800 pt-4">
            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Saving & Uploading...
                </>
              ) : queuedFiles.length > 0 ? (
                <>
                  <Upload className="h-4 w-4" />
                  Create Inspection & Upload {queuedFiles.length} Image
                  {queuedFiles.length > 1 ? 's' : ''}
                </>
              ) : (
                <>
                  <CheckCircle2 className="h-4 w-4" />
                  Create Draft Inspection
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
