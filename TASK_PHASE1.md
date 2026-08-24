# 任务书｜旅行攻略与游记网站 · 第一阶段

## 0. 一句话目标

把 `source/2026婚假旅行方案_修订版.html` 这份**单文件旅行方案**，重构成一个
**数据驱动、可长期复用**的网站：这次埃及婚假旅行是第一条数据，以后每次出门
再加一条数据就行，**不许再往组件里写死行程**。

第一阶段只做「攻略」视图 + 数据结构 + 可运行站点。
第二阶段（旅行中实时记录、语音、记账 AA、AI 讲解）**不在本任务书范围内**，
但你设计的数据结构必须能装下它们（见第 6 节的预留字段）。

---

## 1. 现状：先读这些文件

| 文件 | 是什么 | 你要从里面拿什么 |
|---|---|---|
| `source/2026婚假旅行方案_修订版.html` | **唯一数据源**，85KB 单文件页面 | 全部行程/景点/路线/预算/物资数据 |
| `source/Claude-Code_旅行攻略网站需求说明.md` | 用户写的完整需求（26 节） | 第 6/7/8/9/10/11/12 节是第一阶段的依据；第 15 节起是第二阶段，只读不做 |
| `package.json` / `vite.config.ts` / `tsconfig*.json` | 已搭好的骨架，**依赖已装好** | 直接用，不要改依赖清单 |
| `index.html` | 入口，已写好 | 挂载点是 `#root` |

**HTML 里的数据长这样**（第 192–266 行是纯数据，第 267 行起是渲染函数）：

```js
const SRC = {tr:'...', blue:'...'};        // 8 个官方资料链接，景点用 key 引用
const pois = { istiklal:{name,intro,src}, ... };        // 32 个景点：名称+介绍+资料链接
const poiCoords = { istiklal:[41.0340,28.9770], ... };  // 32 组经纬度
const poiPhotos = { istiklal:[{url,source,title}], ...};// 32 个 key，共 35 张照片
const chapters = [ {title,range,days:[               // 5 个行程段
    {d:'D01', date:'11/05 周四', title, sum, badge, tip,
     slots:[['01:10–12:20','...'], ...],             // 时间卡
     route:'saw_oldcity',                            // 可选，长途路线 key
     pois:['istiklal','galata']}                     // 可选，景点 key 列表
  ]} ];
const routeData = { saw_oldcity:{label,start,end,km,hours,geometry,google,osm}, ... }; // 7 条
```

预算、物资、出发前确认**不在 JS 里，在 HTML 标签里**：
- 预算：`<input class="cost" ...>` 共 **10 行**，同一行的 `<td>` 里有中文类别名。
- 物资：`data-supply="xxx"` 共 **37 项**，分在 8 个 `<h3>` 小标题（一、证件与资金 … 八、实用 APP）下。
- 出发前确认：`data-todo="xxx"` 共 **5 项**。
- 租车方案 A/B 两套报价在 `#rental` 段落里，也要保留（放进 trip 的 `notes`）。

---

## 2. 硬约束（这些都是会翻车的地方，逐条照做）

1. **数据必须用脚本从 HTML 抽，不许手打。**
   写 `scripts/extract-from-html.mjs`：读 `source/*.html`，切出第 192–266 行那段
   纯数据 JS 用 `node:vm` 求值拿到 `pois/poiCoords/poiPhotos/chapters/routeData/SRC`；
   预算/物资/待办用正则从 HTML 标签里抽。输出到 `src/data/trips/2026-egypt/*.json`。
   **手抄 25 天行程必然抄漏，抄漏就是把用户的方案弄丢了。**

2. **抽完必须自校验，数量对不上就非零退出。**
   写 `scripts/verify-data.mjs`，断言下面这张表（我已经数过，就是这些数）：

   | 实体 | 数量 |
   |---|---:|
   | 行程段 chapters | 5 |
   | 天 days | 25 |
   | 时间卡 slots 合计 | 84 |
   | 景点 places | 32 |
   | 景点照片合计 | 35 |
   | 长途路线 routes | 7 |
   | 有路线的天 | 7 |
   | 有景点的天 | 18 |
   | 天→景点引用合计 | 32 |
   | 预算行 | 10 |
   | 物资项 | 37 |
   | 物资分类 | 8 |
   | 出发前确认项 | 5 |
   | 资料链接 SRC | 8 |

   再断言：每个 place 都有 `coordinates`；每条 route 的 `geometry` 长度 > 1；
   预算合计 = **¥65,404**，人均 = ¥16,351（四舍五入）；
   7 条路线 key 是 `saw_oldcity / hrg_aswan / aswan_luxor / cairo_siwa / siwa_matruh / matruh_alex / alex_cairo`。
   `npm run verify` 必须全绿。

3. **Leaflet 用 npm 包，不要 CDN。** 原 HTML 用的是 jsdelivr CDN，
   现在依赖里已经有 `leaflet` + `@types/leaflet`，`import 'leaflet/dist/leaflet.css'`。
   **Leaflet 默认 marker 图标在打包后会 404**，必须显式设置图标 URL
   （`import markerIcon from 'leaflet/dist/images/marker-icon.png'` 那一套），
   或者统一用 `L.divIcon`。原 HTML 的总览图本来就用 divIcon，照抄那个思路最省事。

4. **地图按需初始化，不要一次建 40 个。** 原页面 25 天折叠着，展开某天才
   `initDayWidgets` 建那天的地图。你必须保留这个行为：
   `<details>` 展开（或组件进入视口）后再 `L.map()`，并在建完后 `invalidateSize()`
   （延迟 ~120ms，否则折叠容器里算出来的尺寸是 0，地图只显示左上角一小块）。
   同一个 DOM 节点不能重复 `L.map()`，会抛 "Map container is already initialized"。

5. **禁用词。婚纱拍摄已取消。** 全站不得出现：
   婚纱、轻婚纱、礼服、大拖尾、妆造、婚纱专场、主拍大片。
   原 HTML 里如果还有残留，抽数据时一并清掉（抽完 grep 一遍确认为 0）。
   同样禁止营销腔标题：「先看懂这趟旅行」「法老文明压轴」「浪漫专场」「绝美大片」。
   标题就写「行程总结」「逐日行程」「开罗」「拍照日」这种。

6. **景点卡片第一张必须是定位地图，第二张起才是照片**，页码显示 `1/3` 这种，
   手机左右滑、桌面左右按钮，照片要标来源链接。原 HTML 的 `poiCard()` +
   `initCarousel()` 已经实现得很好，**照着搬成 React 组件，交互别退化**。
   照片加载失败要把那一张移除并更新页码（原实现里有，别丢）。

7. **物资清单勾选状态存 localStorage，刷新后还在。**
   key 必须带旅行 id，形如 `travel:2026-egypt:packing:<itemId>`。
   原页面用的是 `honeymoon:supply:xxx`，**换 key 会让用户已勾的丢失**——
   所以在读取时做一次一次性迁移：老 key 有值就搬到新 key 再删掉老的。
   预算表同理：改过的金额也要存 localStorage 并能「恢复默认」。

8. **别把 25 天写进 tsx。** `src/data/` 下只有 json（脚本产物），
   组件只读 json + 类型。评判标准很简单：
   **删掉 `src/data/trips/2026-egypt/` 整个目录，站点应该只是「没有旅行」，而不是编译不过。**

9. **手机优先。** 手机单列；时间卡一眼能读；景点图能触摸横滑；
   **地图不能溢出容器**（`.leaflet-container` 给 `width:100%`，父容器 `overflow:hidden`）；
   按钮点击区 ≥ 44px。桌面端两列。

10. **视觉延续原页面**：米白背景、深蓝绿文字（主色 `#0e6775`）、橙色强调、卡片式、
    地图优先、克制。不要渐变、不要动画、不要做成营销落地页。
    原 HTML 的 `<style>` 段就是设计稿，配色和间距直接沿用。

11. **不要 git commit。** 写完就停，人 review 后再提交。

12. **不要改 `package.json` 的依赖**。本机（.72）没有 node_modules，你装不了包；
    需要什么工具就用已有的依赖或手写。**也不要跑 npm install / npm run build**，
    会失败并浪费时间——类型和构建由人在 .12 上验。

---

## 3. 目录结构（按这个建）

```
scripts/
  extract-from-html.mjs      从原 HTML 抽数据 → src/data/trips/2026-egypt/*.json
  verify-data.mjs            数量与合计断言，npm run verify
src/
  types/trip.ts              全部 TS 类型（第 6 节的数据结构）
  data/
    trips.json               旅行索引：[{id,title,cover,countries,cities,startDate,endDate,travelers,status,summary}]
    trips/2026-egypt/
      trip.json  days.json  places.json  routes.json  budget.json  packing.json  sources.json
  lib/
    loadTrip.ts              按 id 装配一次旅行的完整数据（用 import.meta.glob，方便以后加旅行）
    storage.ts               localStorage 读写 + 老 key 迁移
    format.ts                金额/日期/公里数格式化
  components/
    TripCard.tsx  TripSummary.tsx  BudgetTable.tsx  PackingChecklist.tsx
    DayCard.tsx   TimeCard.tsx     PlaceCard.tsx    MapCarousel.tsx
    RouteMap.tsx  OverviewMap.tsx  PhotoGallery.tsx
  pages/
    TripsHome.tsx            旅行首页（多次旅行列表）
    TripDetail.tsx           单次旅行详情（本次埃及）
  App.tsx  main.tsx  styles/…
```

组件名按需求说明第 11.2 节点名的来，`JournalEditor` / `PlanActualCompare` 第二阶段再做，
第一阶段**不要**建空壳文件。

---

## 4. 页面要求

### 4.1 旅行首页 `/`

旅行卡片列表（现在只有一条）。每张卡显示：封面、名称、国家城市、日期、天数、
状态（计划中/旅行中/已完成）、预算、实际消费（第一阶段显示「—」）、照片数、简短总结。
顶部提供按年份、按国家、按状态筛选和城市/景点搜索——**数据源是 `trips.json`，
筛选逻辑要通用**，不能写死「只有埃及这一条」。
「新建旅行」「复制为模板」第一阶段先放按钮 + 说明「第三阶段开放」，不做功能。

### 4.2 旅行详情 `/trip/:tripId`

段落顺序照原页面来，锚点导航保留：

1. **行程总结** —— 25 天 24 晚 4 人、路线一句话、分段表（5 段）、出发前确认 5 项（可勾选）
2. **预算** —— 10 行可改金额，自动算合计与人均，显示「计划 / 实际」两列（实际列第一阶段留空占位）
3. **租车方案** —— A/B 两套照搬
4. **路线地图** —— 整体路线图：公路实线、航班虚线、8 个城市编号 pin、可缩放
5. **逐日行程** —— 25 天，默认折叠、D01 展开；每天：时间卡（共 84 张，带顺序编号）、
   提示条（`cairo_siwa` 那天是红色警示）、长途路线框（7 天有）、景点卡片（18 天有）
6. **长途公路表** —— 6 条城市间路线 + 合计公里数（注意：`saw_oldcity` 是机场接驳，不进这张表，
   原页面的合计只算 6 条，别改）
7. **物资清单** —— 8 类 37 项，勾选 + 进度条 + 百分比；**区分「个人物资」和「4 人共用」**
   （原数据没这个字段，你在抽取脚本里按常识给每项打 `shared: true|false`，
   比如护照/驾照/衣物=个人，验车工具/车充/行李锁=共用，拿不准的算个人）
8. **资料与复核** —— 8 条官方资料链接

### 4.3 安全调整必须保留

需求第 3 节的四条安全约定要在页面上看得见（放在行程总结或 D15 的提示条）：
不走卢克索直穿西部沙漠、11/18 卢克索飞开罗、11/19 开罗沿北线自驾去锡瓦、
大沙海只坐持证向导的 4×4 不自驾进。

---

## 5. 「攻略 / 实际 / 对比」的预留

第一阶段**只渲染攻略视图**，但每天的组件要接受一个 `view: 'plan' | 'actual' | 'compare'` 参数，
默认 `'plan'`，另外两种先渲染「旅行开始后可填写」的占位。
**不要复制两套页面**——计划与实际共享同一套 day / place 数据。

---

## 6. 数据结构（TS 类型，写进 `src/types/trip.ts`）

按需求说明第 8 节来，字段名沿用它的写法。第一阶段用不到的字段也要定义好并设为可选，
这样第二阶段加数据不用改类型：

```ts
export type TripStatus = 'planned' | 'traveling' | 'completed'

export interface Trip {
  id: string; title: string; cover?: string
  countries: string[]; cities: string[]
  startDate: string; endDate: string   // YYYY-MM-DD
  travelers: number
  status: TripStatus
  summary: string
  notes?: Note[]                       // 租车方案 A/B、安全调整等放这里
}

export interface Day {
  dayNumber: number; date: string; weekday: string
  city: string; title: string; summary: string; badge?: string; tip?: string
  plannedTimeline: TimeSlot[]
  actualTimeline?: TimeSlot[]          // 第二阶段
  plannedRoute?: string                // routes.json 的 key
  actualRoute?: string                 // 第二阶段
  places: string[]                     // places.json 的 key
  plannedCost?: number
  actualExpenses?: unknown[]           // 第二阶段
  journal?: string; photos?: Media[]; videos?: Media[]
  rating?: number; tips?: string[]; problems?: string[]
  weather?: string; accommodation?: string; transport?: string
}

export interface TimeSlot { order: number; time: string; text: string }

export interface Place {
  key: string; name: string
  coordinates: [number, number]
  mapLink: string
  introduction: string
  sourceUrl?: string
  photos: Photo[]
  openingHours?: string; ticketPrice?: string
  plannedDuration?: string; actualDuration?: string
  plannedVisit?: string; actualVisit?: string
  personalReview?: string; rating?: number; tips?: string[]
}

export interface Photo {
  url: string; source?: string; title?: string; caption?: string
  takenAt?: string; locationName?: string; isOwn?: boolean   // isOwn=false 表示参考照片，
}                                                            // 旅行后用本人照片替换

export interface Route {
  key: string; label: string
  start: [number, number]; end: [number, number]
  km: number; hours: number                 // hours 是纯导航时间
  suggestedHours?: number                   // 建议预留时间 = hours * 1.3 向上取 0.5
  geometry: [number, number][]
  google: string; osm: string
  intercity: boolean                        // saw_oldcity=false，其余 6 条=true
}

export interface BudgetItem {
  key: string; category: string
  planned: number; actual?: number; note?: string
}

export interface PackingItem {
  id: string; category: string; name: string
  shared: boolean                            // true=4 人共用，false=个人
  checked?: boolean                          // 运行时从 localStorage 来，不进 json
}

export interface Note { title: string; body: string }
export interface Media { id?: string; url: string; caption?: string }
```

**照片的 `isOwn` 现在全是 `false`**（都是维基百科的参考图），旅行后要能换成本人照片。

---

## 7. 验收标准（我会逐条在 .12 上跑，跑不过打回）

1. `npm run extract` 能重跑，产物与仓库里的 json **逐字节一致**（幂等）。
2. `npm run verify` 全绿，第 2 节那张数量表一条不差。
3. `npx tsc -b` 无错。**注意本仓库 tsconfig 是 project references 壳子，
   `tsc --noEmit -p tsconfig.json` 是空转**，必须用 `tsc -b`。
4. `npm run build` 成功，`dist/` 产出。
5. 起 `npm run preview`，用浏览器（手机宽度 390px + 桌面 1440px 各一遍）确认：
   - 首页有 1 张旅行卡，筛选和搜索能用
   - 详情页 25 天全在，展开任意一天时间卡齐全
   - 总览地图出得来，公路实线 + 航班虚线 + 8 个编号 pin
   - 7 条长途路线图逐个展开都能出图，显示 km / 纯导航时间 / 建议预留时间 /
     Google Maps 和 OSM 两个外链
   - 32 个景点卡第一张是定位地图，能左右滑到照片，页码正确
   - 预算改一个数字，合计和人均跟着变；刷新后改动还在
   - 物资勾几项，进度条动；刷新后还在
   - 地图不横向溢出，页面 body 不出现横向滚动条
6. `grep -rE '婚纱|轻婚纱|礼服|大拖尾|妆造|主拍大片|绝美大片|浪漫专场|法老文明压轴|先看懂这趟旅行' src/ index.html` **结果为空**。
7. 删掉 `src/data/trips/2026-egypt/` 后 `npx tsc -b` 仍通过，首页显示「暂无旅行」。
8. 控制台无报错，尤其不能有 "Map container is already initialized"。

---

## 8. 交付时请输出

- 改了/加了哪些文件，每个文件干什么
- `npm run verify` 的输出（把数量表贴出来）
- 你对「个人 / 共用」物资的划分依据，以及哪几项你拿不准
- 没做到或有疑问的地方，**不要假装做完了**
