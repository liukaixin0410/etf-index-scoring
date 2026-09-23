import { useEffect, useState } from 'react'
import { Card, Skeleton, Descriptions, Tag, Row, Col, Divider, Alert } from 'antd'
import type { AboutResponse } from '../api/types'
import { fetchAbout } from '../api/client'

export default function AboutPage() {
  const [d, setD] = useState<AboutResponse | null>(null)

  useEffect(() => {
    let alive = true
    fetchAbout().then((r) => { if (alive) setD(r) }).catch(() => {})
    return () => { alive = false }
  }, [])

  if (!d) return <Card><Skeleton active paragraph={{ rows: 10 }} /></Card>

  return (
    <div className="fade-in">
      <h2 style={{ marginTop: 4 }}>关于系统</h2>
      <p style={{ color: '#475569', lineHeight: 1.8 }}>{d.description}</p>

      <Card className="card" style={{ marginBottom: 16 }}>
        <Descriptions size="small" column={{ xs: 1, sm: 2 }}>
          <Descriptions.Item label="系统">{d.system}</Descriptions.Item>
          <Descriptions.Item label="评分规则版本">{d.scoring_version}</Descriptions.Item>
          <Descriptions.Item label="API 版本">{d.api_version}</Descriptions.Item>
          <Descriptions.Item label="指数评分日期">{d.data_update.index_score_date ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="基金评分日期">{d.data_update.etf_score_date ?? '—'}</Descriptions.Item>
          <Descriptions.Item label="数据置信度">
            {d.data_update.last_run?.data_confidence ?? '—'}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card className="card" style={{ marginBottom: 16 }} title="核心公式">
        <ul style={{ margin: 0, paddingLeft: 20, lineHeight: 2, color: '#334155' }}>
          {d.formulas.map((f, i) => <li key={i}>{f}</li>)}
        </ul>
      </Card>

      <Row gutter={16}>
        <Col xs={24} md={12}>
          <Card className="card" style={{ marginBottom: 16 }} title="四象限策略分型">
            {d.quadrants.map((q) => (
              <div key={q.key} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '8px 0', borderBottom: '1px dashed #eef2f7' }}>
                <Tag color={q.color || '#94a3b8'} style={{ borderRadius: 999, border: 'none', fontWeight: 600 }}>
                  {q.name}
                </Tag>
                <span style={{ color: '#475569', fontSize: 13 }}>建议仓位 {q.position}</span>
              </div>
            ))}
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card className="card" style={{ marginBottom: 16 }} title="评分等级">
            {d.grades.map((g) => (
              <div key={g.label} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '8px 0', borderBottom: '1px dashed #eef2f7' }}>
                <span style={{ width: 12, height: 12, borderRadius: 3, background: g.color, display: 'inline-block' }} />
                <b style={{ width: 70 }}>{g.label}</b>
                <span style={{ color: '#64748b', fontSize: 13 }}>{g.min} 分以上</span>
              </div>
            ))}
            <Divider style={{ margin: '12px 0' }} />
            <div style={{ fontWeight: 600, marginBottom: 8 }}>数据置信度</div>
            {Object.entries(d.confidence_legend).map(([k, v]) => (
              <div key={k} style={{ fontSize: 13, color: '#475569', padding: '2px 0' }}>
                {v.mark} {v.label}
              </div>
            ))}
          </Card>
        </Col>
      </Row>

      <Alert type="warning" showIcon message="风险提示" description={d.disclaimer} style={{ borderRadius: 12 }} />
    </div>
  )
}
