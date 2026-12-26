import { useMemo } from 'react'
import ReactECharts from 'echarts-for-react'

type PricePoint = [string, number]

interface Props {
  data?: PricePoint[] | null
}

// 素净风格的历史价格折线图：时间轴 + 悬停十字线显示当日日期与收盘价，
// 支持滚轮缩放与底部滑块拖动；数据为真实日线收盘，不做抽样造数。
export function PriceChart({ data }: Props) {
  const option = useMemo(() => {
    if (!data || data.length < 2) return null
    return {
      animationDuration: 300,
      grid: { left: 10, right: 18, top: 24, bottom: 52 },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#ffffff',
        borderColor: '#e5e7eb',
        borderWidth: 1,
        padding: [8, 10],
        textStyle: { color: '#1f2937', fontSize: 12 },
        extraCssText: 'box-shadow:0 4px 14px rgba(15,23,42,.10);border-radius:8px;',
        axisPointer: {
          type: 'cross',
          crossStyle: { color: '#94a3b8', width: 1, type: 'dashed' },
          lineStyle: { color: '#94a3b8', width: 1, type: 'dashed' },
          label: {
            backgroundColor: '#475569',
            color: '#fff',
            fontSize: 11,
            borderRadius: 4,
            padding: [2, 5],
          },
        },
        formatter: (params: unknown) => {
          const list = params as { data: PricePoint }[]
          const p = list[0]
          if (!p || !p.data) return ''
          const [date, close] = p.data
          const price = Number(close).toLocaleString('zh-CN', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          })
          return `<div style="font-weight:700;margin-bottom:3px;font-variant-numeric:tabular-nums">${date}</div>`
            + `<div style="color:#4b5563">收盘 <b style="color:#0f172a;font-variant-numeric:tabular-nums">${price}</b></div>`
        },
      },
      xAxis: {
        type: 'time',
        boundaryGap: false,
        axisLine: { lineStyle: { color: '#e5e7eb' } },
        axisTick: { show: false },
        axisLabel: {
          color: '#6b7280',
          fontSize: 11,
          hideOverlap: true,
          formatter: (value: number) => {
            const d = new Date(value)
            return `${d.getFullYear()}`
          },
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: 'value',
        scale: true,
        axisLabel: {
          color: '#6b7280',
          fontSize: 11,
          formatter: (v: number) => v.toLocaleString('zh-CN'),
        },
        splitLine: { lineStyle: { color: '#f1f3f6' } },
      },
      dataZoom: [
        { type: 'inside', throttle: 50 },
        {
          type: 'slider',
          height: 18,
          bottom: 10,
          borderColor: 'transparent',
          backgroundColor: '#f6f7f9',
          fillerColor: 'rgba(2,132,199,0.12)',
          handleSize: 14,
          handleStyle: { color: '#0284c7', borderColor: '#0284c7' },
          moveHandleSize: 0,
          emphasis: { moveHandleStyle: { color: '#0284c7' } },
          dataBackground: {
            lineStyle: { color: '#dbe3ea' },
            areaStyle: { color: '#eef2f5' },
          },
          selectedDataBackground: {
            lineStyle: { color: '#0284c7' },
            areaStyle: { color: 'rgba(2,132,199,0.12)' },
          },
          textStyle: { color: '#6b7280', fontSize: 10 },
        },
      ],
      series: [
        {
          type: 'line',
          data,
          showSymbol: false,
          smooth: false,
          lineStyle: { width: 1.6, color: '#0284c7' },
          itemStyle: { color: '#0284c7' },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [
                { offset: 0, color: 'rgba(2,132,199,0.16)' },
                { offset: 1, color: 'rgba(2,132,199,0.01)' },
              ],
            },
          },
        },
      ],
    }
  }, [data])

  if (!option) return null
  return (
    <ReactECharts
      option={option}
      notMerge
      style={{ height: 340, width: '100%' }}
      opts={{ renderer: 'canvas' }}
    />
  )
}
