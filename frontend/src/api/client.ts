import type {
  TopResponse, IndexDetail, EtfDetail, SearchResponse, AboutResponse,
} from './types'

// 开发环境走 vite proxy（/api → FastAPI）；生产静态部署时：
// - 默认跟随 Vite base（GitHub Pages 子路径下为 /etf-index-scoring）；
// - 可用 VITE_API_BASE 显式覆盖（例如独立后端域名）。
const API_BASE =
  import.meta.env.VITE_API_BASE ?? import.meta.env.BASE_URL.replace(/\/$/, '')

// 纯静态托管（GitHub Pages）没有动态后端，数据是 export_static 产出的 .json 文件；
// 构建期注入 VITE_STATIC_JSON=1 后，请求路径补 .json 后缀。
// 开发环境（vite proxy → FastAPI）不注入，仍请求无扩展名的动态路由。
const STATIC_JSON = import.meta.env.VITE_STATIC_JSON === '1'

function withJsonSuffix(url: string): string {
  if (!STATIC_JSON) return url
  const qIdx = url.indexOf('?')
  const path = qIdx >= 0 ? url.slice(0, qIdx) : url
  const query = qIdx >= 0 ? url.slice(qIdx) : ''
  return `${path}.json${query}`
}

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(`${API_BASE}${withJsonSuffix(url)}`)
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    throw new Error(`请求失败 ${res.status}: ${text || res.statusText}`)
  }
  return (await res.json()) as T
}

export interface TopParams {
  view?: 'index' | 'etf' | 'compare'
  strategy?: string
  orderBy?: string
  orderDir?: 'asc' | 'desc'
  limit?: number
}

export function fetchTop(params: TopParams = {}): Promise<TopResponse> {
  const q = new URLSearchParams()
  if (params.view) q.set('view', params.view)
  if (params.strategy) q.set('strategy', params.strategy)
  if (params.orderBy) q.set('order_by', params.orderBy)
  if (params.orderDir) q.set('order_dir', params.orderDir)
  if (params.limit) q.set('limit', String(params.limit))
  return getJson<TopResponse>(`/api/top?${q.toString()}`)
}

export function fetchIndexDetail(code: string): Promise<IndexDetail> {
  return getJson<IndexDetail>(`/api/index/${encodeURIComponent(code)}`)
}

export function fetchEtfDetail(code: string): Promise<EtfDetail> {
  return getJson<EtfDetail>(`/api/etf/${encodeURIComponent(code)}`)
}

let _searchBase: Promise<TopResponse> | null = null

function staticSearch(q: string): Promise<SearchResponse> {
  if (!_searchBase) {
    _searchBase = fetchTop({ view: 'compare', strategy: 'all', limit: 2000 })
  }
  return _searchBase.then((top) => {
    const kw = q.trim().toLowerCase()
    const hit = (name: string, code: string) =>
      name.includes(q.trim()) || code.toLowerCase().includes(kw)
    return {
      q,
      indexes: top.indexes
        .filter((x) => hit(x.index_name, x.index_code))
        .slice(0, 10)
        .map((x) => ({
          type: 'index' as const, code: x.index_code, name: x.index_name,
          sub: [x.market, x.index_type].filter(Boolean).join(' '),
          score: x.total_score, quadrant: x.quadrant_signal, quadrant_color: x.quadrant_color,
        })),
      etfs: top.etfs
        .filter((x) => hit(x.etf_name, x.etf_code))
        .slice(0, 10)
        .map((x) => ({
          type: 'etf' as const, code: x.etf_code, name: x.etf_name,
          sub: [x.index_name, x.etf_code].filter(Boolean).join(' '),
          score: x.etf_total_score, quadrant: x.strategy_quadrant, quadrant_color: x.quadrant_color,
        })),
    }
  })
}

export function fetchSearch(q: string): Promise<SearchResponse> {
  // 静态托管没有 /api/search，直接用全量 top.json 在本地过滤
  if (STATIC_JSON) return staticSearch(q)
  return getJson<SearchResponse>(`/api/search?q=${encodeURIComponent(q)}`)
    .catch(() => staticSearch(q))
}

export function fetchAbout(): Promise<AboutResponse> {
  return getJson<AboutResponse>('/api/about')
}

// 触发云端数据更新（路径随机，对应 Pages Function 文件）
const TRIGGER_PATH = '/trigger-k8Mx3vQ7nR2sT9wZ'

export interface TriggerResult {
  ok: boolean
  triggered?: boolean
  alreadyRunning?: boolean
  error?: string
}

export async function triggerDataUpdate(): Promise<TriggerResult> {
  const res = await fetch(TRIGGER_PATH, { method: 'POST' })
  return (await res.json()) as TriggerResult
}
