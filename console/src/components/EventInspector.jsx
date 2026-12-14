import React, { useCallback, useDeferredValue, useEffect, useMemo, useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
  RefreshCw,
  Search,
  X,
} from 'lucide-react'
import EvidenceChart from './EvidenceChart.jsx'
import { buildEventNarrative, formatDeviceName, ROUTE_META } from '../utils/eventNarrative.js'

const VERDICTS = [
  { code: 'SENSOR_FAULT', label: '感測器故障', tone: 'hover:border-destructive hover:bg-destructive/20' },
  { code: 'REAL_PROCESS_EVENT', label: '現場真實異常', tone: 'hover:border-warning hover:bg-warning/20' },
  { code: 'NORMAL_FLUCTUATION_FP', label: '正常波動（誤報）', tone: 'hover:border-signal hover:bg-signal/20' },
  { code: 'SITE_MAINTENANCE', label: '現場保養中', tone: 'hover:border-accent hover:bg-accent/20' },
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

  // If URL deep-linked to an already-reviewed event, switch filter to ALL so it's visible
  useEffect(() => {
    if (!selectedEventId || !decisions?.length) return
    const target = decisions.find((d) => d.decision_id === selectedEventId)
    if (target?.feedback && statusFilter === 'PENDING') {
      setStatusFilter('ALL')
    }
  }, [selectedEventId, decisions, statusFilter])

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

  return (
    <div className="space-y-3">
      {toastMessage && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center justify-between gap-3 rounded-xl border border-accent/50 bg-accent/15 px-4 py-2.5 text-sm text-foreground"
        >
          <span className="inline-flex items-center gap-2">
            <CheckCircle2 className="size-4 shrink-0 text-accent" aria-hidden="true" />
            {toastMessage}
          </span>
          <button
            type="button"
            aria-label="關閉通知"
            onClick={() => setToastMessage(null)}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-md text-muted-foreground hover:bg-canvas/40 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Pane: Event List */}
        <section
          aria-label="異常事件清單"
          className="flex flex-col rounded-xl border border-border-subtle bg-surface lg:col-span-4"
        >
          <div className="space-y-2.5 border-b border-border-subtle p-3">
            <div className="flex gap-1.5" role="group" aria-label="確認狀態篩選">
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
                  className={`min-h-10 flex-1 cursor-pointer rounded-lg px-2.5 py-2 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                    statusFilter === val
                      ? 'border border-signal/60 bg-signal/20 text-foreground'
                      : 'border border-border-subtle bg-canvas text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>

            <div className="relative">
              <label htmlFor="event-search" className="sr-only">
                搜尋設備或診斷說明
              </label>
              <Search
                className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden="true"
              />
              <input
                id="event-search"
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="搜尋設備名稱或異常關鍵字…"
                className="min-h-10 w-full rounded-lg border border-border-strong bg-canvas py-2 pl-9 pr-9 text-xs text-foreground placeholder:text-muted-foreground focus-visible:border-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
              />
              {searchQuery && (
                <button
                  type="button"
                  aria-label="清除搜尋條件"
                  onClick={() => setSearchQuery('')}
                  className="absolute right-1.5 top-1/2 inline-flex size-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                >
                  <X className="size-3.5" aria-hidden="true" />
                </button>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="route-filter" className="sr-only">
                  行動類型篩選
                </label>
                <select
                  id="route-filter"
                  value={routeFilter}
                  onChange={(e) => setRouteFilter(e.target.value)}
                  className="min-h-10 w-full rounded-lg border border-border-strong bg-canvas px-2.5 py-2 text-xs text-foreground focus-visible:border-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                >
                  <option value="ALL">全部類別（{decisions.length}）</option>
                  <option value="FALLBACK_SAFE">需立即派修</option>
                  <option value="HITL_CONFIRM">請確認現場</option>
                  <option value="INFO_AUTO_DEGRADE">排程保養</option>
                </select>
              </div>
              <div>
                <label htmlFor="event-sort" className="sr-only">
                  排序方式
                </label>
                <select
                  id="event-sort"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  className="min-h-10 w-full rounded-lg border border-border-strong bg-canvas px-2.5 py-2 text-xs text-foreground focus-visible:border-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                >
                  <option value="NEWEST">最新發生優先</option>
                  <option value="PRIORITY">急迫度優先</option>
                  <option value="OLDEST">最舊發生優先</option>
                </select>
              </div>
            </div>
          </div>

          <div className="max-h-[680px] divide-y divide-border-subtle/70 overflow-y-auto">
            {decisionsError ? (
              <div role="alert" className="space-y-3 p-5 text-center text-xs text-destructive-soft">
                <p>{decisionsError}</p>
                <button
                  type="button"
                  onClick={onRetryDecisions}
                  className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-lg border border-destructive/60 bg-destructive/20 px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-destructive/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                >
                  <RefreshCw className="size-3.5" aria-hidden="true" />
                  重新載入事件
                </button>
              </div>
            ) : loadingDecisions ? (
              <div className="space-y-2 p-3" aria-busy="true" aria-label="載入異常事件中">
                {[0, 1, 2, 3].map((idx) => (
                  <div key={idx} className="h-20 animate-pulse rounded-lg bg-canvas/60" />
                ))}
              </div>
            ) : filtered.length === 0 ? (
              <div className="space-y-2 p-6 text-center text-xs text-muted-foreground">
                <p>目前沒有符合條件的事件。</p>
                {(searchQuery || routeFilter !== 'ALL' || statusFilter !== 'ALL') && (
                  <button
                    type="button"
                    onClick={() => {
                      setSearchQuery('')
                      setRouteFilter('ALL')
                      setStatusFilter('ALL')
                    }}
                    className="inline-flex min-h-9 cursor-pointer items-center rounded-md border border-border-strong bg-canvas px-3 py-1.5 text-xs font-medium text-foreground hover:bg-surface-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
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
                    className={`w-full cursor-pointer p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-signal ${
                      isSelected ? 'bg-signal/15' : 'hover:bg-surface-hover/70'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center gap-1 whitespace-nowrap rounded border px-2 py-0.5 text-xs font-medium ${meta.cls}`}
                      >
                        <Icon className="size-3.5 shrink-0" aria-hidden="true" />
                        {meta.label}
                      </span>
                      {d.feedback && (
                        <span className="inline-flex items-center gap-1 text-xs text-accent">
                          <CheckCircle2 className="size-3.5 shrink-0" aria-hidden="true" />
                          {VERDICT_LABEL[d.feedback.verdict_code] || d.feedback.verdict_code}
                        </span>
                      )}
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-2 text-sm font-medium text-foreground">
                      <span className="min-w-0 truncate" title={friendlyDevice}>
                        {friendlyDevice}
                      </span>
                      <span className="shrink-0 font-mono-data text-xs text-muted-foreground">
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
            <div className="rounded-xl border border-border-subtle bg-surface p-10 text-center text-sm text-muted-foreground">
              請從左側清單點選一筆異常事件查看詳細走勢與建議。
            </div>
          ) : (
            <>
              <div className="rounded-xl border border-border-subtle bg-surface p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-0.5 text-xs font-semibold ${selectedRouteMeta.cls}`}
                      >
                        <selectedRouteMeta.icon className="size-3.5 shrink-0" aria-hidden="true" />
                        {selectedRouteMeta.label}
                      </span>
                      <h3 className="text-base font-semibold text-foreground">
                        {formatDeviceName(selected.device)}
                      </h3>
                    </div>
                    <p className="text-xs text-muted-foreground">{selectedRouteMeta.shortDesc}</p>
                  </div>
                  <span className="font-mono-data text-xs text-muted-foreground">
                    發生時間：{selected.timestamp.slice(0, 16).replace('T', ' ')}
                  </span>
                </div>

                {/* 3-Part Plain-Language Diagnostic Summary */}
                <div className="mt-4 space-y-3">
                  <div className="rounded-lg border border-border-subtle bg-canvas/70 p-3.5">
                    <div className="text-xs font-semibold text-signal-soft">發生什麼事</div>
                    <p className="mt-1 text-sm leading-relaxed text-foreground">
                      {selectedNarrative.whatHappened}
                    </p>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="rounded-lg bg-canvas/50 p-3.5">
                      <div className="text-xs font-semibold text-muted-foreground">常見可能原因</div>
                      <p className="mt-1 text-sm leading-relaxed text-foreground-secondary">
                        {selectedNarrative.possibleCauses}
                      </p>
                    </div>
                    <div className="rounded-lg bg-canvas/50 p-3.5">
                      <div className="text-xs font-semibold text-muted-foreground">安全保護現況</div>
                      <p className="mt-1 text-sm leading-relaxed text-accent">
                        {selectedNarrative.safetyNote}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-lg border border-border-subtle bg-canvas/50 p-3.5">
                    <div className="text-xs font-semibold text-foreground-secondary">建議現場檢查步驟</div>
                    <ol className="mt-1.5 list-decimal space-y-1 pl-5 text-sm leading-relaxed text-foreground">
                      {selectedNarrative.checklist.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ol>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-border-subtle bg-surface p-5">
                <h3 className="mb-3 text-sm font-semibold text-foreground">異常前後走勢對照</h3>
                {loadingTrace ? (
                  <div
                    aria-busy="true"
                    aria-label="載入趨勢圖中"
                    className="flex h-64 animate-pulse items-center justify-center rounded-lg border border-border-subtle bg-canvas/60 text-xs text-muted-foreground"
                  >
                    載入趨勢圖中…
                  </div>
                ) : traceError ? (
                  <div
                    role="alert"
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-destructive/50 bg-destructive/10 p-4 text-xs text-destructive-soft"
                  >
                    <span>{traceError}</span>
                    <button
                      type="button"
                      onClick={() => setTraceRetryKey((k) => k + 1)}
                      className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md border border-destructive/60 bg-destructive/20 px-3 py-1.5 font-semibold text-foreground hover:bg-destructive/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                    >
                      <RefreshCw className="size-3.5" aria-hidden="true" />
                      重新載入
                    </button>
                  </div>
                ) : (
                  <EvidenceChart traceRows={traceRows} decision={selected} />
                )}
              </div>

              <div className="rounded-xl border border-border-subtle bg-surface p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-foreground">現場人員確認結果</h3>
                  {selected.feedback && (
                    <span className="rounded-md bg-accent/15 px-2.5 py-1 text-xs font-medium text-accent">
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
                    className="min-h-11 w-full rounded-lg border border-border-strong bg-canvas px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus-visible:border-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
                  />
                </div>

                {submitError && (
                  <div
                    role="alert"
                    className="mt-3 rounded-lg border border-destructive/50 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive-soft"
                  >
                    {submitError}
                  </div>
                )}

                <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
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
                        className={`inline-flex min-h-11 cursor-pointer items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:cursor-not-allowed disabled:opacity-50 sm:text-sm ${
                          active
                            ? 'border-accent bg-accent/20 text-foreground'
                            : `border-border-strong bg-canvas text-foreground ${v.tone}`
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

              <div className="rounded-xl border border-border-subtle bg-surface">
                <button
                  type="button"
                  aria-expanded={showTechDetail}
                  aria-controls="tech-detail-panel"
                  onClick={() => setShowTechDetail((v) => !v)}
                  className="flex min-h-11 w-full cursor-pointer items-center justify-between rounded-xl px-5 py-3 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-signal"
                >
                  <span>查看進階技術細節（原始引擎輸出與 JSON 證據）</span>
                  {showTechDetail ? (
                    <ChevronDown className="size-4" aria-hidden="true" />
                  ) : (
                    <ChevronRight className="size-4" aria-hidden="true" />
                  )}
                </button>
                {showTechDetail && (
                  <div
                    id="tech-detail-panel"
                    className="space-y-2 border-t border-border-subtle bg-canvas p-4 font-mono-data text-xs text-foreground-secondary"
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
                    <pre className="max-h-64 overflow-auto">
                      {JSON.stringify(selected.evidence_snapshot, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
