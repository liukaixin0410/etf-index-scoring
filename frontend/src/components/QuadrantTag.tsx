import { Tag } from 'antd'
import { quadrantColor } from '../theme/tokens'

interface Props {
  name?: string | null
  color?: string | null
  size?: 'small' | 'default'
}

// 四象限策略指令标签
export function QuadrantTag({ name, color, size = 'default' }: Props) {
  if (!name) return <span style={{ color: '#94a3b8' }}>—</span>
  const c = quadrantColor(name, color)
  return (
    <Tag
      color={c}
      style={{
        margin: 0,
        fontWeight: 600,
        borderRadius: 999,
        fontSize: size === 'small' ? 11 : 12,
        padding: size === 'small' ? '0 8px' : '2px 10px',
        border: 'none',
      }}
    >
      {name}
    </Tag>
  )
}
