import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const DATA_DIR = path.join(ROOT, 'src', 'data', 'trips', '2026-egypt')

async function readJson(file) {
  return JSON.parse(await readFile(path.join(DATA_DIR, file), 'utf8'))
}

function assert(condition, message) {
  if (!condition) throw new Error(message)
}

const [trip, days, places, routes, budget, packing, sources] = await Promise.all([
  readJson('trip.json'), readJson('days.json'), readJson('places.json'), readJson('routes.json'),
  readJson('budget.json'), readJson('packing.json'), readJson('sources.json'),
])

const startDate = new Date(`${trip.startDate}T00:00:00Z`)
const endDate = new Date(`${trip.endDate}T00:00:00Z`)
const expectedDayCount = Math.round((endDate - startDate) / 86_400_000) + 1

const counts = [
  ['行程段 chapters', trip.chapters.length, 5],
  // 行程现在允许增删天，数量必须由 trip.json 的首尾日期推导，不能继续写死 25。
  ['天 days', days.length, expectedDayCount],
  ['时间卡 slots 合计', days.reduce((sum, day) => sum + day.plannedTimeline.length, 0), 84],
  ['景点 places', places.length, 32],
  ['景点照片合计', places.reduce((sum, place) => sum + place.photos.length, 0), 35],
  ['长途路线 routes', routes.length, 7],
  ['有路线的天', days.filter((day) => day.plannedRoute).length, 7],
  ['有景点的天', days.filter((day) => day.places.length).length, 18],
  ['天→景点引用合计', days.reduce((sum, day) => sum + day.places.length, 0), 32],
  ['预算行', budget.length, 10],
  ['物资项', packing.items.length, 37],
  ['物资分类', packing.categories.length, 8],
  ['出发前确认项', trip.todos.length, 5],
  ['资料链接 SRC', sources.length, 8],
]

for (const [label, actual, expected] of counts) assert(actual === expected, `${label}：预期 ${expected}，实际 ${actual}`)
assert(places.every((place) => Array.isArray(place.coordinates) && place.coordinates.length === 2), '存在缺少坐标的景点')
assert(routes.every((route) => Array.isArray(route.geometry) && route.geometry.length > 1), '存在 geometry 长度不足的路线')
assert(days[0]?.date === trip.startDate, '第一天日期与 trip.json 的 startDate 不一致')
assert(days.at(-1)?.date === trip.endDate, '最后一天日期与 trip.json 的 endDate 不一致')
assert(days.every((day, index) => {
  const expected = new Date(startDate)
  expected.setUTCDate(expected.getUTCDate() + index)
  return day.dayNumber === index + 1 && day.date === expected.toISOString().slice(0, 10)
}), 'dayNumber 或日期不是从起始日连续递增')

const total = budget.reduce((sum, item) => sum + item.planned, 0)
assert(total === 65404, `预算合计应为 65404，实际为 ${total}`)
assert(Math.round(total / trip.travelers) === 16351, `人均预算应为 16351，实际为 ${Math.round(total / trip.travelers)}`)

const expectedRouteKeys = ['saw_oldcity', 'hrg_aswan', 'aswan_luxor', 'cairo_siwa', 'siwa_matruh', 'matruh_alex', 'alex_cairo']
assert(JSON.stringify(routes.map((route) => route.key)) === JSON.stringify(expectedRouteKeys), '路线 key 或顺序不符合任务书')

const placeKeys = new Set(places.map((place) => place.key))
const routeKeys = new Set(routes.map((route) => route.key))
assert(days.every((day) => day.places.every((key) => placeKeys.has(key))), '日期引用了不存在的景点')
assert(days.every((day) => !day.plannedRoute || routeKeys.has(day.plannedRoute)), '日期引用了不存在的路线')
assert(places.every((place) => place.photos.every((photo) => photo.isOwn === false)), '参考照片的 isOwn 必须全部为 false')
const forbidden = /婚纱|轻婚纱|礼服|大拖尾|妆造|婚纱专场|主拍大片|绝美大片|浪漫专场|法老文明压轴|先看懂这趟旅行/
assert(!forbidden.test(JSON.stringify({ trip, days, places, routes, budget, packing, sources })), '结构化数据中仍有禁用词')

console.log('数据校验通过')
console.log('实体                 实际  预期')
for (const [label, actual, expected] of counts) console.log(`${label.padEnd(20)} ${String(actual).padStart(4)}  ${String(expected).padStart(4)}`)
console.log(`预算合计             ¥${total.toLocaleString('zh-CN')}`)
console.log(`人均预算             ¥${Math.round(total / trip.travelers).toLocaleString('zh-CN')}`)
console.log(`路线 key             ${expectedRouteKeys.join(' / ')}`)
console.log('坐标、路线 geometry、数据引用、参考照片标记与禁用词检查均通过。')
