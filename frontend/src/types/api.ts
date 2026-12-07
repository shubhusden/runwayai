export type UserRole = 'inspector' | 'admin' | 'researcher' | 'viewer'

export type InspectionStatus = 'draft' | 'uploaded' | 'analyzing' | 'analyzed' | 'failed'

export interface Profile {
  id: string
  email: string
  full_name: string
  role: UserRole
  created_at?: string | null
}

export interface Airport {
  id: string
  airport_name: string
  airport_code?: string | null
  location?: string | null
  created_at?: string | null
}

export interface Runway {
  id: string
  airport_id: string
  runway_identifier: string
  runway_length?: number | null
  runway_width?: number | null
  created_at?: string | null
}

export interface InspectionImage {
  id: string
  inspection_id: string
  original_image_path: string
  annotated_image_path?: string | null
  original_filename: string
  content_type: string
  file_size_bytes: number
  width_px?: number | null
  height_px?: number | null
  inference_mode?: string | null
  model_version?: string | null
  uploaded_at?: string | null
  original_signed_url?: string | null
  annotated_signed_url?: string | null
}

export interface Inspection {
  id: string
  user_id: string
  airport_id: string
  runway_id: string
  airport_name?: string | null
  airport_code?: string | null
  runway_identifier?: string | null
  inspection_date: string
  runway_section: string
  notes?: string | null
  status: InspectionStatus
  image_count: number
  created_at?: string | null
  updated_at?: string | null
}

export interface InspectionDetail extends Inspection {
  images: InspectionImage[]
}

export interface HealthStatus {
  status: string
  app_name: string
  environment: string
  deployment_platform: string
  supabase_configured: boolean
  ai_inference_mode: string
  timestamp: string
}
