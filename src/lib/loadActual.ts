import { useEffect, useState } from 'react'
import type { Day } from '../types/trip'

export interface ActualTrip {
  tripId: string
  days: Array<Pick<Day, 'dayNumber' | 'actualTimeline' | 'actualExpenses' | 'journal' | 'photos' | 'videos' | 'actualRoute'>>
}

export async function loadActual(tripId: string, signal?: AbortSignal): Promise<ActualTrip | undefined> {
  try {
    const response = await fetch(`/api/trips/${encodeURIComponent(tripId)}/actual`, { signal })
    if (!response.ok) return undefined
    return await response.json() as ActualTrip
  } catch (error) {
    // 后端未启动和人在国外断网都是正常场景，攻略不能因此进入错误页。
    if (error instanceof DOMException && error.name === 'AbortError') return undefined
    return undefined
  }
}

export function useActual(tripId: string): ActualTrip | undefined {
  const [actual, setActual] = useState<ActualTrip>()
  useEffect(() => {
    const controller = new AbortController()
    setActual(undefined)
    void loadActual(tripId, controller.signal).then((value) => {
      if (!controller.signal.aborted) setActual(value)
    })
    return () => controller.abort()
  }, [tripId])
  return actual
}

