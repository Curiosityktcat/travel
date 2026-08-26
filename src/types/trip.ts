export type TripStatus = 'planned' | 'traveling' | 'completed'
export type DayView = 'plan' | 'actual' | 'compare'

export interface Trip {
  id: string
  title: string
  cover?: string
  countries: string[]
  cities: string[]
  startDate: string
  endDate: string
  travelers: number
  status: TripStatus
  summary: string
  routeSummary?: string
  roadEstimateKm?: number
  overviewStops?: Array<{ name: string; coordinates: [number, number] }>
  flightLegs?: Array<[[number, number], [number, number]]>
  chapters?: Chapter[]
  todos?: TodoItem[]
  notes?: Note[]
}

export interface TripIndexItem extends Trip {
  plannedBudget?: number
  actualBudget?: number
  photoCount?: number
  searchTerms?: string[]
}

export interface Chapter { title: string; range: string; dayNumbers: number[] }
export interface TodoItem { id: string; title: string; detail: string }

export interface Day {
  dayNumber: number
  date: string
  weekday: string
  city: string
  title: string
  summary: string
  badge?: string
  tip?: string
  plannedTimeline: TimeSlot[]
  actualTimeline?: TimeSlot[]
  plannedRoute?: string
  actualRoute?: string
  places: string[]
  plannedCost?: number
  actualExpenses?: unknown[]
  journal?: string
  photos?: Media[]
  videos?: Media[]
  rating?: number
  tips?: string[]
  problems?: string[]
  weather?: string
  accommodation?: string | Record<string, unknown>
  transport?: string | Record<string, unknown>
}

export interface TimeSlot { order: number; time: string; text: string }

export interface Place {
  key: string
  name: string
  coordinates: [number, number]
  mapLink: string
  introduction: string
  sourceUrl?: string
  photos: Photo[]
  openingHours?: string
  ticketPrice?: string
  plannedDuration?: string
  actualDuration?: string
  plannedVisit?: string
  actualVisit?: string
  personalReview?: string
  rating?: number
  tips?: string[]
}

export interface Photo {
  url: string
  source?: string
  title?: string
  caption?: string
  takenAt?: string
  locationName?: string
  isOwn?: boolean
}

export interface Route {
  key: string
  label: string
  start: [number, number]
  end: [number, number]
  km: number
  hours: number
  suggestedHours?: number
  geometry: [number, number][]
  google: string
  osm: string
  intercity: boolean
}

export interface BudgetItem { key: string; category: string; planned: number; actual?: number; note?: string }
export interface PackingItem { id: string; category: string; name: string; detail?: string; shared: boolean; checked?: boolean }
export interface PackingData { categories: string[]; items: PackingItem[] }
export interface SourceLink { key: string; url: string }
export interface Note { title: string; body: string }
export interface Media { id?: string; url: string; caption?: string }

export interface LoadedTrip {
  trip: Trip
  days: Day[]
  places: Place[]
  routes: Route[]
  budget: BudgetItem[]
  packing: PackingData
  sources: SourceLink[]
}
