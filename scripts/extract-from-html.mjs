import { readFile, readdir, mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import vm from 'node:vm'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const SOURCE_DIR = path.join(ROOT, 'source')
const TRIP_ID = '2026-egypt'
const OUTPUT_DIR = path.join(ROOT, 'src', 'data', 'trips', TRIP_ID)

const forbidden = /婚纱|轻婚纱|礼服|大拖尾|妆造|婚纱专场|主拍大片|绝美大片|浪漫专场|法老文明压轴|先看懂这趟旅行/g

function decodeHtml(value) {
  return value
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function clean(value) {
  if (typeof value === 'string') return value.replace(forbidden, '').replace(/\s{2,}/g, ' ').trim()
  if (Array.isArray(value)) return value.map(clean)
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, clean(item)]))
  }
  return value
}

function extractDataScript(html) {
  const start = html.indexOf('const SRC=')
  const endMarker = 'const routeData='
  const routeStart = html.indexOf(endMarker, start)
  if (start < 0 || routeStart < 0) throw new Error('找不到原始 HTML 的纯数据区')
  // 路线 URL 自身带分号，必须以对象赋值的 `};` 为边界，不能取遇到的第一个分号。
  const end = html.indexOf('};', routeStart)
  if (end < 0) throw new Error('routeData 数据没有结束分号')
  return html.slice(start, end + 2)
}

function evaluateData(script) {
  const context = vm.createContext(Object.create(null))
  const names = ['SRC', 'pois', 'poiCoords', 'poiPhotos', 'chapters', 'routeData']
  const result = new vm.Script(`${script}\nresult = { ${names.join(', ')} };`).runInContext(context)
  return JSON.parse(JSON.stringify(result))
}

function extractBudget(html) {
  const items = []
  const rowPattern = /<tr><td>([^<]+)<\/td><td>([\s\S]*?)<\/td><td><input class="cost" value="(\d+)"/g
  for (const match of html.matchAll(rowPattern)) {
    const category = decodeHtml(match[1])
    items.push({
      key: `budget-${items.length + 1}`,
      category,
      planned: Number(match[3]),
      note: decodeHtml(match[2]),
    })
  }
  return items
}

// 共用物资必须是全队只需准备一份、且适合集中保管的物品；其余一律按个人准备，避免少带。
const sharedPackingIds = new Set([
  'cash', 'orders', 'car_holder', 'car_charger', 'rental_order', 'inspection',
  'firstaid', 'lock',
])

function extractPacking(html) {
  const section = html.match(/<section class="section" id="supplies">([\s\S]*?)<section class="section" id="sources">/)?.[1]
  if (!section) throw new Error('找不到物资清单')
  const items = []
  const categories = []
  const tokenPattern = /<h3>([^<]+)<\/h3>|<label class="supply-item"><input[^>]+data-supply="([^"]+)"[^>]*><span><b>([^<]+)<\/b><small>([\s\S]*?)<\/small>/g
  let category = ''
  for (const match of section.matchAll(tokenPattern)) {
    if (match[1]) {
      category = decodeHtml(match[1]).replace(/^[一二三四五六七八]、/, '')
      categories.push(category)
    } else {
      items.push({
        id: match[2],
        category,
        name: decodeHtml(match[3]),
        detail: decodeHtml(match[4]),
        shared: sharedPackingIds.has(match[2]),
      })
    }
  }
  return { categories, items }
}

function extractTodos(html) {
  const todos = []
  const pattern = /<label class="todo"><input[^>]+data-todo="([^"]+)"[^>]*><span>([^<]+)<small>([\s\S]*?)<\/small>/g
  for (const match of html.matchAll(pattern)) {
    todos.push({ id: match[1], title: decodeHtml(match[2]), detail: decodeHtml(match[3]) })
  }
  return todos
}

function extractRentalNotes(html) {
  const section = html.match(/<section class="section" id="rental">([\s\S]*?)<section class="section" id="map">/)?.[1]
  if (!section) throw new Error('找不到租车方案')
  return [...section.matchAll(/<article class="rental-card">([\s\S]*?)<\/article>/g)].map((match) => {
    const body = match[1]
    const title = decodeHtml(body.match(/<h3>(.*?)<\/h3>/)?.[1] ?? '')
    return { title, body: decodeHtml(body) }
  })
}

function suggestedHours(hours) {
  return Math.ceil(hours * 1.3 * 2) / 2
}

function dateParts(value) {
  const match = value.match(/(\d{2})\/(\d{2})\s+(.+)/)
  if (!match) throw new Error(`无法解析日期：${value}`)
  return { date: `2026-${match[1]}-${match[2]}`, weekday: match[3] }
}

function cityFromTitle(title, previousCity) {
  const known = ['伊斯坦布尔', '赫尔格达', '阿斯旺', '卢克索', '开罗', '锡瓦', '马特鲁', '亚历山大']
  return known.find((city) => title.includes(city)) ?? previousCity
}

async function writeJson(file, value) {
  await writeFile(path.join(OUTPUT_DIR, file), `${JSON.stringify(clean(value), null, 2)}\n`, 'utf8')
}

async function main() {
  const htmlFiles = (await readdir(SOURCE_DIR)).filter((file) => file.endsWith('.html')).sort()
  if (htmlFiles.length !== 1) throw new Error(`预期 source/ 中恰好有 1 个 HTML，实际为 ${htmlFiles.length} 个`)
  const html = await readFile(path.join(SOURCE_DIR, htmlFiles[0]), 'utf8')
  const { SRC, pois, poiCoords, poiPhotos, chapters, routeData } = evaluateData(extractDataScript(html))

  const places = Object.entries(pois).map(([key, place]) => ({
    key,
    name: place.name,
    coordinates: poiCoords[key],
    mapLink: `https://www.google.com/maps/search/?api=1&query=${poiCoords[key][0]},${poiCoords[key][1]}`,
    introduction: place.intro,
    sourceUrl: place.src,
    photos: (poiPhotos[key] ?? []).map((photo) => ({ ...photo, isOwn: false })),
  }))

  const routes = Object.entries(routeData).map(([key, route]) => ({
    key,
    ...route,
    suggestedHours: suggestedHours(route.hours),
    intercity: key !== 'saw_oldcity',
  }))

  let previousCity = '伊斯坦布尔'
  const days = chapters.flatMap((chapter) => chapter.days.map((day) => {
    const parsed = dateParts(day.date)
    previousCity = cityFromTitle(day.title, previousCity)
    return {
      dayNumber: Number(day.d.slice(1)),
      ...parsed,
      city: previousCity,
      title: day.title,
      summary: day.sum,
      badge: day.badge,
      tip: day.tip,
      plannedTimeline: day.slots.map(([time, text], index) => ({ order: index + 1, time, text })),
      ...(day.route ? { plannedRoute: day.route } : {}),
      places: day.pois ?? [],
    }
  }))

  const packing = extractPacking(html)
  const budget = extractBudget(html)
  const todos = extractTodos(html)
  const rentalNotes = extractRentalNotes(html)
  const roadEstimateKm = Number((html.match(/公路里程<\/small><strong>约 ([\d,]+) km/)?.[1] ?? '0').replaceAll(',', ''))
  const safety = [
    '不走卢克索直穿西部沙漠。',
    '11/18 从卢克索飞开罗。',
    '11/19 从开罗沿北线自驾去锡瓦。',
    '大沙海只坐持证向导的 4×4，不自驾进入。',
  ]
  const trip = {
    id: TRIP_ID,
    title: '2026 伊斯坦布尔 × 埃及婚假旅行',
    countries: ['土耳其', '埃及'],
    cities: ['重庆', '伊斯坦布尔', '赫尔格达', '阿斯旺', '卢克索', '开罗', '锡瓦', '马特鲁', '亚历山大'],
    startDate: '2026-11-05',
    endDate: '2026-11-29',
    travelers: 4,
    status: 'planned',
    summary: '25 天城市、海岛、神庙和沙漠自驾行程。',
    routeSummary: '重庆 → 伊斯坦布尔 → 赫尔格达 → 阿斯旺 → 卢克索 → 开罗 → 锡瓦 → 马特鲁 → 亚历山大 → 开罗 → 重庆',
    roadEstimateKm,
    overviewStops: [
      { name: '伊斯坦布尔', coordinates: routeData.saw_oldcity.end },
      { name: '赫尔格达', coordinates: routeData.hrg_aswan.start },
      { name: '阿斯旺', coordinates: routeData.hrg_aswan.end },
      { name: '卢克索', coordinates: routeData.aswan_luxor.end },
      { name: '开罗', coordinates: routeData.cairo_siwa.start },
      { name: '锡瓦', coordinates: routeData.cairo_siwa.end },
      { name: '马特鲁', coordinates: routeData.siwa_matruh.end },
      { name: '亚历山大', coordinates: routeData.matruh_alex.end },
    ],
    flightLegs: [
      [routeData.saw_oldcity.end, routeData.hrg_aswan.start],
      [routeData.aswan_luxor.end, routeData.cairo_siwa.start],
    ],
    chapters: chapters.map((chapter) => ({
      title: chapter.title,
      range: chapter.range,
      dayNumbers: chapter.days.map((day) => Number(day.d.slice(1))),
    })),
    todos,
    notes: [
      ...rentalNotes,
      { title: '安全调整', body: safety.join('\n') },
    ],
  }
  const sources = Object.entries(SRC).map(([key, url]) => ({ key, url }))
  const index = [{
    id: trip.id,
    title: trip.title,
    cover: places.find((place) => place.key === 'giza')?.photos[0]?.url,
    countries: trip.countries,
    cities: trip.cities,
    startDate: trip.startDate,
    endDate: trip.endDate,
    travelers: trip.travelers,
    status: trip.status,
    summary: trip.summary,
    plannedBudget: budget.reduce((sum, item) => sum + item.planned, 0),
    photoCount: places.reduce((sum, place) => sum + place.photos.length, 0),
    searchTerms: places.map((place) => place.name),
  }]

  await mkdir(OUTPUT_DIR, { recursive: true })
  await Promise.all([
    writeJson('trip.json', trip),
    writeJson('days.json', days),
    writeJson('places.json', places),
    writeJson('routes.json', routes),
    writeJson('budget.json', budget),
    writeJson('packing.json', packing),
    writeJson('sources.json', sources),
  ])
  await mkdir(path.join(ROOT, 'src', 'data'), { recursive: true })
  await writeFile(path.join(ROOT, 'src', 'data', 'trips.json'), `${JSON.stringify(clean(index), null, 2)}\n`, 'utf8')
  console.log(`已从 ${htmlFiles[0]} 抽取 ${days.length} 天、${places.length} 个景点和 ${routes.length} 条路线。`)
}

await main()
