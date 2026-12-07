import { createClient, type SupabaseClient } from '@supabase/supabase-js'

const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL ?? '').trim()
const supabaseAnonKey = (import.meta.env.VITE_SUPABASE_ANON_KEY ?? '').trim()

export const isSupabaseConfigured = Boolean(supabaseUrl && supabaseAnonKey)

export const SUPABASE_ORIGINALS_BUCKET = 'inspection-originals'
export const MAX_UPLOAD_BYTES = 25 * 1024 * 1024
export const ALLOWED_IMAGE_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp'])
export const ALLOWED_EXTENSIONS = new Set(['jpg', 'jpeg', 'png', 'webp'])

export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(supabaseUrl, supabaseAnonKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    })
  : null

export function validateImageFile(file: File): string | null {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!ALLOWED_EXTENSIONS.has(ext)) {
    return `${file.name}: unsupported extension '.${ext}'. Allowed: JPG, JPEG, PNG, WEBP.`
  }
  if (file.type && !ALLOWED_IMAGE_TYPES.has(file.type.toLowerCase())) {
    return `${file.name}: unsupported MIME type '${file.type}'.`
  }
  if (file.size <= 0) {
    return `${file.name}: file is empty.`
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return `${file.name}: exceeds 25 MB limit (${(file.size / (1024 * 1024)).toFixed(1)} MB).`
  }
  return null
}

async function readImageDimensions(file: File): Promise<{ width?: number; height?: number }> {
  try {
    const bitmap = await createImageBitmap(file)
    const dims = { width: bitmap.width, height: bitmap.height }
    bitmap.close()
    return dims
  } catch {
    return {}
  }
}

function sanitizeFilename(name: string): string {
  return name.replace(/[^a-zA-Z0-9._-]/g, '_')
}

export interface DirectUploadResult {
  storagePath: string
  originalFilename: string
  contentType: string
  fileSizeBytes: number
  widthPx?: number
  heightPx?: number
}

/**
 * Uploads an image directly from browser -> private Supabase Storage bucket,
 * bypassing Vercel function payload limits.
 */
export async function uploadInspectionImageToStorage(
  userId: string,
  inspectionId: string,
  file: File,
): Promise<DirectUploadResult> {
  if (!supabase) {
    throw new Error('Supabase client is not configured. Check VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY.')
  }

  const validationError = validateImageFile(file)
  if (validationError) {
    throw new Error(validationError)
  }

  const uniquePrefix = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}`
  const safeName = sanitizeFilename(file.name)
  const storagePath = `${userId}/${inspectionId}/${uniquePrefix}_${safeName}`
  const ext = file.name.split('.').pop()?.toLowerCase() ?? 'jpeg'
  const fallbackMime = ext === 'png' ? 'image/png' : ext === 'webp' ? 'image/webp' : 'image/jpeg'
  const contentType = file.type || fallbackMime

  const dims = await readImageDimensions(file)

  const { error } = await supabase.storage
    .from(SUPABASE_ORIGINALS_BUCKET)
    .upload(storagePath, file, {
      contentType,
      upsert: false,
    })

  if (error) {
    throw new Error(`Storage upload failed for ${file.name}: ${error.message}`)
  }

  return {
    storagePath,
    originalFilename: file.name,
    contentType,
    fileSizeBytes: file.size,
    widthPx: dims.width,
    heightPx: dims.height,
  }
}
