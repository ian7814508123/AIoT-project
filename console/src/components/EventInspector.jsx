import React, { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, ShieldAlert, Wrench } from 'lucide-react'
import EvidenceChart from './EvidenceChart.jsx'

const ROUTE_STYLE = {
  INFO_AUTO_DEGRADE: {
    label: '資訊層自動降級',
    plain: '單探頭離群，已自動切換為健康探頭均值（不寫入 PLC），請排程檢修',
    cls: 'border-[#F59E0B]/50 bg-[#F59E0B]/15 text-[#FDE68A]',
    icon: AlertTriangle,
  },
  FALLBACK_SAFE: {
    label: '安全退回 PLC',
    plain: '感測硬故障或失去冗餘共識，已隔離數據並維持 PLC 原有安全連鎖',
    cls: 'border-[#EF4444]/50 bg-[#EF4444]/15 text-[#FCA5A5]',
    icon: ShieldAlert,
  },
  HITL_CONFIRM: {
    label: '人工確認查核',
    plain: '讀數偏離歷史因果基準或物理守恆，請值班人員依證據快照確認現場狀態',
    cls: 'border-[#38BDF8]/50 bg-[#38BDF8]/15 text-[#BAE6FD]',
    icon: Wrench,
  },
}

const VERDICTS = [
  { code: 'SENSOR_FAULT', label: '感測器故障', tone: 'hover:border-[#EF4444] hover:bg-[#EF4444]/20' },
  { code: 'REAL_PROCESS_EVENT', label: '真實環境/製程事件', tone: 'hover:border-[#F59E0B] hover:bg-[#F59E0B]/20' },
  { code: 'NORMAL_FLUCTUATION_FP', label: '正常波動誤報', tone: 'hover:border-[#38BDF8] hover:bg-[#38BDF8]/20' },
  { code: 'SITE_MAINTENANCE', label: '現場保養中', tone: 'hover:border-[#22C55E] hover:bg-[#22C55E]/20' },
]

export default function EventInspector({ siteId, decisions, onFeedbackSaved }) {
  const [routeFilter, setRouteFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [selectedId, setSelectedId] = useState(null)
  const [traceRows, setTraceRows] = useState([])
  const [loadingTrace, setLoadingTrace] = useState(false)
  const [note, setNote] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [showRawJson, setShowRawJson] = useState(false)

  const filtered = useMemo(() => {
    return (decisions || []).filter((d) => {
      if (routeFilter !== 'ALL' && d.safety_route !== routeFilter) return false
      if (statusFilter === 'PENDING' && d.feedback) return false
      if (statusFilter === 'REVIEWED' && !d.feedback) return false
      return true
    })
  }, [decisions, routeFilter, statusFilter])

  const selected = useMemo(() => {
    return filtered.find((d) => d.decision_id === selectedId) || filtered[0] || null
  }, [filtered, selectedId])

  useEffect(() => {
    if (!selected) {
      setTraceRows([])
      return
    }
    setNote(selected.feedback?.note || '')
    const chs = Object.keys(selected.evidence_snapshot?.raw_readings || {})
    if (!chs.length) {
      setTraceRows([])
      return
    }
    let cancelled = false
    setLoadingTrace(true)
    const params = new URLSearchParams({
      channels: chs.join(','),
      start: selected.evidence_snapshot.window_start,
      end: selected.timestamp,
    })
    fetch(`./api/sites/${siteId}/trace?${params.toString()}`)
      .then((r) => r.json())
      .then((data) => {
        if (!cancelled) setTraceRows(data.rows || [])
      })
      .catch(() => {
        if (!cancelled) setTraceRows([])
      })
      .finally(() => {
        if (!cancelled) setLoadingTrace(false)
      })
    return () => {
      cancelled = true
    }
  }, [siteId, selected])

  async function submitVerdict(verdictCode) {
    if (!selected || submitting) return
    setSubmitting(true)
    try {
      const res = await fetch('./api/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision_id: selected.decision_id,
          site_id: selected.site_id,
          verdict_code: verdictCode,
          note,
        }),
      })
      if (res.ok) {
        const data = await res.json()
        onFeedbackSaved(selected.decision_id, data.saved, data.total_reviewed)
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Left Pane: Filterable Event Stream */}
      <div className="flex flex-col rounded-xl border border-[#475569]/60 bg-[#1B2336] lg:col-span-4">
        <div className="border-b border-[#334155] p-3">
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="安全分流篩選"
              value={routeFilter}
              onChange={(e) => setRouteFilter(e.target.value)}
              className="rounded-md border border-[#475569] bg-[#0F172A] px-2.5 py-1.5 text-xs text-[#F8FAFC]"
            >
              <option value="ALL">全部安全分流 ({decisions.length})</option>
              <option value="INFO_AUTO_DEGRADE">資訊層自動降級</option>
              <option value="FALLBACK_SAFE">安全退回 PLC</option>
              <option value="HITL_CONFIRM">人工確認查核</option>
            </select>
            <select
              aria-label="審核狀態篩選"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-md border border-[#475569] bg-[#0F172A] px-2.5 py-1.5 text-xs text-[#F8FAFC]"
            >
              <option value="ALL">全部狀態</option>
              <option value="PENDING">待審核</option>
              <option value="REVIEWED">已標記</option>
            </select>
          </div>
          <div className="mt-2 text-[11px] text-[#94A3B8]">顯示 {filtered.length} 筆決策紀錄</div>
        </div>

        <div className="max-h-[680px] divide-y divide-[#334155]/70 overflow-y-auto">
          {filtered.length === 0 ? (
            <div className="p-6 text-center text-xs text-[#94A3B8]">無符合篩選條件的事件。</div>
          ) : (
            filtered.map((d) => {
              const meta = ROUTE_STYLE[d.safety_route] || ROUTE_STYLE.HITL_CONFIRM
              const Icon = meta.icon
              const isSelected = selected?.decision_id === d.decision_id
              return (
                <button
                  key={d.decision_id}
                  type="button"
                  onClick={() => setSelectedId(d.decision_id)}
                  className={`w-full cursor-pointer p-3 text-left transition-colors ${
                    isSelected ? 'bg-[#38BDF8]/15' : 'hover:bg-[#272F42]/70'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium ${meta.cls}`}>
                      <Icon className="h-3 w-3" aria-hidden="true" />
                      {meta.label}
                    </span>
                    {d.feedback ? (
                      <span className="inline-flex items-center gap-1 text-[10px] text-[#22C55E]">
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                        {d.feedback.verdict_code}
                      </span>
                    ) : (
                      <span className="text-[10px] text-[#94A3B8]">待審核</span>
                    )}
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-xs font-medium text-[#F8FAFC]">
                    <span>{d.device}</span>
                    <span className="font-mono-data text-[11px] text-[#94A3B8]">
                      {d.timestamp.slice(5, 16).replace('T', ' ')}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] text-[#94A3B8]">{d.rationale}</p>
                </button>
              )
            })
          )}
        </div>
      </div>

      {/* Right Pane: Decision Card + Interactive Chart + HITL Actions */}
      <div className="space-y-4 lg:col-span-8">
        {!selected ? (
          <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336] p-10 text-center text-sm text-[#94A3B8]">
            請從左側事件流點選一筆決策紀錄以檢視因果證據快照。
          </div>
        ) : (
          <>
            {/* Plain-Language Decision Card */}
            <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-base font-semibold text-[#F8FAFC]">{selected.device}</span>
                  <span className="rounded bg-[#0F172A] px-2 py-0.5 font-mono-data text-xs text-[#94A3B8]">
                    ID: {selected.decision_id}
                  </span>
                </div>
                <span className="font-mono-data text-xs text-[#94A3B8]">{selected.timestamp}</span>
              </div>

              <p className="mt-2 rounded-lg border border-[#334155] bg-[#0F172A]/70 p-3 text-sm text-[#F8FAFC]">
                {selected.rationale}
              </p>

              <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                <div className="rounded-lg bg-[#0F172A]/50 p-2.5">
                  <div className="text-[#94A3B8]">建議行動 / 預期效果</div>
                  <div className="mt-1 font-medium text-[#F8FAFC]">{selected.expected_effect}</div>
                </div>
                <div className="rounded-lg bg-[#0F172A]/50 p-2.5">
                  <div className="text-[#94A3B8]">風險等級與影響</div>
                  <div className="mt-1 font-medium text-[#F8FAFC]">
                    [{selected.risk.level}] {selected.risk.impact}
                  </div>
                </div>
                <div className="rounded-lg bg-[#0F172A]/50 p-2.5">
                  <div className="text-[#94A3B8]">Fallback 安全保護</div>
                  <div className="mt-1 font-medium text-[#22C55E]">{selected.fallback}</div>
                </div>
              </div>
            </div>

            {/* Interactive Evidence Chart */}
            <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336] p-5">
              <h3 className="mb-3 text-sm font-semibold text-[#F8FAFC]">因果視窗實測與基準對照圖（Line Chart with Highlights）</h3>
              {loadingTrace ? (
                <div className="py-12 text-center text-xs text-[#94A3B8]">載入因果時序切片中…</div>
              ) : (
                <EvidenceChart traceRows={traceRows} decision={selected} />
              )}
            </div>

            {/* HITL 4-Code Feedback Bar */}
            <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-[#F8FAFC]">HITL 人工確認回饋（寫入 `outputs/feedback_log.jsonl`）</h3>
                {selected.feedback && (
                  <span className="rounded-md bg-[#22C55E]/15 px-2.5 py-1 font-mono-data text-xs text-[#22C55E]">
                    目前標記：{selected.feedback.verdict_code}（{selected.feedback.reviewed_at.slice(0, 16)}）
                  </span>
                )}
              </div>

              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="選填現場查核備註（例如：探頭接線鬆脫、現場例行校正）…"
                className="mt-3 w-full rounded-lg border border-[#475569] bg-[#0F172A] px-3 py-2 text-xs text-[#F8FAFC] placeholder-[#64748B] focus:border-[#38BDF8] focus:outline-none"
              />

              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {VERDICTS.map((v) => {
                  const active = selected.feedback?.verdict_code === v.code
                  return (
                    <button
                      key={v.code}
                      type="button"
                      disabled={submitting}
                      onClick={() => submitVerdict(v.code)}
                      className={`cursor-pointer rounded-lg border px-3 py-2 text-xs font-medium transition-colors ${
                        active
                          ? 'border-[#22C55E] bg-[#22C55E]/20 text-[#F8FAFC]'
                          : `border-[#475569] bg-[#0F172A] text-[#F8FAFC] ${v.tone}`
                      }`}
                    >
                      {v.label}
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Collapsible Raw Technical Evidence Snapshot */}
            <div className="rounded-xl border border-[#475569]/60 bg-[#1B2336]">
              <button
                type="button"
                onClick={() => setShowRawJson((v) => !v)}
                className="flex w-full cursor-pointer items-center justify-between px-5 py-3 text-xs font-medium text-[#94A3B8] hover:text-[#F8FAFC]"
              >
                <span>展開工程證據快照（EvidenceSnapshot & Policy Trace）</span>
                {showRawJson ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              </button>
              {showRawJson && (
                <pre className="max-h-72 overflow-auto border-t border-[#334155] bg-[#0F172A] p-4 font-mono-data text-[11px] text-[#CBD5E1]">
                  {JSON.stringify(selected.evidence_snapshot, null, 2)}
                </pre>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
