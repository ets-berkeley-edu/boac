// Pale yellow through orange and red to dark red: more notes, darker cell.
export const HEAT_MAP_STOPS: [number, string][] = [
  [0, '#fff3b0'],
  [0.2, '#fdd070'],
  [0.4, '#fd9340'],
  [0.6, '#ff3b24'],
  [0.8, '#cc1f1a'],
  [1, '#7f0f0f']
]

const toRgb = (hex: string): number[] => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))

const toHex = (rgb: number[]): string => `#${rgb.map(c => Math.round(c).toString(16).padStart(2, '0')).join('')}`

// WCAG 2.1 relative luminance.
const luminance = (hex: string): number => {
  const [r, g, b] = toRgb(hex).map(c => {
    const s = c / 255
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4)
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export function contrastRatio(foreground: string, background: string): number {
  const [lighter, darker] = [luminance(foreground), luminance(background)].sort((a, b) => b - a)
  return (lighter + 0.05) / (darker + 0.05)
}

// Linear interpolation between stops, as Highcharts does for its color axis.
export function heatMapColor(count: number, max: number): string {
  const fraction = max > 0 ? Math.min(Math.max(count / max, 0), 1) : 0
  const upperIndex = HEAT_MAP_STOPS.findIndex(([position]) => position >= fraction)
  const [upperPosition, upperColor] = HEAT_MAP_STOPS[upperIndex]
  if (upperIndex === 0) {
    return upperColor
  }
  const [lowerPosition, lowerColor] = HEAT_MAP_STOPS[upperIndex - 1]
  const weight = (fraction - lowerPosition) / (upperPosition - lowerPosition)
  const [lower, upper] = [toRgb(lowerColor), toRgb(upperColor)]
  return toHex(lower.map((c, i) => c + (upper[i] - c) * weight))
}

// Black or white, whichever is more legible on the background. Always at least 4.5:1.
export function readableTextColor(background: string): string {
  return contrastRatio('#000000', background) >= contrastRatio('#ffffff', background) ? '#000000' : '#ffffff'
}
