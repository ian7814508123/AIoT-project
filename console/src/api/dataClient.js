/**
 * Dual-mode data client for JNC AIoT Ops Console.
 *
 * - API mode (default, local `python -m aiot_engine serve`):
 *     Talks to Starlette endpoints under `./api/...`.
 * - Static mode (`VITE_DATA_MODE=static`, e.g. GitHub Pages):
 *     Reads pre-exported snapshots under `./data/...`, caches per-site traces in
 *     memory for instant slicing, persists HITL verdicts in `localStorage`, and
 *     generates UTF-8 BOM CSV exports directly in the browser.
 */

export const IS_STATIC_MODE = import.meta.env.VITE_DATA_MODE === 'static'

const STORAGE_KEY = 'jnc_aiot_hitl_feedback_v1'

let seedFeedbackPromise = null
const traceCache = new Map()

function readLocalFeedbackMap() {
  if (typeof window === 'undefined') return {}
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
  } catch {
    return {}
  }
}

function writeLocalFeedbackMap(map) {
  if (typeof window === 'undefined') return
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(map))
}

export function getLocalFeedbackCount() {
  if (!IS_STATIC_MODE) return 0
  return Object.keys(readLocalFeedbackMap()).length
}

export function resetLocalFeedback() {
  if (typeof window === 'undefined') return
  window.localStorage.removeItem(STORAGE_KEY)
}

export function clearStaticCache() {
  seedFeedbackPromise = null
  traceCache.clear()
}

function loadSeedFeedbackMap() {
  if (!seedFeedbackPromise) {
    seedFeedbackPromise = fetch('./data/feedback_seed.json')
      .then((r) => (r.ok ? r.json() : { records: [] }))
      .then((data) => {
        const map = {}
        for (const rec of data.records || []) {
          if (rec?.decision_id) map[rec.decision_id] = rec
        }
        return map
      })
      .catch(() => ({}))
  }
  return seedFeedbackPromise
}

async function getMergedFeedbackMap() {
  const seedMap = await loadSeedFeedbackMap()
  const localMap = readLocalFeedbackMap()
  return { seedMap, localMap, merged: { ...seedMap, ...localMap } }
}

function formatTaipeiIsoNow() {
  const now = new Date()
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Taipei',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
    .formatToParts(now)
    .reduce((acc, p) => {
      if (p.type !== 'literal') acc[p.type] = p.value
      return acc
    }, {})
  const hour = parts.hour === '24' ? '00' : parts.hour
  return `${parts.year}-${parts.month}-${parts.day}T${hour}:${parts.minute}:${parts.second}+08:00`
}

function escapeCsvField(val) {
  const s = val == null ? '' : String(val)
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`
  }
  return s
}

export async function fetchSites() {
  if (!IS_STATIC_MODE) {
    const r = await fetch('./api/sites')
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return r.json()
  }

  const [sitesRes, fbState] = await Promise.all([fetch('./data/sites.json'), getMergedFeedbackMap()])
  if (!sitesRes.ok) throw new Error(`HTTP ${sitesRes.status}`)
  const data = await sitesRes.json()

  // Count additional decisions reviewed in localStorage that were not in the initial seed
  const extraBySite = {}
  for (const [decId, rec] of Object.entries(fbState.localMap)) {
    if (!fbState.seedMap[decId] && rec?.site_id) {
      extraBySite[rec.site_id] = (extraBySite[rec.site_id] || 0) + 1
    }
  }

  const sites = (data.sites || []).map((s) => {
    const extra = extraBySite[s.site_id] || 0
    if (!extra) return s
    return {
      ...s,
      reviewed_count: Math.min(s.decision_count || 0, (s.reviewed_count || 0) + extra),
    }
  })

  return {
    ...data,
    sites,
    total_reviewed: Object.keys(fbState.merged).length,
  }
}

export async function fetchDecisions(siteId) {
  if (!IS_STATIC_MODE) {
    const r = await fetch(`./api/sites/${encodeURIComponent(siteId)}/decisions`)
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return r.json()
  }

  const [decRes, fbState] = await Promise.all([
    fetch(`./data/sites/${encodeURIComponent(siteId)}/decisions.json`),
    getMergedFeedbackMap(),
  ])
  if (!decRes.ok) throw new Error(`HTTP ${decRes.status}`)
  const data = await decRes.json()
  const decisions = (data.decisions || []).map((d) => {
    const override = fbState.merged[d.decision_id]
    return override ? { ...d, feedback: override } : d
  })
  return { ...data, decisions }
}

function loadStaticSiteTrace(siteId) {
  if (!traceCache.has(siteId)) {
    const req = fetch(`./data/sites/${encodeURIComponent(siteId)}/trace.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .catch((err) => {
        traceCache.delete(siteId)
        throw err
      })
    traceCache.set(siteId, req)
  }
  return traceCache.get(siteId)
}

export async function fetchTrace(siteId, { channels = [], start = '', end = '' } = {}) {
  if (!IS_STATIC_MODE) {
    const params = new URLSearchParams({
      channels: channels.join(','),
      start,
      end,
    })
    const r = await fetch(`./api/sites/${encodeURIComponent(siteId)}/trace?${params.toString()}`)
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return r.json()
  }

  const packed = await loadStaticSiteTrace(siteId)
  const timestamps = packed.timestamps || []
  const channelMap = packed.channels || {}
  const targetChannels = channels.length > 0 ? channels : Object.keys(channelMap)

  const rows = []
  for (let i = 0; i < timestamps.length; i += 1) {
    const ts = timestamps[i]
    if (start && ts < start) continue
    if (end && ts > end) break
    for (const ch of targetChannels) {
      const series = channelMap[ch]
      if (!series) continue
      rows.push({
        timestamp: ts,
        channel: ch,
        raw_value: series.raw?.[i] ?? null,
        baseline: series.baseline?.[i] ?? null,
      })
    }
  }

  return { site_id: siteId, count: rows.length, rows }
}

export async function submitFeedback({ decision_id, site_id, verdict_code, note = '' }) {
  if (!IS_STATIC_MODE) {
    const res = await fetch('./api/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision_id, site_id, verdict_code, note }),
    })
    if (!res.ok) {
      throw new Error(`伺服器回傳錯誤（HTTP ${res.status}）`)
    }
    return res.json()
  }

  const saved = {
    decision_id: String(decision_id),
    site_id: String(site_id),
    reviewed_at: formatTaipeiIsoNow(),
    verdict_code: String(verdict_code),
    note: String(note || ''),
  }

  const localMap = readLocalFeedbackMap()
  localMap[saved.decision_id] = saved
  writeLocalFeedbackMap(localMap)

  const { merged } = await getMergedFeedbackMap()
  return {
    saved,
    total_reviewed: Object.keys(merged).length,
  }
}

export async function exportFeedbackCsv() {
  if (!IS_STATIC_MODE) {
    window.location.assign('./api/feedback/export.csv')
    return
  }

  const { merged } = await getMergedFeedbackMap()
  const header = ['decision_id', 'site_id', 'reviewed_at', 'verdict_code', 'note']
  const lines = [header.join(',')]
  for (const r of Object.values(merged)) {
    lines.push(
      [r.decision_id, r.site_id, r.reviewed_at, r.verdict_code, r.note]
        .map(escapeCsvField)
        .join(','),
    )
  }

  const csvContent = `\ufeff${lines.join('\r\n')}\r\n`
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'hitl_feedback_log.csv'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
