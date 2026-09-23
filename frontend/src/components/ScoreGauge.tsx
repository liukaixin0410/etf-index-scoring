import ReactECharts from 'echarts-for-react'
import { scoreColor } from '../theme/tokens'

interface Props {
  value: number | null | undefined
  height?: number
  label?: string
}

// ECharts 环形仪表盘：0-100 评分，颜色随分段变化
export function ScoreGauge({ value, height = 180, label }: Props) {
  const v = value == null ? 0 : Math.max(0, Math.min(100, value))
  const color = scoreColor(value)
  const option = {
    series: [
      {
        type: 'gauge',
        startAngle: 220,
        endAngle: -40,
        min: 0,
        max: 100,
        radius: '92%',
        center: ['50%', '62%'],
        progress: {
          show: true,
          width: 14,
          roundCap: true,
          itemStyle: { color },
        },
        axisLine: {
          lineStyle: { width: 14, color: [[1, '#eef2f7']] },
        },
        pointer: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
        anchor: { show: false },
        detail: { show: false },
        data: [{ value: v }],
      },
    ],
    graphic: [
      {
        type: 'text',
        left: 'center',
        top: '58%',
        style: {
          text: value == null ? '—' : value.toFixed(1),
          fontSize: 40,
          fontWeight: 800,
          fill: color,
          textAlign: 'center',
        },
      },
      ...(label
        ? [{
            type: 'text' as const,
            left: 'center' as const,
            top: '80%',
            style: { text: label, fontSize: 13, fill: '#64748b', textAlign: 'center' as const },
          }]
        : []),
    ],
  }
  return <ReactECharts option={option} style={{ height, width: '100%' }} opts={{ renderer: 'canvas' }} />
}
