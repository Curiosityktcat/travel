import tripIndexData from '../data/trips.json'
import type { LoadedTrip, Trip, TripIndexItem } from '../types/trip'

type JsonModule = Record<string, unknown>

const tripFiles = import.meta.glob('../data/trips/*/trip.json', { eager: true, import: 'default' }) as JsonModule
const dayFiles = import.meta.glob('../data/trips/*/days.json', { eager: true, import: 'default' }) as JsonModule
const placeFiles = import.meta.glob('../data/trips/*/places.json', { eager: true, import: 'default' }) as JsonModule
const routeFiles = import.meta.glob('../data/trips/*/routes.json', { eager: true, import: 'default' }) as JsonModule
const budgetFiles = import.meta.glob('../data/trips/*/budget.json', { eager: true, import: 'default' }) as JsonModule
const packingFiles = import.meta.glob('../data/trips/*/packing.json', { eager: true, import: 'default' }) as JsonModule
const sourceFiles = import.meta.glob('../data/trips/*/sources.json', { eager: true, import: 'default' }) as JsonModule

function pick(files: JsonModule, id: string, file: string): unknown {
  return files[`../data/trips/${id}/${file}.json`]
}

export function loadTrip(id: string): LoadedTrip | undefined {
  const parts = {
    trip: pick(tripFiles, id, 'trip'),
    days: pick(dayFiles, id, 'days'),
    places: pick(placeFiles, id, 'places'),
    routes: pick(routeFiles, id, 'routes'),
    budget: pick(budgetFiles, id, 'budget'),
    packing: pick(packingFiles, id, 'packing'),
    sources: pick(sourceFiles, id, 'sources'),
  }
  // 缺任何一块都不拼出半残旅行，首页会自然回到“暂无旅行”。
  if (Object.values(parts).some((part) => part === undefined)) return undefined
  return parts as unknown as LoadedTrip
}

export function listTrips(): TripIndexItem[] {
  return (tripIndexData as unknown as TripIndexItem[]).filter((item) => loadTrip(item.id))
}

export function hasTrip(id: string): boolean {
  return Boolean(pick(tripFiles, id, 'trip') as Trip | undefined)
}
