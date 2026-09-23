export function RiskFooter() {
  return (
    <footer className="app-footer">
      <div className="app-footer-inner">
        <div style={{ fontWeight: 600, color: '#dc2626', marginBottom: 4 }}>
          ⚠️ 风险提示
        </div>
        <div>
          本系统评分仅供参考，不构成投资建议。投资有风险，入市需谨慎。
          QDII 高溢价 ETF 已强制熔断回避。数据来源于公开渠道，可能存在延迟或误差。
        </div>
        <div style={{ marginTop: 8, color: '#94a3b8' }}>
          置信度标注：✅ 数据完整 · ⚪ 置信度中等（1-2 项缺失）· ⚠️ 置信度较低（3 项及以上缺失）
        </div>
      </div>
    </footer>
  )
}
