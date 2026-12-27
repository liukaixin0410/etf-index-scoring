import { useEffect, useRef, useState } from 'react'
import { AutoComplete, Input } from 'antd'
import { SearchOutlined } from '@ant-design/icons'
import { useLocation, useNavigate } from 'react-router-dom'
import type { SearchItem } from '../api/types'
import { fetchSearch } from '../api/client'

// 顶部搜索框：≥2 字符实时匹配，下拉展示指数 / ETF
export function SearchBox() {
  const navigate = useNavigate()
  const location = useLocation()
  const isHome = location.pathname === '/'
  const [value, setValue] = useState('')
  const [options, setOptions] = useState<{ value: string; label: React.ReactNode; item: SearchItem }[]>([])
  const [open, setOpen] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current) }, [])

  const handleSearch = (kw: string) => {
    setValue(kw)
    if (timer.current) clearTimeout(timer.current)
    if (!kw || kw.trim().length < 2) {
      setOptions([])
      setOpen(false)
      return
    }
    timer.current = setTimeout(async () => {
      try {
        const res = await fetchSearch(kw.trim())
        const items: SearchItem[] = [...res.indexes, ...res.etfs]
        setOptions(items.map((it) => ({
          value: it.code,
          item: it,
          label: (
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
              <span>
                <span style={{ fontWeight: 600 }}>{it.name}</span>
                <span style={{ color: '#94a3b8', marginLeft: 8, fontSize: 12 }}>{it.sub}</span>
              </span>
              <span style={{ color: it.quadrant_color || '#94a3b8', fontSize: 12 }}>
                {it.score != null ? `${it.score.toFixed(0)}分` : ''} {it.quadrant || ''}
              </span>
            </div>
          ),
        })))
        setOpen(items.length > 0)
      } catch {
        setOptions([])
      }
    }, 250)
  }

  const onSelect = (_v: string, opt: { item: SearchItem }) => {
    const it = opt.item
    setOpen(false)
    setValue('')
    if (isHome) {
      // 首页：不直接进详情，把名称交给首页表格过滤展示；_ 时间戳保证重复选择同一项也能联动
      navigate({
        pathname: '/',
        search: `?q=${encodeURIComponent(it.name)}&type=${it.type}&_=${Date.now()}`,
      })
      return
    }
    navigate(it.type === 'index' ? `/index/${it.code}` : `/etf/${it.code}`)
  }

  return (
    <AutoComplete
      style={{ width: '100%', maxWidth: 360 }}
      options={options}
      value={value}
      onSelect={onSelect}
      onSearch={handleSearch}
      open={open}
      onBlur={() => setTimeout(() => setOpen(false), 150)}
      onFocus={() => options.length > 0 && setOpen(true)}
    >
      <Input
        allowClear
        size="large"
        prefix={<SearchOutlined style={{ color: '#94a3b8' }} />}
        placeholder="搜索指数 / ETF 名称或代码（如 沪深300、510300）"
      />
    </AutoComplete>
  )
}
