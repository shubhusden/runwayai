import { useState } from 'react'
import { AlertTriangle } from 'lucide-react'

import type { Defect, DefectCategory, InferenceMode } from '../types/api'

export const CATEGORY_LABELS: Record<DefectCategory, string> = {
  surface_crack: 'Surface Crack',
  pothole_deterioration: 'Pothole / Deterioration',
  fod: 'FOD',
  standing_water: 'Standing Water',
  marking_deterioration: 'Marking Deterioration',
}

const CATEGORY_COLORS: Record<DefectCategory, string> = {
  surface_crack: '#FBBF24',
  pothole_deterioration: '#F97316',
  fod: '#E879F9',
  standing_water: '#38BDF8',
  marking_deterioration: '#F1F5F9',
}

/** Shows the original image with detection boxes drawn from normalized coordinates. */
export function DetectionOverlay({
  imageUrl,
  alt,
  defects,
  mode,
}: {
  imageUrl: string
  alt: string
  defects: Defect[]
  mode?: InferenceMode | null
}) {
  const [active, setActive] = useState<string | null>(null)
  const isDemo = mode === 'demo' || defects.some((d) => d.is_demo)

  return (
    <div className="space-y-2">
      {isDemo && <DemoBanner />}
      <div className="relative w-full overflow-hidden rounded-md bg-black">
        <img src={imageUrl} alt={alt} className="block h-auto w-full" />
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full"
          viewBox="0 0 1 1"
          preserveAspectRatio="none"
        >
          {defects.map((d) => {
            const b = d.bounding_box
            const color = CATEGORY_COLORS[d.defect_category] ?? '#FFFFFF'
            return (
              <rect
                key={d.id}
                x={b.x1_norm}
                y={b.y1_norm}
                width={Math.max(0, b.x2_norm - b.x1_norm)}
                height={Math.max(0, b.y2_norm - b.y1_norm)}
                fill={active === d.id ? `${color}33` : 'none'}
                stroke={color}
                strokeWidth={active === d.id ? 3 : 2}
                strokeDasharray={d.is_demo ? '6 4' : undefined}
                vectorEffect="non-scaling-stroke"
              />
            )
          })}
        </svg>
      </div>

      {defects.length === 0 ? (
        <p className="text-[11px] text-slate-400">
          No {isDemo ? 'demo regions' : 'detections above the confidence threshold'}.
        </p>
      ) : (
        <ul className="divide-y divide-slate-800 rounded-md border border-slate-800">
          {defects.map((d) => (
            <li
              key={d.id}
              onMouseEnter={() => setActive(d.id)}
              onMouseLeave={() => setActive(null)}
              className="flex items-center justify-between gap-2 px-2.5 py-1.5 text-[11px]"
            >
              <span className="flex items-center gap-2 text-slate-200">
                <span
                  className="h-2.5 w-2.5 rounded-sm"
                  style={{ background: CATEGORY_COLORS[d.defect_category] }}
                />
                {d.is_demo && <span className="font-mono text-amber-300">DEMO</span>}
                {CATEGORY_LABELS[d.defect_category] ?? d.defect_category}
              </span>
              <span className="font-mono text-slate-400">
                {d.confidence_score === null ? 'no model confidence' : `conf ${d.confidence_score.toFixed(2)}`}
                {' · '}
                {((d.measured_dimensions?.area_ratio ?? 0) * 100).toFixed(2)}% of frame
                {' · '}
                <span title={d.severity_rationale ?? undefined}>
                  severity {d.severity === 'unassessed' ? 'not assessed' : d.severity}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function DemoBanner() {
  return (
    <div className="flex items-start gap-2 rounded-md border border-amber-500/50 bg-amber-500/10 px-2.5 py-2 text-[11px] text-amber-200">
      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <span>
        <strong>Demo mode.</strong> No trained model is loaded. These boxes come from a simple OpenCV
        heuristic for testing the pipeline and are not AI detections. Do not use them for inspection
        decisions.
      </span>
    </div>
  )
}
