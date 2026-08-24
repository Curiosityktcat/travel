export type QueueKind = 'voice' | 'photo' | 'text' | 'expense'

export interface QueuedCapture {
  clientId: string
  tripId: string
  kind: QueueKind
  occurredAt: string
  text?: string
  latitude?: number
  longitude?: number
  sensitive?: boolean
  blob?: Blob
  filename?: string
  mimeType?: string
  expense?: {
    title: string
    originalAmount: number
    originalCurrency: string
    exchangeRate: number
    splitMethod: 'equal'
  }
  attempts: number
  lastError?: string
}

const DATABASE_NAME = 'travel-capture-queue'
const STORE_NAME = 'captures'

function openQueue(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE_NAME, 1)
    request.onupgradeneeded = () => {
      // Blob 必须依赖 IndexedDB 的结构化克隆；localStorage 的容量不足以安全保存一段录音。
      if (!request.result.objectStoreNames.contains(STORE_NAME)) request.result.createObjectStore(STORE_NAME, { keyPath: 'clientId' })
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

function requestResult<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

export async function putQueuedCapture(capture: QueuedCapture): Promise<void> {
  const database = await openQueue()
  await requestResult(database.transaction(STORE_NAME, 'readwrite').objectStore(STORE_NAME).put(capture))
  database.close()
}

export async function listQueuedCaptures(): Promise<QueuedCapture[]> {
  const database = await openQueue()
  const result = await requestResult(database.transaction(STORE_NAME).objectStore(STORE_NAME).getAll())
  database.close()
  return result.sort((left, right) => left.occurredAt.localeCompare(right.occurredAt))
}

export async function deleteQueuedCapture(clientId: string): Promise<void> {
  const database = await openQueue()
  await requestResult(database.transaction(STORE_NAME, 'readwrite').objectStore(STORE_NAME).delete(clientId))
  database.close()
}

