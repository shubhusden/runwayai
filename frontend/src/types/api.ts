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

export type DefectCategory =
  | 'surface_crack'
  | 'pothole_deterioration'
  | 'fod'
  | 'standing_water'
  | 'marking_deterioration'

export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'unassessed'

export type InferenceMode = 'demo' | 'yolo'

export interface DefectBoundingBox {
  x1: number
  y1: number
  x2: number
  y2: number
  x1_norm: number
  y1_norm: number
  x2_norm: number
  y2_norm: number
  coordinate_space?: string
}

export interface Defect {
  id: string
  image_id: string
  defect_category: DefectCategory
  class_name?: string | null
  /** Model confidence. Null for demo output. Never a severity. */
  confidence_score: number | null
  bounding_box: DefectBoundingBox
  severity: Severity
  measured_dimensions?: { area_px?: number; area_ratio?: number; units?: string } | null
  is_verified_criteria: boolean
  severity_rationale?: string | null
  is_demo: boolean
  model_version?: string | null
  created_at?: string | null
}

export interface ImageAnalysis {
  inspection_id: string
  image_id: string
  inference_mode: InferenceMode
  model_version?: string | null
  demo_notice?: string | null
  analyzed_at: string
  annotated_signed_url?: string | null
  defect_count: number
  defects: Defect[]
  warnings: string[]
  timing_ms: Record<string, number>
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
  inference_mode?: InferenceMode | null
  model_version?: string | null
  uploaded_at?: string | null
  analyzed_at?: string | null
  original_signed_url?: string | null
  annotated_signed_url?: string | null
  defects?: Defect[]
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
  ai_inference_configured?: boolean
  timestamp: string
}
