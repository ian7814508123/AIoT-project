import React, { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, ShieldAlert, Wrench } from 'lucide-react'
import EvidenceChart from './EvidenceChart.jsx'

const ROUTE_STYLE = {
  INFO_AUTO_DEGRADE: {
    label: '已自動切換備援',
    cls: 'border-[#F59E0B]/50 bg-[#F59E0B]/15 text-[#FDE68A]',
    icon: AlertTriangle,
  },
  FALLBACK_SAFE: {
    label: '交由現場保護',
    cls: 'border-[#EF4444]/50 bg-[#EF4444]/15 text-[#FCA5A5]',
    icon: ShieldAlert,
  },
  HITL_CONFIRM: {
    label: '需人工查核',
    cls: 'border-[#38BDF8]/50 bg-[#38BDF8]/15 text-[#BAE6FD]',
    icon: Wrench,
  },
}

const VERDICTS = [
  { code: 'SENSOR_FAULT', label: '感測器故障', tone: 'hover:border-[#EF4444] hover:bg-[#EF4444]/20' },
  { code: 'REAL_PROCESS_EVENT', label: '現場真實異常', tone: 'hover:border-[#F59E0B] hover:bg-[#F59E0B]/20' },
  { code: 'NORMAL_FLUCTUATION_FP', label: '正常波動（誤報）', tone: 'hover:border-[#38BDF8] hover:bg-[#38BDF8]/20' },
  { code: 'SITE_MAINTENANCE', label: '現場保養中', tone: 'hover:border-[#22C55E] hover:bg-[#22C55E]/20' },
]

const VERDICT_LABEL = Object.fromEntries(VERDICTS.map((v) => [v.code, v.label]))

export default function EventInspector({ siteId, decisions, onFeedbackSaved }) {
  const [routeFilter, setRouteFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState('PENDING')
  const [selectedId, setSelectedId] = useState(null)
  const [traceRows, setTraceRows] = useState([])
  const [loadingTrace, setLoadingTrace] = useState(false)
  const [note, setNote] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [showTechDetail, setShowTechDetail] = useState(false)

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
      {/* Left Pane: Event List */}
      <div className="flex flex-col rounded-xl border border-[#334155] bg-[#1B2336] lg:col-span-4">
        <div className="space-y-2.5 border-b border-[#334155] p-3">
          <div className="flex gap-1.5">
            {[
              ['PENDING', '待確認'],
              ['REVIEWED', '已確認'],
              ['ALL', '全部'],
            ].map(([val, lbl]) => (
              <button
                key={val}
                type="button"
                onClick={() => setStatusFilter(val)}
                className={`flex-1 cursor-pointer rounded-md px-2 py-1.5 text-xs font-medium transition-colors ${
                  statusFilter === val
                    ? 'bg-[#38BDF8]/20 text-[#F8FAFC] border border-[#38BDF8]/60'
                    : 'bg-[#0F172A] text-[#94A3B8] border border-[#334155] hover:text-[#F8FAFC]'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <select
            aria-label="處理方式篩選"
            value={routeFilter}
            onChange={(e) => setRouteFilter(e.target.value)}
            className="w-full rounded-md border border-[#475569] bg-[#0F172A] px-2.5 py-1.5 text-xs text-[#F8FAFC]"
          >
            <option value="ALL">全部處理方式（{decisions.length} 筆）</option>
            <option value="INFO_AUTO_DEGRADE">已自動切換備援</option>
            <option value="FALLBACK_SAFE">交由現場保護</option>
            <option value="HITL_CONFIRM">需人工查核</option>
          </select>
        </div>

        <div className="max-h-[680px] divide-y divide-[#334155]/70 overflow-y-auto">
          {filtered.length === 0 ? (
            <div className="p-6 text-center text-xs text-[#94A3B8]">目前沒有符合條件的事件。</div>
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
                    {d.feedback && (
                      <span className="inline-flex items-center gap-1 text-[10px] text-[#22C55E]">
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                        {VERDICT_LABEL[d.feedback.verdict_code] || d.feedback.verdict_code}
                      </span>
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

      {/* Right Pane: Plain-Language Decision + Chart + Human Confirmation */}
      <div className="space-y-4 lg:col-span-8">
        {!selected ? (
          <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-10 text-center text-sm text-[#94A3B8]">
            請從左側清單點選一筆異常事件查看詳細走勢與建議。
          </div>
        ) : (
          <>
            <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-[#F8FAFC]">{selected.device}</h3>
                <span className="font-mono-data text-xs text-[#94A3B8]">
                  發生時間：{selected.timestamp.slice(0, 16).replace('T', ' ')}
                </span>
              </div>

              <p className="mt-2.5 rounded-lg border border-[#334155] bg-[#0F172A]/70 p-3.5 text-sm leading-relaxed text-[#F8FAFC]">
                {selected.rationale}
              </p>

              <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div className="rounded-lg bg-[#0F172A]/50 p-3">
                  <div className="text-[#94A3B8]">建議處置方向</div>
                  <div className="mt-1 font-medium text-[#F8FAFC]">{selected.expected_effect}</div>
                </div>
                <div className="rounded-lg bg-[#0F172A]/50 p-3">
                  <div className="text-[#94A3B8]">安全保護機制</div>
                  <div className="mt-1 font-medium text-[#22C55E]">{selected.fallback}</div>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-5">
              <h3 className="mb-3 text-sm font-semibold text-[#F8FAFC]">異常前後走勢對照</h3>
              {loadingTrace ? (
                <div className="py-12 text-center text-xs text-[#94A3B8]">載入趨勢圖中…</div>
              ) : (
                <EvidenceChart traceRows={traceRows} decision={selected} />
              )}
            </div>

            <div className="rounded-xl border border-[#334155] bg-[#1B2336] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-[#F8FAFC]">現場人員確認結果</h3>
                {selected.feedback && (
                  <span className="rounded-md bg-[#22C55E]/15 px-2.5 py-1 text-xs text-[#22C55E]">
                    已標記為：{VERDICT_LABEL[selected.feedback.verdict_code] || selected.feedback.verdict_code}
                  </span>
                )}
              </div>

              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="可補充現場查核備註（例如：探頭接線鬆脫、現場例行校正）…"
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

            <div className="rounded-xl border border-[#334155] bg-[#1B2336]">
              <button
                type="button"
                onClick={() => setShowTechDetail((v) => !v)}
                className="flex w-full cursor-pointer items-center justify-between px-5 py-3 text-xs font-medium text-[#94A3B8] hover:text-[#F8FAFC]"
              >
                <span>查看進階技術細節（工程師查核用）</span>
                {showTechDetail ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              </button>
              {showTechDetail && (
                <div className="space-y-2 border-t border-[#334155] bg-[#0F172A] p-4 font-mono-data text-[11px] text-[#CBD5E1]">
                  <div>decision_id: {selected.decision_id} ｜ confidence: {selected.confidence_tier}</div>
                  <pre className="max-h-64 overflow-auto">{JSON.stringify(selected.evidence_snapshot, null, 2)}</pre>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
