import { quadrantColor } from '../theme/tokens'
import { SoftTag } from './Kpi'

interface Props {
  name?: string | null
  color?: string | null
  size?: 'small' | 'default'
}

// 四象限策略指令标签：灰底细边框 + 语义色文字（素净风格）
export function QuadrantTag({ name, color, size = 'default' }: Props) {
  if (!name) return <span style={{ color: '#9ca3af' }}>—</span>
  const c = quadrantColor(name, color)
  return (
    <SoftTag color={c} style={{ fontSize: size === 'small' ? 11 : 12 }}>
      {name}
    </SoftTag>
  )
}
