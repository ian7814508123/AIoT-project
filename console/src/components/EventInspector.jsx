import React, { useCallback, useDeferredValue, useEffect, useMemo, useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  Loader2,
  RefreshCw,
  Search,
  X,
} from 'lucide-react'
import EvidenceChart from './EvidenceChart.jsx'
import { buildEventNarrative, formatDeviceName, ROUTE_META } from '../utils/eventNarrative.js'

const VERDICTS = [
  {
    code: 'SENSOR_FAULT',
    label: '感測器故障',
    tone: 'hover:border-destructive/60 hover:bg-destructive/15',
  },
  {
    code: 'REAL_PROCESS_EVENT',
    label: '現場真實異常',
    tone: 'hover:border-warning/60 hover:bg-warning/15',
  },
  {
    code: 'NORMAL_FLUCTUATION_FP',
    label: '正常波動（誤報）',
    tone: 'hover:border-signal/60 hover:bg-signal/15',
  },
  {
    code: 'SITE_MAINTENANCE',
    label: '現場保養中',
    tone: 'hover:border-accent/60 hover:bg-accent/15',
  },
]

const VERDICT_LABEL = Object.fromEntries(VERDICTS.map((v) => [v.code, v.label]))

export default function EventInspector({
  siteId,
  decisions,
  loadingDecisions,
  decisionsError,
  onRetryDecisions,
  selectedEventId,
  onSelectEvent,
  requestedRouteFilter,
  onFeedbackSaved,
}) {
  const [routeFilter, setRouteFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState('PENDING')
  const [sortBy, setSortBy] = useState('NEWEST')
  const [searchQuery, setSearchQuery] = useState('')
  const deferredSearch = useDeferredValue(searchQuery.trim().toLowerCase())

  const [traceRows, setTraceRows] = useState([])
  const [loadingTrace, setLoadingTrace] = useState(false)
  const [traceError, setTraceError] = useState(null)
  const [traceRetryKey, setTraceRetryKey] = useState(0)

  const [note, setNote] = useState('')
  const [submittingCode, setSubmittingCode] = useState(null)
  const [submitError, setSubmitError] = useState(null)
  const [toastMessage, setToastMessage] = useState(null)
  const [showTechDetail, setShowTechDetail] = useState(false)

  // Apply route filter when navigated from an OverviewPanel KPI card
  useEffect(() => {
    if (!requestedRouteFilter?.route) return
    setRouteFilter(requestedRouteFilter.route)
  }, [requestedRouteFilter])

  // If URL deep-linked to an already-reviewed event, switch filter to ALL so it's visible
  useEffect(() => {
    if (!selectedEventId || !decisions?.length) return
    const target = decisions.find((d) => d.decision_id === selectedEventId)
    if (target?.feedback && statusFilter === 'PENDING') {
      setStatusFilter('ALL')
    }
  }, [selectedEventId, decisions, statusFilter])

  const routeCounts = useMemo(() => {
    const counts = { ALL: 0, FALLBACK_SAFE: 0, HITL_CONFIRM: 0, INFO_AUTO_DEGRADE: 0 }
    for (const d of decisions || []) {
      if (statusFilter === 'PENDING' && d.feedback) continue
      if (statusFilter === 'REVIEWED' && !d.feedback) continue
      counts.ALL += 1
      if (counts[d.safety_route] !== undefined) {
        counts[d.safety_route] += 1
      }
    }
    return counts
  }, [decisions, statusFilter])

  const filtered = useMemo(() => {
    const list = (decisions || []).filter((d) => {
      if (routeFilter !== 'ALL' && d.safety_route !== routeFilter) return false
      if (statusFilter === 'PENDING' && d.feedback) return false
      if (statusFilter === 'REVIEWED' && !d.feedback) return false
      if (deferredSearch) {
        const displayDev = formatDeviceName(d.device)
        const hay = `${d.device || ''} ${displayDev} ${d.rationale || ''} ${d.decision_id || ''}`.toLowerCase()
        if (!hay.includes(deferredSearch)) return false
      }
      return true
    })

    return list.sort((a, b) => {
      if (sortBy === 'PRIORITY') {
        const pa = (ROUTE_META[a.safety_route] || ROUTE_META.HITL_CONFIRM).priority
        const pb = (ROUTE_META[b.safety_route] || ROUTE_META.HITL_CONFIRM).priority
        if (pa !== pb) return pa - pb
        return b.timestamp.localeCompare(a.timestamp)
      }
      if (sortBy === 'OLDEST') {
        return a.timestamp.localeCompare(b.timestamp)
      }
      return b.timestamp.localeCompare(a.timestamp)
    })
  }, [decisions, routeFilter, statusFilter, deferredSearch, sortBy])

  const selected = useMemo(() => {
    return filtered.find((d) => d.decision_id === selectedEventId) || filtered[0] || null
  }, [filtered, selectedEventId])

  const selectedNarrative = useMemo(() => {
    return selected ? buildEventNarrative(selected) : null
  }, [selected])

  const selectedRouteMeta = selected
    ? ROUTE_META[selected.safety_route] || ROUTE_META.HITL_CONFIRM
    : null

  const selectEvent = useCallback(
    (id) => {
      onSelectEvent?.(id)
    },
    [onSelectEvent],
  )

  // Keyboard ArrowUp / ArrowDown navigation through filtered events
  useEffect(() => {
    function handleKeyDown(e) {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
      const tag = document.activeElement?.tagName?.toLowerCase()
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return
      if (!filtered.length) return
      const currentIdx = filtered.findIndex((d) => d.decision_id === selected?.decision_id)
      const nextIdx =
        e.key === 'ArrowDown'
          ? Math.min(filtered.length - 1, currentIdx + 1)
          : Math.max(0, currentIdx - 1)
      if (nextIdx !== currentIdx && filtered[nextIdx]) {
        e.preventDefault()
        selectEvent(filtered[nextIdx].decision_id)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [filtered, selected, selectEvent])

  useEffect(() => {
    if (!toastMessage) return
    const timer = setTimeout(() => setToastMessage(null), 4000)
    return () => clearTimeout(timer)
  }, [toastMessage])

  useEffect(() => {
    setSubmitError(null)
    if (!selected) {
      setTraceRows([])
      setTraceError(null)
      return
    }
    setNote(selected.feedback?.note || '')
    const chs = Object.keys(selected.evidence_snapshot?.raw_readings || {})
    if (!chs.length) {
      setTraceRows([])
      setTraceError(null)
      return
    }
    let cancelled = false
    setLoadingTrace(true)
    setTraceError(null)
    const params = new URLSearchParams({
      channels: chs.join(','),
      start: selected.evidence_snapshot.window_start,
      end: selected.timestamp,
    })
    fetch(`./api/sites/${siteId}/trace?${params.toString()}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((data) => {
        if (!cancelled) setTraceRows(data.rows || [])
      })
      .catch((err) => {
        if (!cancelled) {
          setTraceRows([])
          setTraceError(`無法載入感測趨勢圖：${err.message}`)
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingTrace(false)
      })
    return () => {
      cancelled = true
    }
  }, [siteId, selected, traceRetryKey])

  async function submitVerdict(verdictCode) {
    if (!selected || submittingCode) return
    setSubmittingCode(verdictCode)
    setSubmitError(null)
    const hadExistingFeedback = Boolean(selected.feedback)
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
      if (!res.ok) {
        throw new Error(`伺服器回傳錯誤（HTTP ${res.status}）`)
      }
      const data = await res.json()
      onFeedbackSaved(selected.decision_id, data.saved, data.total_reviewed, hadExistingFeedback)
      setToastMessage(
        `已儲存「${formatDeviceName(selected.device)}」確認結果：${VERDICT_LABEL[verdictCode] || verdictCode}`,
      )
    } catch (err) {
      setSubmitError(`儲存失敗，請確認本機服務連線後重試：${err.message}`)
    } finally {
      setSubmittingCode(null)
    }
  }

  const routeChips = [
    { val: 'ALL', label: '全部', count: routeCounts.ALL },
    { val: 'FALLBACK_SAFE', label: '派修', count: routeCounts.FALLBACK_SAFE },
    { val: 'HITL_CONFIRM', label: '確認', count: routeCounts.HITL_CONFIRM },
    { val: 'INFO_AUTO_DEGRADE', label: '保養', count: routeCounts.INFO_AUTO_DEGRADE },
  ]

  return (
    <div className="space-y-4">
      {toastMessage && (
        <div
          role="status"
          aria-live="polite"
          className="animate-panel-enter glass-panel flex items-center justify-between gap-3 rounded-2xl border-accent/40 bg-accent/15 px-4 py-2.5 text-sm text-foreground"
        >
          <span className="inline-flex items-center gap-2">
            <CheckCircle2 className="size-4 shrink-0 text-accent" aria-hidden="true" />
            {toastMessage}
          </span>
          <button
            type="button"
            aria-label="關閉通知"
            onClick={() => setToastMessage(null)}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-full text-muted-foreground hover:bg-white/10 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left Pane: Glass Event Queue */}
        <section
          aria-label="異常事件清單"
          className="glass-panel flex flex-col overflow-hidden rounded-3xl lg:col-span-4"
        >
          <div className="space-y-3 border-b border-white/[0.07] p-3.5">
            {/* Status Segmented Pill */}
            <div
              className="flex gap-1 rounded-full border border-white/[0.08] bg-canvas/65 p-1"
              role="group"
              aria-label="確認狀態篩選"
            >
              {[
                ['PENDING', '待確認'],
                ['REVIEWED', '已確認'],
                ['ALL', '全部'],
              ].map(([val, lbl]) => (
                <button
                  key={val}
                  type="button"
                  aria-pressed={statusFilter === val}
                  onClick={() => setStatusFilter(val)}
                  className={`min-h-8 flex-1 cursor-pointer rounded-full px-2.5 py-1 text-xs font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                    statusFilter === val
                      ? 'bg-signal/20 text-signal-soft shadow-[inset_0_0_0_1px_rgba(124,232,248,0.35)]'
                      : 'text-muted-foreground hover:bg-white/[0.05] hover:text-foreground'
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>

            {/* Halora Pill Search Bar */}
            <div className="relative">
              <label htmlFor="event-search" className="sr-only">
                搜尋設備或診斷說明
              </label>
              <Search
                className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden="true"
              />
              <input
                id="event-search"
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="搜尋設備名稱或異常關鍵字…"
                className="min-h-10 w-full rounded-full border border-white/10 bg-canvas/70 py-2 pl-10 pr-9 text-xs text-foreground placeholder:text-muted-foreground transition-colors focus-visible:border-signal/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal/30"
              />
              {searchQuery && (
                <button
                  type="button"
                  aria-label="清除搜尋條件"
                  onClick={() => setSearchQuery('')}
                  className="absolute right-2 top-1/2 inline-flex size-6 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full text-muted-foreground hover:bg-white/10 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                >
                  <X className="size-3.5" aria-hidden="true" />
                </button>
              )}
            </div>

            {/* Route Filter Pill Chips (replaces native select) */}
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="行動類型篩選">
              {routeChips.map((chip) => {
                const active = routeFilter === chip.val
                return (
                  <button
                    key={chip.val}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setRouteFilter(chip.val)}
                    className={`inline-flex min-h-8 cursor-pointer items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                      active
                        ? 'border-signal/50 bg-signal/18 text-signal-soft shadow-[0_0_12px_-4px_rgba(124,232,248,0.5)]'
                        : 'border-white/[0.08] bg-white/[0.03] text-muted-foreground hover:border-white/20 hover:text-foreground'
                    }`}
                  >
                    <span>{chip.label}</span>
                    <span className="font-mono-data opacity-80">{chip.count}</span>
                  </button>
                )
              })}
            </div>

            {/* Sort Bar */}
            <div className="flex items-center justify-between gap-2 pt-0.5 text-[11px] text-muted-foreground">
              <span>顯示 {filtered.length} 筆（可用 ↑ ↓ 切換）</span>
              <label htmlFor="event-sort" className="sr-only">
                排序方式
              </label>
              <select
                id="event-sort"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="cursor-pointer rounded-full border border-white/10 bg-canvas/80 px-2.5 py-1 text-[11px] text-foreground-secondary focus-visible:border-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
              >
                <option value="NEWEST">最新發生優先</option>
                <option value="PRIORITY">急迫度優先</option>
                <option value="OLDEST">最舊發生優先</option>
              </select>
            </div>
          </div>

          <div className="max-h-[680px] divide-y divide-white/[0.06] overflow-y-auto">
            {decisionsError ? (
              <div role="alert" className="space-y-3 p-5 text-center text-xs text-destructive-soft">
                <p>{decisionsError}</p>
                <button
                  type="button"
                  onClick={onRetryDecisions}
                  className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full border border-destructive/50 bg-destructive/20 px-3.5 py-1.5 text-xs font-semibold text-foreground hover:bg-destructive/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                >
                  <RefreshCw className="size-3.5" aria-hidden="true" />
                  重新載入事件
                </button>
              </div>
            ) : loadingDecisions ? (
              <div className="space-y-2 p-3" aria-busy="true" aria-label="載入異常事件中">
                {[0, 1, 2, 3].map((idx) => (
                  <div key={idx} className="h-20 animate-pulse rounded-2xl bg-white/[0.04]" />
                ))}
              </div>
            ) : filtered.length === 0 ? (
              <div className="space-y-2.5 p-6 text-center text-xs text-muted-foreground">
                <p>目前沒有符合條件的事件。</p>
                {(searchQuery || routeFilter !== 'ALL' || statusFilter !== 'ALL') && (
                  <button
                    type="button"
                    onClick={() => {
                      setSearchQuery('')
                      setRouteFilter('ALL')
                      setStatusFilter('ALL')
                    }}
                    className="inline-flex min-h-9 cursor-pointer items-center rounded-full border border-white/15 bg-white/[0.05] px-3.5 py-1.5 text-xs font-medium text-foreground hover:border-signal/40 hover:bg-signal/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                  >
                    重設篩選條件
                  </button>
                )}
              </div>
            ) : (
              filtered.map((d) => {
                const meta = ROUTE_META[d.safety_route] || ROUTE_META.HITL_CONFIRM
                const Icon = meta.icon
                const isSelected = selected?.decision_id === d.decision_id
                const friendlyDevice = formatDeviceName(d.device)
                const preview = buildEventNarrative(d).whatHappened
                return (
                  <button
                    key={d.decision_id}
                    type="button"
                    aria-current={isSelected ? 'true' : undefined}
                    onClick={() => selectEvent(d.decision_id)}
                    className={`relative w-full cursor-pointer p-3.5 text-left transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-signal ${
                      isSelected
                        ? 'bg-gradient-to-r from-signal/16 via-signal/[0.07] to-transparent'
                        : 'hover:bg-white/[0.04]'
                    }`}
                  >
                    {isSelected && (
                      <span
                        aria-hidden="true"
                        className="absolute bottom-2 left-0 top-2 w-1 rounded-r-full bg-signal shadow-[0_0_12px_rgba(124,232,248,0.8)]"
                      />
                    )}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${meta.cls}`}
                      >
                        <Icon className="size-3 shrink-0" aria-hidden="true" />
                        {meta.label}
                      </span>
                      {d.feedback && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-accent">
                          <CheckCircle2 className="size-3.5 shrink-0" aria-hidden="true" />
                          {VERDICT_LABEL[d.feedback.verdict_code] || d.feedback.verdict_code}
                        </span>
                      )}
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-2 text-sm font-medium text-foreground">
                      <span className="min-w-0 truncate" title={friendlyDevice}>
                        {friendlyDevice}
                      </span>
                      <span className="shrink-0 font-mono-data text-[11px] text-muted-foreground">
                        {d.timestamp.slice(5, 16).replace('T', ' ')}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted-foreground">
                      {preview}
                    </p>
                  </button>
                )
              })
            )}
          </div>
        </section>

        {/* Right Pane: Plain-Language 3-Part Diagnostic Card + Chart + Human Confirmation */}
        <section aria-label="事件詳細診斷與確認" className="min-w-0 space-y-4 lg:col-span-8">
          {!selected || !selectedNarrative || !selectedRouteMeta ? (
            <div className="glass-panel rounded-3xl p-10 text-center text-sm text-muted-foreground">
              請從左側清單點選一筆異常事件查看詳細走勢與建議。
            </div>
          ) : (
            <div key={selected.decision_id} className="animate-panel-enter space-y-4">
              <div className="glass-panel rounded-3xl p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-xs font-semibold ${selectedRouteMeta.cls}`}
                      >
                        <selectedRouteMeta.icon className="size-3.5 shrink-0" aria-hidden="true" />
                        {selectedRouteMeta.label}
                      </span>
                      <h3 className="text-base font-semibold text-foreground sm:text-lg">
                        {formatDeviceName(selected.device)}
                      </h3>
                    </div>
                    <p className="text-xs text-muted-foreground">{selectedRouteMeta.shortDesc}</p>
                  </div>
                  <span className="rounded-full border border-white/[0.08] bg-canvas/60 px-3 py-1 font-mono-data text-xs text-foreground-secondary">
                    {selected.timestamp.slice(0, 16).replace('T', ' ')}
                  </span>
                </div>

                {/* 3-Part Plain-Language Diagnostic Summary */}
                <div className="mt-4 space-y-3">
                  <div className="glass-subcard rounded-2xl border-signal/20 p-4">
                    <div className="text-xs font-semibold text-signal">發生什麼事</div>
                    <p className="mt-1 text-sm leading-relaxed text-foreground">
                      {selectedNarrative.whatHappened}
                    </p>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="glass-subcard rounded-2xl p-4">
                      <div className="text-xs font-semibold text-muted-foreground">常見可能原因</div>
                      <p className="mt-1 text-sm leading-relaxed text-foreground-secondary">
                        {selectedNarrative.possibleCauses}
                      </p>
                    </div>
                    <div className="glass-subcard rounded-2xl p-4">
                      <div className="text-xs font-semibold text-muted-foreground">安全保護現況</div>
                      <p className="mt-1 text-sm leading-relaxed text-accent">
                        {selectedNarrative.safetyNote}
                      </p>
                    </div>
                  </div>

                  <div className="glass-subcard rounded-2xl p-4">
                    <div className="text-xs font-semibold text-foreground-secondary">建議現場檢查步驟</div>
                    <ol className="mt-1.5 list-decimal space-y-1 pl-5 text-sm leading-relaxed text-foreground">
                      {selectedNarrative.checklist.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ol>
                  </div>
                </div>
              </div>

              {/* Trend Evidence Chart */}
              <div className="glass-panel rounded-3xl p-5">
                <h3 className="mb-3 text-sm font-semibold text-foreground">異常前後走勢對照</h3>
                {loadingTrace ? (
                  <div
                    aria-busy="true"
                    aria-label="載入趨勢圖中"
                    className="flex h-64 animate-pulse items-center justify-center rounded-2xl border border-white/[0.06] bg-canvas/60 text-xs text-muted-foreground"
                  >
                    載入趨勢圖中…
                  </div>
                ) : traceError ? (
                  <div
                    role="alert"
                    className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-destructive/40 bg-destructive/10 p-4 text-xs text-destructive-soft"
                  >
                    <span>{traceError}</span>
                    <button
                      type="button"
                      onClick={() => setTraceRetryKey((k) => k + 1)}
                      className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full border border-destructive/50 bg-destructive/20 px-3.5 py-1.5 font-semibold text-foreground hover:bg-destructive/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                    >
                      <RefreshCw className="size-3.5" aria-hidden="true" />
                      重新載入
                    </button>
                  </div>
                ) : (
                  <EvidenceChart traceRows={traceRows} decision={selected} />
                )}
              </div>

              {/* Human-in-the-Loop Confirmation Card */}
              <div className="glass-panel rounded-3xl p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-foreground">現場人員確認結果</h3>
                  {selected.feedback && (
                    <span className="rounded-full border border-accent/35 bg-accent/15 px-3 py-0.5 text-xs font-medium text-accent">
                      已標記為：{VERDICT_LABEL[selected.feedback.verdict_code] || selected.feedback.verdict_code}
                    </span>
                  )}
                </div>

                <div className="mt-3">
                  <label
                    htmlFor="inspector-note"
                    className="mb-1.5 block text-xs font-medium text-foreground-secondary"
                  >
                    現場查核備註（選填）
                  </label>
                  <input
                    id="inspector-note"
                    type="text"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="例如：探頭接線鬆脫、現場例行校正…"
                    className="min-h-11 w-full rounded-2xl border border-white/10 bg-canvas/70 px-3.5 py-2 text-sm text-foreground placeholder:text-muted-foreground transition-colors focus-visible:border-signal/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal/30"
                  />
                </div>

                {submitError && (
                  <div
                    role="alert"
                    className="mt-3 rounded-2xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive-soft"
                  >
                    {submitError}
                  </div>
                )}

                <div className="mt-3.5 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  {VERDICTS.map((v) => {
                    const active = selected.feedback?.verdict_code === v.code
                    const isThisSubmitting = submittingCode === v.code
                    const isAnySubmitting = Boolean(submittingCode)
                    return (
                      <button
                        key={v.code}
                        type="button"
                        aria-pressed={active}
                        aria-busy={isThisSubmitting}
                        disabled={isAnySubmitting}
                        onClick={() => submitVerdict(v.code)}
                        className={`inline-flex min-h-11 cursor-pointer items-center justify-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal disabled:cursor-not-allowed disabled:opacity-50 sm:text-sm ${
                          active
                            ? 'cyan-glow-pill border-transparent font-semibold'
                            : `border-white/12 bg-canvas/65 text-foreground ${v.tone}`
                        }`}
                      >
                        {isThisSubmitting && (
                          <Loader2
                            className="size-3.5 animate-spin motion-reduce:animate-none"
                            aria-hidden="true"
                          />
                        )}
                        {v.label}
                      </button>
                    )
                  })}
                </div>
              </div>

              {/* Collapsible Raw Engineering Details */}
              <div className="glass-panel overflow-hidden rounded-3xl">
                <button
                  type="button"
                  aria-expanded={showTechDetail}
                  aria-controls="tech-detail-panel"
                  onClick={() => setShowTechDetail((v) => !v)}
                  className="flex min-h-11 w-full cursor-pointer items-center justify-between px-5 py-3 text-xs font-medium text-muted-foreground transition-colors hover:bg-white/[0.03] hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-signal"
                >
                  <span>查看進階技術細節（原始引擎輸出與 JSON 證據）</span>
                  <span className="inline-flex size-7 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04]">
                    <ChevronDown
                      className={`size-4 transition-transform duration-200 ${showTechDetail ? 'rotate-180 text-signal' : ''}`}
                      aria-hidden="true"
                    />
                  </span>
                </button>
                {showTechDetail && (
                  <div
                    id="tech-detail-panel"
                    className="animate-panel-enter space-y-2 border-t border-white/[0.07] bg-canvas/75 p-4 font-mono-data text-xs text-foreground-secondary"
                  >
                    <div>
                      decision_id: {selected.decision_id} ｜ route: {selected.safety_route} ｜ confidence:{' '}
                      {selected.confidence_tier}
                    </div>
                    <div className="font-sans text-muted-foreground">
                      原始說明：{selected.rationale}
                    </div>
                    <div className="font-sans text-muted-foreground">
                      原始處置：{selected.expected_effect} ｜ 原始保護：{selected.fallback}
                    </div>
                    <pre className="max-h-64 overflow-auto rounded-xl bg-canvas-deep/80 p-3">
                      {JSON.stringify(selected.evidence_snapshot, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
