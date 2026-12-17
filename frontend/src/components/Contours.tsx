import { useMemo } from 'react'

type Pt = [number, number]
export type Peak = { x: number; y: number; rings: number; step: number }

/** Closed Catmull-Rom spline through the points, as an SVG path. */
function smoothPath(pts: Pt[]): string {
  const n = pts.length
  let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`
  for (let i = 0; i < n; i++) {
    const p0 = pts[(i - 1 + n) % n]
    const p1 = pts[i]
    const p2 = pts[(i + 1) % n]
    const p3 = pts[(i + 2) % n]
    const c1: Pt = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]
    const c2: Pt = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]
    d += `C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`
  }
  return d + 'Z'
}

/** Seeded LCG, so the map looks the same on every render. */
function rng(seed: number) {
  return () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296
}

/** Decorative topographic contour lines around one or more peaks, with an optional trail marker. */
export function Contours({
  peaks,
  seed = 7,
  className,
  marker,
}: {
  peaks: Peak[]
  seed?: number
  className?: string
  marker?: { x: number; y: number }
}) {
  const rings = useMemo(() => {
    const rand = rng(seed)
    const out: { d: string; index: boolean }[] = []
    for (const p of peaks) {
      const a = rand() * Math.PI * 2
      const b = rand() * Math.PI * 2
      const c = rand() * Math.PI * 2
      for (let r = 1; r <= p.rings; r++) {
        const pts: Pt[] = []
        for (let k = 0; k < 48; k++) {
          const t = (k / 48) * Math.PI * 2
          const wobble =
            1 +
            (0.1 + r * 0.012) * Math.sin(2 * t + a) +
            (0.06 + r * 0.006) * Math.sin(3 * t + b + r * 0.15) +
            0.035 * Math.sin(5 * t + c + r * 0.3)
          const rad = p.step * r * wobble
          pts.push([p.x + rad * Math.cos(t) * 1.35, p.y + rad * Math.sin(t)])
        }
        out.push({ d: smoothPath(pts), index: r % 5 === 0 })
      }
    }
    return out
  }, [peaks, seed])

  return (
    <svg className={className} viewBox="0 0 1200 700" preserveAspectRatio="xMidYMid slice" aria-hidden>
      <g fill="none" stroke="var(--color-contour)">
        {rings.map((r, i) => (
          <path key={i} d={r.d} strokeWidth={r.index ? 1.6 : 0.8} />
        ))}
      </g>
      {marker && (
        <g transform={`translate(${marker.x} ${marker.y})`}>
          <circle r="26" fill="var(--color-blaze)" opacity="0.22" />
          <rect x="-5" y="-12" width="10" height="24" rx="1" fill="var(--color-blaze)" />
        </g>
      )}
    </svg>
  )
}
