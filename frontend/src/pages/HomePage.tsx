import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Alert, Button, Input, InputNumber, Segmented, Select, Slider, Spin, Tabs, Tag, Tooltip,
} from 'antd'
import { ReloadOutlined, SearchOutlined } from '@ant-design/icons'
import { fetchTop } from '../api/client'
import type { TopResponse, IndexListItem } from '../api/types'
import { IndexTable } from '../components/IndexTable'
import { EtfTable } from '../components/EtfTable'
import { RulesSection } from '../components/RulesSection'

// 策略 tab key → 指数类型（与后端 STRATEGY_TABS 保持一致；静态站本地过滤用）
const STRATEGY_TYPE: Record<string, string> = {
  broad: '宽基价值型',
  growth: '成长科技型',
  cycle: '周期行业型',
  overseas_value: '海外价值型',
  overseas_growth: '海外成长型',
}

type ViewKey = 'index' | 'etf' | 'compare'

// 年化字段名（ret_1y … ret_20y）
function retOf(item: { ret_1y: number | null }, years: number): number | null {
  return (item as unknown as Record<string, number | null>)[`ret_${years}y`] ?? null
}

export default function HomePage() {
  const [data, setData] = useState<TopResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [view, setView] = useState<ViewKey>('index')
  const [strategy, setStrategy] = useState('all')
  const [refreshing, setRefreshing] = useState(false)

  // ===== 常驻筛选条件（原独立筛选页并入首页） =====
  const [market, setMarket] = useState<string>('all')
  const [horizon, setHorizon] = useState<number>(3)
  const [threshold, setThreshold] = useState<number | null>(null)
  // 首页关键词搜索：结果直接以首页表格行展示，点击行才进详情页
  const [keyword, setKeyword] = useState('')
  const [searchParams] = useSearchParams()
  const tableWrapRef = useRef<HTMLDivElement>(null)

  // 顶部全局搜索在首页选中时会带 q/type 回到首页：同步关键词、切换视角并滚动到表格
  useEffect(() => {
    const q = searchParams.get('q')
    if (q != null) setKeyword(q)
    const t = searchParams.get('type')
    if (t === 'index' || t === 'etf') setView(t)
    if (q) {
      const timer = setTimeout(() => {
        tableWrapRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }, 150)
      return () => clearTimeout(timer)
    }
  }, [searchParams])

  // 静态站（GitHub Pages）没有动态后端，始终拉全量，策略/市场/门槛全部本地过滤
  const staticJson = import.meta.env.VITE_STATIC_JSON === '1'

  const load = () => {
    if (!data) setLoading(true)
    setError(null)
    fetchTop({
      view: 'compare',
      strategy: staticJson ? 'all' : strategy,
      orderBy: 'total_score',
      orderDir: 'desc',
      limit: 2000,
    })
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [strategy])

  const onRefresh = () => {
    setRefreshing(true)
    load()
    setTimeout(() => setRefreshing(false), 800)
  }

  // 市场选项由当前数据里实际出现的市场构成
  const marketOptions = useMemo(() => {
    if (!data) return [{ value: 'all', label: '全部市场' }]
    const set = new Set<string>()
    data.indexes.forEach((i) => i.market && set.add(i.market))
    data.etfs.forEach((e) => e.market && set.add(e.market))
    return [{ value: 'all', label: '全部市场' }, ...Array.from(set).sort().map((m) => ({ value: m, label: m }))]
  }, [data])

  function passFilter<T extends { market: string | null; index_type: string | null }>(item: T): boolean {
    if (market !== 'all' && item.market !== market) return false
    const typeName = STRATEGY_TYPE[strategy]
    if (typeName && item.index_type !== typeName) return false
    if (threshold != null) {
      const r = retOf(item as unknown as { ret_1y: number | null }, horizon)
      if (r == null || r < threshold / 100) return false
    }
    return true
  }

  const kw = keyword.trim().toLowerCase()
  const matchKeyword = (fields: Array<string | null | undefined>) =>
    !kw || fields.some((f) => (f ?? '').toLowerCase().includes(kw))

  const filteredIndexes = useMemo(
    () => (data?.indexes ?? []).filter(
      (x) => passFilter(x) && matchKeyword([x.index_name, x.index_code]),
    ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, market, horizon, threshold, strategy, kw],
  )
  const filteredEtfs = useMemo(
    () => (data?.etfs ?? []).filter(
      (x) => passFilter(x) && matchKeyword([x.etf_name, x.etf_code, x.index_name, x.index_code]),
    ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, market, horizon, threshold, strategy, kw],
  )

  // 顶部横幅跟随当前筛选条件（静态站无后端过滤，需在本地重算最高分）
  // 注意：必须放在 loading/error 提前返回之前，保证 Hook 数量恒定
  const activeBanner = useMemo(() => {
    let best: IndexListItem | null = null
    for (const x of filteredIndexes) {
      if (x.total_score != null && (!best || x.total_score > (best.total_score ?? -Infinity))) {
        best = x
      }
    }
    if (!best) return null
    return {
      index_code: best.index_code,
      index_name: best.index_name,
      total_score: best.total_score,
      strategy_quadrant: best.strategy_quadrant,
      quadrant_color: best.quadrant_color,
      position_advice: best.position_advice,
      grade_label: best.grade_label,
    }
  }, [filteredIndexes])

  if (loading && !data) {
    return <div style={{ textAlign: 'center', padding: 120 }}><Spin size="large" tip="正在加载评分数据…" /></div>
  }
  if (error && !data) {
    return (
      <Alert
        type="error"
        showIcon
        message="数据加载失败"
        description={error}
        action={<Button size="small" onClick={load}>重试</Button>}
        style={{ borderRadius: 12 }}
      />
    )
  }

  const meta = data!.meta
  const banner = data!.banner
  // 后端 strategy_tabs 已含「全部(all)」，直接使用避免重复
  const tabs = meta.strategy_tabs.map((t) => ({ key: t.key, label: t.label }))

  const bannerColor = activeBanner?.quadrant_color ?? banner?.quadrant_color ?? '#0369a1'

  const countText = () => {
    if (view === 'index') return `命中 ${filteredIndexes.length} / ${data!.indexes.length} 只指数`
    if (view === 'etf') return `命中 ${filteredEtfs.length} / ${data!.etfs.length} 只基金`
    return `指数 ${filteredIndexes.length}/${data!.indexes.length} · 基金 ${filteredEtfs.length}/${data!.etfs.length}`
  }

  // 关键词搜索反馈：结果即首页表格行，点击行才进二级详情
  const searchText = keyword.trim()
  const idxHit = filteredIndexes.length
  const etfHit = filteredEtfs.length
  const searchEmpty =
    view === 'index' ? idxHit === 0
    : view === 'etf' ? etfHit === 0
    : idxHit + etfHit === 0
  const searchHitText =
    view === 'index'
      ? `关键词「${searchText}」命中 ${idxHit} 只指数，点击下方表格行查看详情`
      : view === 'etf'
        ? `关键词「${searchText}」命中 ${etfHit} 只基金，点击下方表格行查看详情`
        : `关键词「${searchText}」命中指数 ${idxHit} 只、基金 ${etfHit} 只，点击表格行查看详情`

  return (
    <div className="fade-in">
      {/* ===== 今日最强信号 ===== */}
      {activeBanner && (
        <div className="banner" style={{ borderLeftColor: bannerColor }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 16 }}>
            <div>
              <div className="banner-label">今日最强信号</div>
              <div className="banner-name">{activeBanner.index_name}</div>
              <div style={{ marginTop: 6, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {activeBanner.grade_label && <span className="banner-quad">{activeBanner.grade_label}</span>}
                {activeBanner.strategy_quadrant && <span className="banner-quad">{activeBanner.strategy_quadrant}</span>}
                {activeBanner.position_advice && <span className="banner-quad">建议仓位：{activeBanner.position_advice}</span>}
              </div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <div className="banner-score" style={{ color: bannerColor }}>{activeBanner.total_score?.toFixed(1) ?? '—'}</div>
              <div style={{ fontSize: 12, color: 'var(--ink-3)', marginTop: 4 }}>综合评分（满分 100）</div>
            </div>
          </div>
        </div>
      )}

      {/* ===== 视图切换 + 策略筛选 ===== */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 12 }}>
        <Segmented
          value={view}
          onChange={(v) => setView(v as ViewKey)}
          options={[
            { label: `指数视角（${meta.index_count}）`, value: 'index' },
            { label: `基金视角（${meta.etf_count}）`, value: 'etf' },
            { label: '综合对标', value: 'compare' },
          ]}
        />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 12, color: '#94a3b8' }}>
            指数评分日 {meta.score_date ?? '—'} · 基金评分日 {meta.etf_score_date ?? '—'}
          </span>
          <Tooltip title="重新拉取最新评分（通常每日傍晚自动更新；手动更新需在 GitHub Actions 页面触发）">
            <Button icon={<ReloadOutlined spin={refreshing} />} onClick={onRefresh} size="small">刷新</Button>
          </Tooltip>
        </div>
      </div>

      <Tabs
        activeKey={strategy}
        onChange={setStrategy}
        items={tabs}
        size="small"
        style={{ marginBottom: 4 }}
      />

      {/* ===== 常驻筛选条（关键词 + 市场 + 近 N 年年化门槛） ===== */}
      <div className="filter-bar card">
        <div className="filter-group">
          <Input
            size="small"
            allowClear
            prefix={<SearchOutlined style={{ color: '#94a3b8' }} />}
            placeholder="搜索指数 / 基金名称或代码"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            style={{ width: 230, maxWidth: '100%' }}
          />
        </div>
        <div className="filter-group">
          市场
          <Select
            size="small"
            style={{ width: 128 }}
            value={market}
            onChange={setMarket}
            options={marketOptions}
          />
        </div>
        <div className="filter-group">
          <Tooltip title="近 N 年：N 年前那一年 1 月首个交易日收盘 → 最新交易日（含今年），按 N 年复利年化。">
            <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>年化年限</span>
          </Tooltip>
          <Select
            size="small"
            style={{ width: 104 }}
            value={horizon}
            onChange={setHorizon}
            options={Array.from({ length: 20 }, (_, i) => i + 1).map((y) => ({ value: y, label: `近 ${y} 年` }))}
          />
        </div>
        <div className="filter-group">
          年化 ≥
          <InputNumber
            size="small"
            style={{ width: 96 }}
            value={threshold}
            onChange={(v) => setThreshold(v)}
            min={-30}
            max={60}
            step={0.5}
            placeholder="不限"
          />
          <span>%</span>
        </div>
        <Slider
          className="filter-slider"
          min={-20}
          max={40}
          step={0.5}
          value={threshold ?? -20}
          onChange={(v) => setThreshold(v as number)}
          tooltip={{ formatter: (v) => `${v}%` }}
        />
        <Button
          size="small"
          type={threshold != null ? 'primary' : 'text'}
          ghost={threshold != null}
          onClick={() => setThreshold(null)}
        >
          {threshold != null ? '清除门槛' : '门槛不限'}
        </Button>
        <span className="filter-count">{countText()}</span>
      </div>

      {/* ===== 表格区（搜索结果在此以首页表格行呈现，点击行进入详情） ===== */}
      <div ref={tableWrapRef} style={{ scrollMarginTop: 80 }}>
      {searchText && (
        <Alert
          type={searchEmpty ? 'info' : 'success'}
          showIcon
          style={{ borderRadius: 12, marginBottom: 12 }}
          message={searchEmpty
            ? `没有找到与「${searchText}」匹配的${view === 'etf' ? '基金' : view === 'index' ? '指数' : '指数或基金'}，可试试名称、代码（基金还可搜跟踪指数名），或点输入框右侧 × 清除搜索`
            : searchHitText}
        />
      )}

      {view === 'index' && (
        <IndexTable data={filteredIndexes} loading={loading} />
      )}

      {view === 'etf' && (
        <EtfTable data={filteredEtfs} loading={loading} />
      )}

      {view === 'compare' && (
        <div className="fade-in">
          {data!.mismatches.length > 0 && (
            <Alert
              type="warning"
              showIcon
              style={{ borderRadius: 12, marginBottom: 14 }}
              message={`发现 ${data!.mismatches.length} 个「指数评分高、但对应基金质量差」的错配机会`}
              description={
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
                  {data!.mismatches.slice(0, 12).map((m) => (
                    <div key={m.index_code} style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', fontSize: 13 }}>
                      <b>{m.index_name}</b>
                      <span style={{ color: '#dc2626' }}>指数 {m.index_total?.toFixed(1)}</span>
                      <span style={{ color: '#94a3b8' }}>→</span>
                      <b>{m.best_etf_name}（{m.best_etf_code}）</b>
                      <span style={{ color: '#0369a1' }}>基金 {m.best_etf_total?.toFixed(1)}</span>
                      {m.badge && <Tag color={m.badge.tone === 'success' ? 'success' : m.badge.tone === 'warning' ? 'warning' : 'error'}>{m.badge.emoji} {m.badge.text}</Tag>}
                    </div>
                  ))}
                </div>
              }
            />
          )}
          <div style={{ fontSize: 14, fontWeight: 700, margin: '4px 0 10px' }}>指数评分榜</div>
          <IndexTable data={filteredIndexes} loading={loading} />
          <div style={{ fontSize: 14, fontWeight: 700, margin: '18px 0 10px' }}>对应基金榜</div>
          <EtfTable data={filteredEtfs} loading={loading} />
        </div>
      )}
      </div>

      {/* ===== 规则与系统说明（原关于页，常驻平铺） ===== */}
      <RulesSection />
    </div>
  )
}
