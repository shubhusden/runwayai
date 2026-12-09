import type { Defect, DefectCategory, ReviewStatus } from '../types/api'

export const CATEGORY_ORDER: DefectCategory[] = [
  'surface_crack',
  'pothole_deterioration',
  'fod',
  'standing_water',
  'marking_deterioration',
]

export const CATEGORY_LABELS: Record<DefectCategory, string> = {
  surface_crack: 'Surface Crack',
  pothole_deterioration: 'Pothole / Deterioration',
  fod: 'FOD',
  standing_water: 'Standing Water',
  marking_deterioration: 'Marking Deterioration',
}

/** Box colours on the photo. Same as the server-drawn annotated JPEG (ml/runway_cv/annotate.py). */
export const CATEGORY_COLORS: Record<DefectCategory, string> = {
  surface_crack: '#FBBF24',
  pothole_deterioration: '#F97316',
  fod: '#E879F9',
  standing_water: '#38BDF8',
  marking_deterioration: '#F1F5F9',
}

export const REVIEW_LABELS: Record<ReviewStatus, string> = {
  pending: 'Not reviewed',
  confirmed: 'Confirmed',
  false_positive: 'False positive',
}

export function defectTitle(d: Defect): string {
  return CATEGORY_LABELS[d.defect_category] ?? d.defect_category
}

export function confidenceText(d: Defect): string {
  if (d.detection_source === 'manual') return 'missed by detector'
  if (d.confidence_score === null) return 'no model confidence'
  return `conf ${d.confidence_score.toFixed(2)}`
}
