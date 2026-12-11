import React, { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Loader2, Maximize2, Save, ScanSearch, Trash2, Upload } from 'lucide-react'

import { DetectionOverlay } from '../components/DetectionOverlay'
import { ImageDropzone, type QueuedImageFile } from '../components/ImageDropzone'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import { uploadInspectionImageToStorage } from '../services/supabase'
import type { InspectionDetail } from '../types/api'

export function InspectionDetailPage() {
  const { inspectionId } = useParams<{ inspectionId: string }>()
  const navigate = useNavigate()
  const { user, profile } = useAuth()

  const [inspection, setInspection] = useState<InspectionDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [section, setSection] = useState('')
  const [date, setDate] = useState('')
  const [notes, setNotes] = useState('')
  const [savingMeta, setSavingMeta] = useState(false)

  const [queuedFiles, setQueuedFiles] = useState<QueuedImageFile[]>([])
  const [uploading, setUploading] = useState(false)
  const [analyzingIds, setAnalyzingIds] = useState<Set<string>>(new Set())
  const [refreshedIds, setRefreshedIds] = useState<Set<string>>(new Set())

  const refreshSignedUrls = useCallback(
    async (imageId: string) => {
      if (!inspectionId || refreshedIds.has(imageId)) return
      setRefreshedIds((prev) => new Set(prev).add(imageId))
      try {
        const fresh = await api.refreshImageSignedUrls(inspectionId, imageId)
        setInspection((prev) =>
          prev
            ? {
                ...prev,
                images: prev.images.map((img) =>
                  img.id === imageId
                    ? {
                        ...img,
                        original_signed_url: fresh.original_signed_url ?? img.original_signed_url,
                        annotated_signed_url: fresh.annotated_signed_url ?? img.annotated_signed_url,
                        signed_url_expires_at: fresh.expires_at,
                      }
                    : img,
                ),
              }
            : prev,
        )
      } catch {
        // leave current URL as-is
      }
    },
    [inspectionId, refreshedIds],
  )

  const loadInspection = useCallback(async () => {
    if (!inspectionId) return
    setLoading(true)
    setError(null)
    try {
      const detail = await api.getInspection(inspectionId)
      setInspection(detail)
      setSection(detail.runway_section)
      setDate(detail.inspection_date)
      setNotes(detail.notes ?? '')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load inspection')
    } finally {
      setLoading(false)
    }
  }, [inspectionId])

  useEffect(() => {
    loadInspection()
  }, [loadInspection])

  const canModify =
    Boolean(inspection) && (inspection?.user_id === user?.id || profile?.role === 'admin')

  const handleSaveMetadata = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inspectionId || !canModify) return
    setSavingMeta(true)
    setError(null)
    try {
      const updated = await api.updateInspection(inspectionId, {
        inspection_date: date,
        runway_section: section,
        notes,
      })
      setInspection(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update metadata')
    } finally {
      setSavingMeta(false)
    }
  }

  const handleUploadMore = async () => {
    if (!inspectionId || !user || queuedFiles.length === 0) return
    setUploading(true)
    setError(null)
    try {
      for (const item of queuedFiles) {
        const uploaded = await uploadInspectionImageToStorage(user.id, inspectionId, item.file)
        await api.registerInspectionImage(inspectionId, {
          storage_path: uploaded.storagePath,
          original_filename: uploaded.originalFilename,
          content_type: uploaded.contentType,
          file_size_bytes: uploaded.fileSizeBytes,
          width_px: uploaded.widthPx,
          height_px: uploaded.heightPx,
        })
        URL.revokeObjectURL(item.previewUrl)
      }
      setQueuedFiles([])
      await loadInspection()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  const analyzeImages = async (imageIds: string[]) => {
    if (!inspectionId || imageIds.length === 0) return
    setError(null)
    setAnalyzingIds(new Set(imageIds))
    try {
      // One request per image keeps each call inside Vercel's function time limit.
      for (const id of imageIds) {
        await api.analyzeInspectionImage(inspectionId, id)
        setAnalyzingIds((prev) => {
          const next = new Set(prev)
          next.delete(id)
          return next
        })
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'AI analysis failed')
    } finally {
      setAnalyzingIds(new Set())
      await loadInspection()
    }
  }

  const handleDeleteImage = async (imageId: string) => {
    if (!inspectionId || !window.confirm('Remove this image from the inspection?')) return
    try {
      await api.deleteInspectionImage(inspectionId, imageId)
      await loadInspection()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete image')
    }
  }

  const handleDeleteInspection = async () => {
    if (!inspectionId || !window.confirm('Permanently delete this inspection?')) return
    try {
      await api.deleteInspection(inspectionId)
      navigate('/inspections')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete inspection')
    }
  }

  if (loading) {
    return <p className="py-12 text-center text-xs text-slate-400">Loading inspection details...</p>
  }

  if (!inspection) {
    return (
      <div className="space-y-4">
        <p className="text-sm text-red-300">{error || 'Inspection not found.'}</p>
        <Link to="/inspections" className="text-xs text-sky-400 hover:underline">
          Return to Inspection History
        </Link>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <Link
            to="/inspections"
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-sky-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to History
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold text-slate-100">
              {inspection.airport_name} · Runway {inspection.runway_identifier}
            </h1>
            <StatusBadge status={inspection.status} />
          </div>
          <p className="font-mono text-xs text-slate-400">ID: {inspection.id}</p>
        </div>

        {canModify && (
          <button
            type="button"
            onClick={handleDeleteInspection}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs font-medium text-red-300 hover:bg-red-500/20"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete Inspection
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-xs text-red-200">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <form
          onSubmit={handleSaveMetadata}
          className="space-y-4 rounded-xl border border-slate-800 bg-[#0F172A] p-5 lg:col-span-5"
        >
          <h2 className="text-sm font-semibold text-slate-100">Inspection Metadata</h2>

          <div>
            <label className="mb-1 block text-xs text-slate-400">Inspection Date</label>
            <input
              type="date"
              value={date}
              disabled={!canModify}
              onChange={(e) => setDate(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 font-mono text-sm text-slate-100 disabled:opacity-60"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-400">Runway Section</label>
            <input
              type="text"
              value={section}
              disabled={!canModify}
              onChange={(e) => setSection(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 disabled:opacity-60"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-400">Notes</label>
            <textarea
              rows={4}
              value={notes}
              disabled={!canModify}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#070D19] px-3 py-2 text-sm text-slate-100 disabled:opacity-60"
            />
          </div>

          {canModify && (
            <button
              type="submit"
              disabled={savingMeta}
              className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {savingMeta ? 'Saving...' : 'Save Metadata'}
            </button>
          )}
        </form>

        <div className="space-y-4 rounded-xl border border-slate-800 bg-[#0F172A] p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">
              Private Supabase Storage Imagery ({inspection.images.length})
            </h2>
            {canModify && inspection.images.length > 0 ? (
              <button
                type="button"
                onClick={() => analyzeImages(inspection.images.map((i) => i.id))}
                disabled={analyzingIds.size > 0}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
              >
                {analyzingIds.size > 0 ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <ScanSearch className="h-3.5 w-3.5" />
                )}
                {analyzingIds.size > 0 ? `Analyzing (${analyzingIds.size} left)...` : 'Run AI Analysis'}
              </button>
            ) : (
              <span className="font-mono text-[11px] text-slate-400">Signed URL Access</span>
            )}
          </div>

          {inspection.images.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-800 py-8 text-center text-xs text-slate-500">
              No runway images attached yet.
            </p>
          ) : (
            <div className="grid grid-cols-1 gap-4">
              {inspection.images.map((img) => (
                <div
                  key={img.id}
                  className="overflow-hidden rounded-lg border border-slate-800 bg-[#070D19]"
                >
                  {img.original_signed_url && img.analyzed_at ? (
                    <div className="p-3">
                      <DetectionOverlay
                        imageUrl={img.original_signed_url}
                        alt={img.original_filename}
                        defects={img.defects ?? []}
                        mode={img.inference_mode}
                        onImageError={() => refreshSignedUrls(img.id)}
                      />
                    </div>
                  ) : img.original_signed_url ? (
                    <img
                      src={img.original_signed_url}
                      alt={img.original_filename}
                      onError={() => refreshSignedUrls(img.id)}
                      className="h-44 w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-44 items-center justify-center text-xs text-slate-500">
                      Signed URL unavailable
                    </div>
                  )}
                  <div className="flex items-center justify-between p-3">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-medium text-slate-100">
                        {img.original_filename}
                      </p>
                      <p className="font-mono text-[11px] text-slate-400">
                        {(img.file_size_bytes / (1024 * 1024)).toFixed(2)} MB
                        {img.width_px && img.height_px ? ` · ${img.width_px}x${img.height_px}` : ''}
                        {img.analyzed_at
                          ? ` · ${img.inference_mode === 'demo' ? 'DEMO' : 'YOLO'} ${img.model_version ?? ''}`
                          : ' · not analyzed'}
                      </p>
                    </div>
                    <div className="flex items-center gap-1">
                      {img.analyzed_at && (
                        <Link
                          to={`/analysis/${inspection.id}?image=${img.id}`}
                          className="rounded p-1.5 text-slate-400 hover:bg-sky-500/10 hover:text-sky-300"
                          title="Open in Defect Analysis (zoom, filters, review)"
                        >
                          <Maximize2 className="h-4 w-4" />
                        </Link>
                      )}
                      {canModify && (
                        <button
                          type="button"
                          onClick={() => analyzeImages([img.id])}
                          disabled={analyzingIds.size > 0}
                          className="rounded p-1.5 text-slate-400 hover:bg-sky-500/10 hover:text-sky-300 disabled:opacity-40"
                          title={img.analyzed_at ? 'Re-run AI analysis' : 'Run AI analysis'}
                        >
                          {analyzingIds.has(img.id) ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <ScanSearch className="h-4 w-4" />
                          )}
                        </button>
                      )}
                      {canModify && (
                        <button
                          type="button"
                          onClick={() => handleDeleteImage(img.id)}
                          className="rounded p-1.5 text-slate-400 hover:bg-red-500/10 hover:text-red-400"
                          title="Delete image"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {canModify && (
            <div className="space-y-3 border-t border-slate-800 pt-4">
              <ImageDropzone
                files={queuedFiles}
                onAddFiles={(next) => setQueuedFiles((prev) => [...prev, ...next])}
                onRemoveFile={(id) =>
                  setQueuedFiles((prev) => prev.filter((item) => item.id !== id))
                }
                disabled={uploading}
              />
              {queuedFiles.length > 0 && (
                <button
                  type="button"
                  onClick={handleUploadMore}
                  disabled={uploading}
                  className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
                >
                  {uploading ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Upload className="h-3.5 w-3.5" />
                  )}
                  {uploading ? 'Uploading...' : `Upload ${queuedFiles.length} Image(s)`}
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
