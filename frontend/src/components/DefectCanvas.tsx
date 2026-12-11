import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { PointerEvent as ReactPointerEvent } from 'react'
import { Maximize2, Minus, PenSquare, Plus } from 'lucide-react'

import type { Defect } from '../types/api'
import { CATEGORY_COLORS, defectTitle } from './defectStyles'

export interface NormBox {
  x1_norm: number
  y1_norm: number
  x2_norm: number
  y2_norm: number
}

interface View {
  zoom: number
  tx: number
  ty: number
}

const MIN_ZOOM = 1
const MAX_ZOOM = 16

/**
 * Zoom / pan runway image viewer with bounding boxes (Phase 4).
 *
 * Boxes are drawn in screen space from normalized coordinates, so strokes and
 * labels keep their size at any zoom. Wheel or +/- zooms around the cursor,
 * drag pans, double-click resets. In draw mode, dragging records a new box
 * (used to mark a defect the detector missed).
 */
export function DefectCanvas({
  imageUrl,
  alt,
  defects,
  numbers,
  selectedId,
  onSelect,
  focus,
  drawMode = false,
  onDrawn,
  hideBoxes = false,
  height = 520,
  onImageError,
}: {
  imageUrl: string
  alt: string
  defects: Defect[]
  /** Stable display number per defect id (#1, #2, ...). */
  numbers: Map<string, number>
  selectedId: string | null
  onSelect: (id: string | null) => void
  /** Change the nonce to zoom to that defect. */
  focus?: { id: string; nonce: number } | null
  drawMode?: boolean
  onDrawn?: (box: NormBox) => void
  /** Hide overlay boxes (e.g. when the server-annotated image already shows them). */
  hideBoxes?: boolean
  height?: number
  onImageError?: () => void
}) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })
  const [natural, setNatural] = useState<{ w: number; h: number } | null>(null)
  const [view, setView] = useState<View>({ zoom: 1, tx: 0, ty: 0 })
  const drag = useRef<{ x: number; y: number; tx: number; ty: number; moved: boolean } | null>(null)
  const [draft, setDraft] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null)

  useLayoutEffect(() => {
    const el = containerRef.current
    if (!el) return
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }))
    ro.observe(el)
    setSize({ w: el.clientWidth, h: el.clientHeight })
    return () => ro.disconnect()
  }, [])

  // Base (zoom 1) size: the image fitted inside the container.
  const base = (() => {
    if (!natural || !size.w || !size.h) return { w: 0, h: 0, x: 0, y: 0 }
    const s = Math.min(size.w / natural.w, size.h / natural.h)
    const w = natural.w * s
    const h = natural.h * s
    return { w, h, x: (size.w - w) / 2, y: (size.h - h) / 2 }
  })()

  const clampView = useCallback(
    (v: View): View => {
      const zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.zoom))
      if (zoom === 1) return { zoom: 1, tx: 0, ty: 0 }
      // Keep at least a quarter of the image on screen.
      const w = base.w * zoom
      const h = base.h * zoom
      const minTx = -base.x - w + size.w * 0.25
      const maxTx = size.w * 0.75 - base.x
      const minTy = -base.y - h + size.h * 0.25
      const maxTy = size.h * 0.75 - base.y
      return {
        zoom,
        tx: Math.min(maxTx, Math.max(minTx, v.tx)),
        ty: Math.min(maxTy, Math.max(minTy, v.ty)),
      }
    },
    [base.w, base.h, base.x, base.y, size.w, size.h],
  )

  const zoomAt = useCallback(
    (factor: number, cx: number, cy: number) => {
      setView((v) => {
        const zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.zoom * factor))
        const k = zoom / v.zoom
        // Keep the point under (cx, cy) fixed.
        const ox = base.x + v.tx
        const oy = base.y + v.ty
        return clampView({ zoom, tx: cx - (cx - ox) * k - base.x, ty: cy - (cy - oy) * k - base.y })
      })
    },
    [base.x, base.y, clampView],
  )

  const reset = useCallback(() => setView({ zoom: 1, tx: 0, ty: 0 }), [])

  useEffect(reset, [imageUrl, reset])

  // Wheel needs a non-passive listener to prevent page scroll.
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const r = el.getBoundingClientRect()
      zoomAt(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientX - r.left, e.clientY - r.top)
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [zoomAt])

  // Zoom to a defect when asked.
  useEffect(() => {
    if (!focus || !base.w) return
    const d = defects.find((x) => x.id === focus.id)
    if (!d) return
    const b = d.bounding_box
    const bw = Math.max(0.01, b.x2_norm - b.x1_norm)
    const bh = Math.max(0.01, b.y2_norm - b.y1_norm)
    const zoom = Math.min(MAX_ZOOM, Math.max(1, Math.min(size.w / (bw * base.w), size.h / (bh * base.h)) * 0.5))
    const cx = ((b.x1_norm + b.x2_norm) / 2) * base.w * zoom
    const cy = ((b.y1_norm + b.y2_norm) / 2) * base.h * zoom
    setView(clampView({ zoom, tx: size.w / 2 - base.x - cx, ty: size.h / 2 - base.y - cy }))
  }, [focus?.nonce])

  const ox = base.x + view.tx
  const oy = base.y + view.ty
  const sw = base.w * view.zoom
  const sh = base.h * view.zoom

  const toNorm = (e: ReactPointerEvent) => {
    const r = containerRef.current!.getBoundingClientRect()
    const nx = (e.clientX - r.left - ox) / sw
    const ny = (e.clientY - r.top - oy) / sh
    return { x: Math.min(1, Math.max(0, nx)), y: Math.min(1, Math.max(0, ny)) }
  }

  const onPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    if (drawMode) {
      const p = toNorm(e)
      setDraft({ x0: p.x, y0: p.y, x1: p.x, y1: p.y })
      return
    }
    drag.current = { x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty, moved: false }
  }

  const onPointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (draft) {
      const p = toNorm(e)
      setDraft((d) => (d ? { ...d, x1: p.x, y1: p.y } : d))
      return
    }
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x
    const dy = e.clientY - d.y
    if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true
    if (view.zoom > 1) setView((v) => clampView({ ...v, tx: d.tx + dx, ty: d.ty + dy }))
  }

  const onPointerUp = () => {
    if (draft) {
      const box = {
        x1_norm: Math.min(draft.x0, draft.x1),
        y1_norm: Math.min(draft.y0, draft.y1),
        x2_norm: Math.max(draft.x0, draft.x1),
        y2_norm: Math.max(draft.y0, draft.y1),
      }
      setDraft(null)
      if (box.x2_norm - box.x1_norm > 0.003 && box.y2_norm - box.y1_norm > 0.003) onDrawn?.(box)
      return
    }
    if (drag.current && !drag.current.moved) onSelect(null)
    drag.current = null
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === '+' || e.key === '=') zoomAt(1.25, size.w / 2, size.h / 2)
    else if (e.key === '-') zoomAt(0.8, size.w / 2, size.h / 2)
    else if (e.key === '0') reset()
    else if (e.key === 'Escape') onSelect(null)
    else return
    e.preventDefault()
  }

  return (
    <div className="space-y-2">
      <div
        ref={containerRef}
        tabIndex={0}
        role="application"
        aria-label={`${alt}: zoomable image with ${defects.length} defect boxes. Use + and - to zoom, 0 to reset.`}
        onKeyDown={onKeyDown}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onDoubleClick={reset}
        className={`relative w-full touch-none select-none overflow-hidden rounded-lg bg-black outline-none focus-visible:ring-2 focus-visible:ring-sky-500 ${
          drawMode ? 'cursor-crosshair' : view.zoom > 1 ? 'cursor-grab active:cursor-grabbing' : 'cursor-default'
        }`}
        style={{ height }}
      >
        <img
          src={imageUrl}
          alt={alt}
          draggable={false}
          onLoad={(e) => setNatural({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
          onError={onImageError}
          className="pointer-events-none absolute max-w-none"
          style={{ left: ox, top: oy, width: sw || undefined, height: sh || undefined, visibility: base.w ? 'visible' : 'hidden' }}
        />

        {base.w > 0 &&
          defects.map((d) => {
            if (hideBoxes && d.id !== selectedId) return null
            const b = d.bounding_box
            const left = ox + b.x1_norm * sw
            const top = oy + b.y1_norm * sh
            const w = Math.max(2, (b.x2_norm - b.x1_norm) * sw)
            const h = Math.max(2, (b.y2_norm - b.y1_norm) * sh)
            const color = CATEGORY_COLORS[d.defect_category] ?? '#FFFFFF'
            const selected = d.id === selectedId
            const fp = d.review_status === 'false_positive'
            const manual = d.detection_source === 'manual'
            const tag = manual ? 'MISSED ' : d.is_demo ? 'DEMO ' : fp ? 'FP ' : d.review_status === 'confirmed' ? '✓ ' : ''
            return (
              <button
                key={d.id}
                type="button"
                onPointerDown={(e) => e.stopPropagation()}
                onClick={(e) => {
                  e.stopPropagation()
                  onSelect(selected ? null : d.id)
                }}
                title={`#${numbers.get(d.id)} ${defectTitle(d)}`}
                className={`absolute ${drawMode ? 'pointer-events-none' : ''}`}
                style={{
                  left,
                  top,
                  width: w,
                  height: h,
                  border: `${selected ? 3 : 2}px ${manual ? 'dotted' : d.is_demo ? 'dashed' : 'solid'} ${color}`,
                  background: selected ? `${color}26` : 'transparent',
                  opacity: fp && !selected ? 0.45 : 1,
                  boxShadow: selected ? `0 0 0 2px rgba(7,13,25,0.9)` : undefined,
                }}
              >
                <span
                  className="pointer-events-none absolute left-[-2px] whitespace-nowrap rounded-sm px-1 font-mono text-[10px] font-semibold leading-4 text-slate-950"
                  style={{ background: color, bottom: '100%' }}
                >
                  {tag}#{numbers.get(d.id)} {defectTitle(d)}
                </span>
              </button>
            )
          })}

        {draft && (
          <div
            className="pointer-events-none absolute border-2 border-dashed border-emerald-400 bg-emerald-400/10"
            style={{
              left: ox + Math.min(draft.x0, draft.x1) * sw,
              top: oy + Math.min(draft.y0, draft.y1) * sh,
              width: Math.abs(draft.x1 - draft.x0) * sw,
              height: Math.abs(draft.y1 - draft.y0) * sh,
            }}
          />
        )}

        {drawMode && (
          <div className="pointer-events-none absolute left-2 top-2 flex items-center gap-1.5 rounded bg-emerald-500/90 px-2 py-1 text-[11px] font-semibold text-slate-950">
            <PenSquare className="h-3.5 w-3.5" /> Drag a box around the missed defect
          </div>
        )}
      </div>

      <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
        <span>Zoom:</span>
        <button
          type="button"
          onClick={() => zoomAt(0.8, size.w / 2, size.h / 2)}
          className="rounded border border-slate-700 p-1 hover:bg-slate-800"
          aria-label="Zoom out"
        >
          <Minus className="h-3 w-3" />
        </button>
        <span className="w-12 text-center font-mono text-slate-200">{Math.round(view.zoom * 100)}%</span>
        <button
          type="button"
          onClick={() => zoomAt(1.25, size.w / 2, size.h / 2)}
          className="rounded border border-slate-700 p-1 hover:bg-slate-800"
          aria-label="Zoom in"
        >
          <Plus className="h-3 w-3" />
        </button>
        <button
          type="button"
          onClick={reset}
          className="inline-flex items-center gap-1 rounded border border-slate-700 px-1.5 py-1 hover:bg-slate-800"
        >
          <Maximize2 className="h-3 w-3" /> Reset
        </button>
        <span className="ml-auto hidden sm:inline">Scroll to zoom · drag to pan · double-click to reset</span>
      </div>
    </div>
  )
}
