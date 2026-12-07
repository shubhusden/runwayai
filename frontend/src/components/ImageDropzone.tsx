import React, { useRef, useState } from 'react'
import { AlertTriangle, FileImage, Trash2, UploadCloud } from 'lucide-react'

import { validateImageFile } from '../services/supabase'

export interface QueuedImageFile {
  id: string
  file: File
  previewUrl: string
}

interface ImageDropzoneProps {
  files: QueuedImageFile[]
  onAddFiles: (next: QueuedImageFile[]) => void
  onRemoveFile: (id: string) => void
  disabled?: boolean
}

export function ImageDropzone({ files, onAddFiles, onRemoveFile, disabled }: ImageDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [dragging, setDragging] = useState(false)
  const [errors, setErrors] = useState<string[]>([])

  const handleFileList = (list: FileList | null) => {
    if (!list || disabled) return
    const nextQueued: QueuedImageFile[] = []
    const nextErrors: string[] = []

    Array.from(list).forEach((file) => {
      const err = validateImageFile(file)
      if (err) {
        nextErrors.push(err)
        return
      }
      nextQueued.push({
        id: `${file.name}-${file.size}-${Date.now()}-${Math.random()}`,
        file,
        previewUrl: URL.createObjectURL(file),
      })
    })

    setErrors(nextErrors)
    if (nextQueued.length > 0) {
      onAddFiles(nextQueued)
    }
  }

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(false)
    handleFileList(e.dataTransfer.files)
  }

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          if (!disabled) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => !disabled && inputRef.current?.click()}
        className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition ${
          dragging
            ? 'border-sky-400 bg-sky-500/10'
            : 'border-slate-700 bg-[#0B1324] hover:border-slate-500'
        } ${disabled ? 'cursor-not-allowed opacity-60' : ''}`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={(e) => handleFileList(e.target.files)}
          disabled={disabled}
        />
        <UploadCloud className="mx-auto mb-3 h-10 w-10 text-sky-400" />
        <p className="text-sm font-medium text-slate-100">
          Drop runway surface images here, or <span className="text-sky-400">browse files</span>
        </p>
        <p className="mt-1 font-mono text-xs text-slate-400">
          Direct browser-to-Supabase private bucket upload · JPG, PNG, WEBP · Max 25 MB per image
        </p>
      </div>

      {errors.length > 0 && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-200">
          <div className="mb-1 flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-4 w-4 text-red-400" />
            Rejected files
          </div>
          <ul className="list-disc space-y-0.5 pl-5">
            {errors.map((err, idx) => (
              <li key={idx}>{err}</li>
            ))}
          </ul>
        </div>
      )}

      {files.length > 0 && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {files.map((item) => (
            <div
              key={item.id}
              className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#0F172A] p-2.5"
            >
              <div className="flex min-w-0 items-center gap-3">
                <img
                  src={item.previewUrl}
                  alt={item.file.name}
                  className="h-12 w-16 rounded object-cover border border-slate-700"
                />
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-slate-100">{item.file.name}</p>
                  <p className="flex items-center gap-1 font-mono text-[11px] text-slate-400">
                    <FileImage className="h-3 w-3" />
                    {(item.file.size / (1024 * 1024)).toFixed(2)} MB
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  URL.revokeObjectURL(item.previewUrl)
                  onRemoveFile(item.id)
                }}
                disabled={disabled}
                className="rounded p-1.5 text-slate-400 hover:bg-red-500/10 hover:text-red-400"
                title="Remove file"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
