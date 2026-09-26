// Pages Function：由前端“更新数据”按钮调用，安全地触发 GitHub Actions 工作流。
// GITHUB_TOKEN 作为 Pages 项目密钥保存在服务端，前端/访客接触不到。
// 路由本身使用随机路径，避免被扫到；并先查询是否已有运行中的任务作为并发护栏。

const REPO = 'liukaixin0410/etf-index-scoring'
const WORKFLOW = 'update.yml'

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  })
}

export async function onRequestPost({ env, request }) {
  const token = env.GITHUB_TOKEN
  if (!token) return json({ ok: false, error: 'server_misconfig' }, 500)

  // 仅接受同源请求（浏览器会自动带 Origin；非浏览器可伪造，但可挡掉普通跨站表单）
  const origin = request.headers.get('Origin') || ''
  if (origin && !/(^|\/\/)[^/]*pages\.dev$|localhost|127\.0\.0\.1/.test(origin)) {
    return json({ ok: false, error: 'forbidden' }, 403)
  }

  const headers = {
    Authorization: `Bearer ${token}`,
    Accept: 'application/vnd.github+json',
    'User-Agent': 'etf-pages-trigger',
    'X-GitHub-Api-Version': '2022-11-28',
  }

  // 并发护栏：已有 queued/in_progress 的运行则直接返回，不重复触发
  for (const status of ['in_progress', 'queued']) {
    const r = await fetch(
      `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/runs?status=${status}&per_page=1`,
      { headers },
    )
    if (r.ok) {
      const data = await r.json()
      if (data.total_count > 0) return json({ ok: true, alreadyRunning: true })
    }
  }

  const d = await fetch(
    `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`,
    {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify({ ref: 'main' }),
    },
  )

  if (d.status === 204) return json({ ok: true, triggered: true })
  const text = await d.text().catch(() => '')
  return json({ ok: false, status: d.status, error: text || 'dispatch_failed' }, 502)
}

export function onRequestGet() {
  return json({ ok: false, error: 'method_not_allowed' }, 405)
}
