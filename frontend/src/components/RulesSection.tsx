import { useEffect, useState } from 'react'
import { Alert, Card, Col, Divider, Row, Spin } from 'antd'
import { InfoCircleOutlined } from '@ant-design/icons'
import { fetchAbout } from '../api/client'
import type { AboutResponse } from '../api/types'

// 首页底部常驻的规则说明区（原「关于」页内容，平铺展示，无需跳转、无折叠）
export function RulesSection() {
  const [about, setAbout] = useState<AboutResponse | null>(null)

  useEffect(() => {
    fetchAbout().then(setAbout).catch(() => setAbout(null))
  }, [])

  if (!about) {
    return (
      <div id="rules-section" style={{ textAlign: 'center', padding: 32 }}>
        <Spin />
      </div>
    )
  }
  const d = about

  return (
    <div id="rules-section" style={{ marginTop: 22 }}>
      <div className="section-title" style={{ fontSize: 17 }}>
        <InfoCircleOutlined style={{ color: '#0369a1' }} />
        评分规则与系统说明
      </div>
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card size="small" title="系统说明" style={{ borderRadius: 12, height: '100%' }}>
            <div style={{ fontSize: 13, color: '#334155', lineHeight: 1.9 }}>{d.description}</div>
            <Divider style={{ margin: '12px 0' }} />
            <div style={{ fontSize: 13, color: '#475569' }}>
              <b>{d.system}</b>
              <div style={{ marginTop: 4 }}>评分版本 {d.scoring_version} · 接口版本 {d.api_version}</div>
              <div>指数评分日 {d.data_update.index_score_date ?? '—'} · 基金评分日 {d.data_update.etf_score_date ?? '—'}</div>
              {d.data_update.last_run && (
                <div style={{ marginTop: 4 }}>
                  最近运行：{d.data_update.last_run.run_date ?? '—'}（{d.data_update.last_run.status ?? '—'}）
                  {d.data_update.last_run.indexes_scored != null && ` · 指数 ${d.data_update.last_run.indexes_scored} 只`}
                  {d.data_update.last_run.etfs_scored != null && ` · 基金 ${d.data_update.last_run.etfs_scored} 只`}
                </div>
              )}
            </div>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card size="small" title="核心公式" style={{ borderRadius: 12, height: '100%' }}>
            <div style={{ fontSize: 13, color: '#334155', lineHeight: 2 }}>
              {d.formulas.map((f, i) => (
                <div key={i} style={{ display: 'flex', gap: 8 }}>
                  <span style={{ color: '#0369a1', fontWeight: 700 }}>{i + 1}.</span>
                  <span>{f}</span>
                </div>
              ))}
            </div>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card size="small" title="四象限策略" style={{ borderRadius: 12, height: '100%' }}>
            <Row gutter={[10, 10]}>
              {d.quadrants.map((q) => (
                <Col xs={24} sm={12} key={q.key}>
                  <div style={{
                    borderRadius: 10, padding: '10px 12px',
                    background: `${q.color ?? '#0ea5e9'}14`,
                    border: `1px solid ${q.color ?? '#0ea5e9'}55`,
                  }}>
                    <div style={{ fontWeight: 700, color: q.color ?? '#0f172a', fontSize: 13 }}>{q.name}</div>
                    <div style={{ fontSize: 12, color: '#475569', marginTop: 4, lineHeight: 1.6 }}>{q.position}</div>
                  </div>
                </Col>
              ))}
            </Row>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card size="small" title="综合评级与数据置信度" style={{ borderRadius: 12, height: '100%' }}>
            <Row gutter={[8, 8]}>
              {d.grades.map((g) => (
                <Col key={g.label} xs={8} sm={6}>
                  <div style={{ textAlign: 'center', borderRadius: 10, padding: '8px 4px', background: `${g.color}14`, border: `1px solid ${g.color}55` }}>
                    <div style={{ fontWeight: 800, color: g.color, fontSize: 16 }}>{g.label}</div>
                    <div style={{ fontSize: 11, color: '#64748b', marginTop: 2 }}>{g.min} 分以上</div>
                  </div>
                </Col>
              ))}
            </Row>
            <Divider style={{ margin: '12px 0' }} />
            {Object.entries(d.confidence_legend).map(([k, v]) => (
              <div key={k} style={{ fontSize: 13, color: '#475569', padding: '2px 0' }}>
                {v.mark} {v.label}
              </div>
            ))}
          </Card>
        </Col>
      </Row>

      <Alert
        type="warning"
        showIcon
        message="风险提示"
        description={d.disclaimer}
        style={{ borderRadius: 12, marginTop: 16 }}
      />
    </div>
  )
}
