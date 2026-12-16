export function normalizeScannedBarcode(barcode: string): string {
  const normalized = barcode.trim()
  if (normalized.startsWith('+B') && normalized.endsWith('$')) {
    const unwrapped = normalized.slice(2, -1).trim()
    if (unwrapped) return unwrapped
  }
  return normalized
}
