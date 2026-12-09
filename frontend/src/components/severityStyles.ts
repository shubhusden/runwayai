import type { Severity, SeverityLevel } from '../types/api'

/** Most to least urgent. */
export const SEVERITY_LEVELS: SeverityLevel[] = ['critical', 'high', 'medium', 'low']

export const SEVERITY_LABELS: Record<Severity, string> = {
  critical: 'Critical',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  unassessed: 'Not assessed',
}

/**
 * Ordinal one-hue ramp (validated: monotone lightness, adjacent ΔL >= 0.06,
 * light end >= 2:1 on the #0F172A surface). Brighter = more urgent on the dark
 * UI. Severity is never shown by colour alone: every badge carries its label.
 */
export const SEVERITY_COLORS: Record<Severity, string> = {
  critical: '#ff9a7f',
  high: '#ec6a4f',
  medium: '#c4523f',
  low: '#8f4437',
  unassessed: '#475569',
}
