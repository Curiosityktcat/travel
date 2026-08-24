export const formatMoney = (value: number) => `¥${Math.round(value).toLocaleString('zh-CN')}`

export function formatDateRange(start: string, end: string): string {
  const formatter = new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' })
  return `${formatter.format(new Date(`${start}T00:00:00`))} — ${formatter.format(new Date(`${end}T00:00:00`))}`
}

export function tripDays(start: string, end: string): number {
  return Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000) + 1
}

export const formatKm = (value: number) => `${value.toLocaleString('zh-CN')} km`
