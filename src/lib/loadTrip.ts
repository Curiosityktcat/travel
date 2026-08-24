import { useEffect, useState } from 'react'
import type { LoadedTrip, TripIndexItem } from '../types/trip'

interface LoadState<T> {
  data?: T
  loading: boolean
}

async function fetchJson<T>(url: string, signal: AbortSignal): Promise<T | undefined> {
  try {
    const response = await fetch(url, { signal, credentials: 'same-origin' })
    if (!response.ok) return undefined
    return await response.json() as T
  } catch (error) {
    // 弱网和主动切页都会中断请求；页面用空状态承接，不把正常离线误报成程序崩溃。
    if (error instanceof DOMException && error.name === 'AbortError') return undefined
    return undefined
  }
}

export function useTrips(): LoadState<TripIndexItem[]> {
  const [state, setState] = useState<LoadState<TripIndexItem[]>>({ loading: true })
  useEffect(() => {
    const controller = new AbortController()
    void fetchJson<{ items: TripIndexItem[] }>('/api/trips', controller.signal).then((value) => {
      if (!controller.signal.aborted) setState({ data: value?.items, loading: false })
    })
    return () => controller.abort()
  }, [])
  return state
}

export function useTrip(id: string): LoadState<LoadedTrip> {
  const [state, setState] = useState<LoadState<LoadedTrip>>({ loading: true })
  useEffect(() => {
    const controller = new AbortController()
    setState({ loading: true })
    void fetchJson<LoadedTrip>(`/api/trips/${encodeURIComponent(id)}/plan`, controller.signal).then((value) => {
      if (!controller.signal.aborted) setState({ data: value, loading: false })
    })
    return () => controller.abort()
  }, [id])
  return state
}
