function available(): boolean {
  return typeof window !== 'undefined' && Boolean(window.localStorage)
}

export function readBoolean(key: string, legacyKey?: string): boolean {
  if (!available()) return false
  if (legacyKey && localStorage.getItem(key) === null && localStorage.getItem(legacyKey) !== null) {
    localStorage.setItem(key, localStorage.getItem(legacyKey) ?? '0')
    localStorage.removeItem(legacyKey)
  }
  return localStorage.getItem(key) === '1'
}

export function writeBoolean(key: string, value: boolean): void {
  if (available()) localStorage.setItem(key, value ? '1' : '0')
}

export function readNumber(key: string, fallback: number): number {
  if (!available()) return fallback
  const stored = localStorage.getItem(key)
  if (stored === null) return fallback
  const value = Number(stored)
  return Number.isFinite(value) && value >= 0 ? value : fallback
}

export function writeNumber(key: string, value: number): void {
  if (available()) localStorage.setItem(key, String(value))
}

export function removeValue(key: string): void {
  if (available()) localStorage.removeItem(key)
}

export const packingKey = (tripId: string, itemId: string) => `travel:${tripId}:packing:${itemId}`
export const legacyPackingKey = (itemId: string) => `honeymoon:supply:${itemId}`
export const budgetKey = (tripId: string, itemId: string) => `travel:${tripId}:budget:${itemId}`
export const todoKey = (tripId: string, itemId: string) => `travel:${tripId}:todo:${itemId}`
