import React, { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Download,
  LayoutDashboard,
  ListChecks,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  RotateCcw,
} from 'lucide-react'
import {
  clearStaticCache,
  exportFeedbackCsv,
  fetchDecisions,
  fetchSites,
  getLocalFeedbackCount,
  IS_STATIC_MODE,
  resetLocalFeedback,
} from './api/dataClient.js'
import EventInspector from './components/EventInspector.jsx'
import OverviewPanel from './components/OverviewPanel.jsx'

function readUrlState() {
  if (typeof window === 'undefined') return { site: null, tab: 'overview', event: null }
  const params = new URLSearchParams(window.location.search)
  const tab = params.get('tab') === 'events' ? 'events' : 'overview'
  return {
    site: params.get('site') || null,
    tab,
    event: params.get('event') || null,
  }
}

function formatClock(date) {
  if (!date) return ''
  return date.toLocaleTimeString('zh-TW', { hour12: false })
}

function siteStatusTone(site) {
  const pending = Math.max(0, (site.decision_count || 0) - (site.reviewed_count || 0))
  if ((site.fallback_count || 0) > 0 && pending > 0) {
    return {
      dot: 'bg-destructive shadow-[0_0_8px_rgba(239,68,68,0.85)]',
      label: '需派修',
      pill: 'bg-destructive/15 text-destructive-soft border-destructive/30',
    }
  }
  if (pending > 0) {
    return {
      dot: 'bg-signal shadow-[0_0_8px_rgba(124,232,248,0.85)]',
      label: `${pending} 待確認`,
      pill: 'bg-signal/15 text-signal-soft border-signal/30',
    }
  }
  return {
    dot: 'bg-accent shadow-[0_0_8px_rgba(52,211,153,0.75)]',
    label: '已確認',
    pill: 'bg-accent/15 text-accent border-accent/30',
  }
}

export default function App() {
  const initialUrl = readUrlState()
  const [sites, setSites] = useState([])
  const [loadingSites, setLoadingSites] = useState(true)
  const [totalReviewed, setTotalReviewed] = useState(0)
  const [selectedSiteId, setSelectedSiteId] = useState(initialUrl.site)
  const [activeTab, setActiveTab] = useState(initialUrl.tab)
  const [selectedEventId, setSelectedEventId] = useState(initialUrl.event)
  const [requestedRouteFilter, setRequestedRouteFilter] = useState(null)
  const [decisions, setDecisions] = useState([])
  const [loadingDecisions, setLoadingDecisions] = useState(false)
  const [decisionsError, setDecisionsError] = useState(null)
  const [error, setError] = useState(null)
  const [lastUpdated, setLastUpdated] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [localOverrideCount, setLocalOverrideCount] = useState(() => getLocalFeedbackCount())

  const loadSites = useCallback(() => {
    setLoadingSites(true)
    setError(null)
    fetchSites()
      .then((data) => {
        const list = data.sites || []
        setSites(list)
        setTotalReviewed(data.total_reviewed || 0)
        setLocalOverrideCount(getLocalFeedbackCount())
        setLastUpdated(new Date())
        setSelectedSiteId((prev) => {
          if (prev && list.some((s) => s.site_id === prev)) return prev
          return list[0]?.site_id || null
        })
      })
      .catch((err) =>
        setError(
          IS_STATIC_MODE
            ? `無法載入靜態場域資料：${err.message}`
            : `無法連線至本機服務（請確認已啟動 python -m aiot_engine serve）：${err.message}`,
        ),
      )
      .finally(() => setLoadingSites(false))
  }, [])

  const loadDecisions = useCallback((siteId) => {
    if (!siteId) return
    let cancelled = false
    setLoadingDecisions(true)
    setDecisionsError(null)
    fetchDecisions(siteId)
      .then((data) => {
        if (!cancelled) {
          setDecisions(data.decisions || [])
          setLastUpdated(new Date())
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDecisions([])
          setDecisionsError(`載入異常事件失敗：${err.message}`)
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDecisions(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    loadSites()
  }, [loadSites])

  useEffect(() => {
    if (!selectedSiteId) {
      setDecisions([])
      return
    }
    return loadDecisions(selectedSiteId)
  }, [selectedSiteId, loadDecisions])

  useEffect(() => {
    if (typeof window === 'undefined') return
    const params = new URLSearchParams(window.location.search)
    if (selectedSiteId) params.set('site', selectedSiteId)
    else params.delete('site')
    params.set('tab', activeTab)
    if (activeTab === 'events' && selectedEventId) params.set('event', selectedEventId)
    else params.delete('event')
    const query = params.toString()
    const nextUrl = `${window.location.pathname}${query ? `?${query}` : ''}`
    window.history.replaceState(null, '', nextUrl)
  }, [selectedSiteId, activeTab, selectedEventId])

  const selectedSite = sites.find((s) => s.site_id === selectedSiteId) || null

  function handleSelectSite(siteId) {
    setSelectedSiteId(siteId)
    setSelectedEventId(null)
  }

  function handleGoEvents(routeFilter = 'ALL') {
    setRequestedRouteFilter({ route: routeFilter, nonce: Date.now() })
    setActiveTab('events')
  }

  function handleRefreshAll() {
    if (IS_STATIC_MODE) clearStaticCache()
    loadSites()
    if (selectedSiteId) loadDecisions(selectedSiteId)
  }

  function handleResetLocalFeedback() {
    if (!IS_STATIC_MODE) return
    if (!window.confirm('確定要清除目前瀏覽器中暫存的所有現場確認標記嗎？')) return
    resetLocalFeedback()
    setLocalOverrideCount(0)
    loadSites()
    if (selectedSiteId) loadDecisions(selectedSiteId)
  }

  function handleFeedbackSaved(decisionId, savedRecord, newTotal, hadExistingFeedback) {
    setTotalReviewed(newTotal)
    setLocalOverrideCount(getLocalFeedbackCount())
    setDecisions((prev) =>
      prev.map((d) => (d.decision_id === decisionId ? { ...d, feedback: savedRecord } : d)),
    )
    if (!hadExistingFeedback) {
      setSites((prev) =>
        prev.map((s) =>
          s.site_id === selectedSiteId ? { ...s, reviewed_count: (s.reviewed_count || 0) + 1 } : s,
        ),
      )
    }
  }

  const isRefreshing = loadingSites || loadingDecisions

  return (
    <div className="flex min-h-screen flex-col text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-3 focus:z-50 focus:rounded-full focus:bg-signal focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-signal-ink focus:outline-none"
      >
        跳至主要內容
      </a>

      {/* Halora Floating Glass Header */}
      <header className="sticky top-0 z-30 border-b border-white/[0.06] bg-canvas/75 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1640px] flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              aria-expanded={sidebarOpen}
              aria-controls="site-nav-rail"
              aria-label={sidebarOpen ? '收合監測場域選單' : '展開監測場域選單'}
              title={sidebarOpen ? '收合為精簡模式' : '展開場域選單'}
              className="inline-flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-white/10 bg-surface-elevated/80 text-foreground-secondary transition-all duration-200 hover:border-signal/40 hover:bg-surface-hover hover:text-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
            >
              {sidebarOpen ? (
                <PanelLeftClose className="size-4" aria-hidden="true" />
              ) : (
                <PanelLeftOpen className="size-4 text-signal" aria-hidden="true" />
              )}
            </button>

            {/* Brand Emblem (Halora cyan rounded square style) */}
            <div className="flex items-center gap-2.5">
              <div
                aria-hidden="true"
                className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-signal to-signal-strong text-signal-ink shadow-[0_0_20px_-4px_rgba(124,232,248,0.6)]"
              >
                <Activity className="size-5 stroke-[2.25]" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-base font-semibold tracking-tight text-foreground">
                    AIoT 場域感測診斷控制台
                  </h1>
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-signal/25 bg-signal/10 px-2.5 py-0.5 text-[11px] font-medium text-signal-soft">
                    <span className="size-1.5 rounded-full bg-signal" aria-hidden="true" />
                    {IS_STATIC_MODE ? '靜態展示模式（本機暫存回饋）' : '歷史回放模式（唯讀）'}
                  </span>
                </div>
                {lastUpdated && (
                  <p className="font-mono-data text-[11px] text-muted-foreground">
                    上次載入：{formatClock(lastUpdated)}
                  </p>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-sm">
            <div
              role="status"
              aria-atomic="true"
              className="inline-flex min-h-9 items-center gap-2 rounded-full border border-white/10 bg-surface/75 px-3.5 py-1.5 text-xs text-muted-foreground"
            >
              <span>已確認紀錄</span>
              <span className="font-mono-data font-semibold text-signal-soft">
                {totalReviewed === 0 ? '尚未標記' : `${totalReviewed} 筆`}
              </span>
            </div>

            <button
              type="button"
              onClick={handleRefreshAll}
              disabled={isRefreshing}
              aria-busy={isRefreshing}
              className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full border border-white/10 bg-surface-elevated/80 px-3.5 py-1.5 text-xs font-medium text-foreground transition-all duration-200 hover:border-signal/35 hover:bg-surface-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw
                className={`size-3.5 ${isRefreshing ? 'animate-spin motion-reduce:animate-none' : ''}`}
                aria-hidden="true"
              />
              重新整理
            </button>

            {IS_STATIC_MODE && localOverrideCount > 0 && (
              <button
                type="button"
                onClick={handleResetLocalFeedback}
                title="清除此瀏覽器中暫存的確認標記，恢復初始快照狀態"
                className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full border border-warning/30 bg-warning/10 px-3.5 py-1.5 text-xs font-medium text-warning-soft transition-all duration-200 hover:border-warning/50 hover:bg-warning/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
              >
                <RotateCcw className="size-3.5" aria-hidden="true" />
                重設本機標記（{localOverrideCount}）
              </button>
            )}

            <button
              type="button"
              onClick={() => exportFeedbackCsv()}
              className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full border border-white/10 bg-surface-elevated/80 px-3.5 py-1.5 text-xs font-medium text-foreground transition-all duration-200 hover:border-signal/35 hover:bg-surface-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
            >
              <Download className="size-3.5 text-signal" aria-hidden="true" />
              匯出確認紀錄
            </button>
          </div>
        </div>
      </header>

      {/* Main Layout: Fluid Floating Sidebar + Workspace */}
      <div className="mx-auto flex w-full max-w-[1640px] flex-1 flex-col gap-5 px-4 py-5 md:flex-row md:items-start">
        {/* Halora Fluid Sidebar (smoothly morphs between full drawer and numbered mini-rail) */}
        <aside
          id="site-nav-rail"
          className={`glass-panel shrink-0 rounded-3xl p-2.5 transition-[width] duration-300 ease-out md:sticky md:top-[4.75rem] ${
            sidebarOpen ? 'w-full md:w-64' : 'w-full md:w-[74px]'
          }`}
        >
          <nav aria-label="監測場域" className="space-y-1.5">
            <div
              className={`flex items-center px-2 py-1.5 text-[11px] font-medium tracking-wide text-muted-foreground ${
                sidebarOpen ? 'justify-between' : 'justify-center'
              }`}
            >
              {sidebarOpen ? (
                <>
                  <span>監測場域</span>
                  <span className="font-mono-data rounded-full bg-white/[0.06] px-2 py-0.5 text-[10px] text-foreground-secondary">
                    {sites.length}
                  </span>
                </>
              ) : (
                <span className="font-mono-data text-[10px]" title={`監測場域（${sites.length}）`}>
                  {sites.length} 站
                </span>
              )}
            </div>

            {loadingSites && sites.length === 0 ? (
              <div className="space-y-2" aria-busy="true" aria-label="載入場域清單中">
                {[0, 1, 2].map((idx) => (
                  <div
                    key={idx}
                    className="h-14 animate-pulse rounded-2xl bg-white/[0.04]"
                  />
                ))}
              </div>
            ) : sites.length === 0 && !error ? (
              <div className="rounded-2xl bg-white/[0.03] p-3 text-xs text-muted-foreground">
                尚未偵測到監測場域資料。
              </div>
            ) : (
              <div className={sidebarOpen ? 'space-y-1.5' : 'flex flex-wrap gap-2 md:flex-col md:items-center'}>
                {sites.map((s, idx) => {
                  const active = s.site_id === selectedSiteId
                  const tone = siteStatusTone(s)
                  const numLabel = String(idx + 1).padStart(2, '0')
                  const pending = Math.max(0, (s.decision_count || 0) - (s.reviewed_count || 0))

                  if (!sidebarOpen) {
                    return (
                      <button
                        key={s.site_id}
                        type="button"
                        aria-current={active ? 'page' : undefined}
                        aria-label={`${s.display_name}（${pending === 0 ? '已全數確認' : `${pending} 筆待確認`}）`}
                        title={`${s.display_name} — ${pending === 0 ? '已全數確認' : `${pending} 筆待確認`}`}
                        onClick={() => handleSelectSite(s.site_id)}
                        className={`relative flex size-11 cursor-pointer items-center justify-center rounded-full border font-mono-data text-xs font-semibold transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                          active
                            ? 'border-signal bg-signal/20 text-signal shadow-[0_0_18px_-3px_rgba(124,232,248,0.65)]'
                            : 'border-white/15 bg-canvas/50 text-foreground-secondary hover:border-signal/45 hover:bg-white/[0.08] hover:text-foreground'
                        }`}
                      >
                        {numLabel}
                        <span
                          aria-hidden="true"
                          className={`absolute -right-0.5 -top-0.5 size-2.5 rounded-full ring-2 ring-surface ${tone.dot}`}
                        />
                      </button>
                    )
                  }

                  return (
                    <button
                      key={s.site_id}
                      type="button"
                      aria-current={active ? 'page' : undefined}
                      onClick={() => handleSelectSite(s.site_id)}
                      className={`group flex w-full min-h-12 cursor-pointer items-center gap-3 rounded-2xl border px-3 py-2.5 text-left transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                        active
                          ? 'border-signal/45 bg-gradient-to-r from-signal/18 to-signal/[0.04] shadow-[0_0_24px_-8px_rgba(124,232,248,0.45)]'
                          : 'border-transparent bg-transparent hover:border-white/10 hover:bg-white/[0.05]'
                      }`}
                    >
                      <span
                        className={`relative flex size-9 shrink-0 items-center justify-center rounded-full border font-mono-data text-xs font-semibold transition-colors ${
                          active
                            ? 'border-signal bg-signal text-signal-ink shadow-[0_0_14px_-2px_rgba(124,232,248,0.8)]'
                            : 'border-white/15 bg-canvas/50 text-foreground-secondary group-hover:border-signal/40 group-hover:text-foreground'
                        }`}
                      >
                        {numLabel}
                        <span
                          aria-hidden="true"
                          className={`absolute -right-0.5 -top-0.5 size-2 rounded-full ring-2 ring-surface ${tone.dot}`}
                        />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div
                          title={s.display_name}
                          className={`truncate text-sm font-medium ${
                            active ? 'text-foreground' : 'text-foreground-secondary group-hover:text-foreground'
                          }`}
                        >
                          {s.display_name}
                        </div>
                        <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-muted-foreground">
                          <span>{pending === 0 ? '已全數確認' : `${pending} 筆待確認`}</span>
                          {(s.fallback_count || 0) > 0 && pending > 0 && (
                            <span className="rounded-full bg-destructive/20 px-1.5 py-0.2 text-[10px] font-medium text-destructive-soft">
                              派修 {s.fallback_count}
                            </span>
                          )}
                        </div>
                      </div>
                    </button>
                  )
                })}
              </div>
            )}
          </nav>
        </aside>

        {/* Main Workspace */}
        <main id="main-content" className="min-w-0 flex-1 space-y-5">
          {error ? (
            <div
              role="alert"
              className="glass-panel flex flex-wrap items-center justify-between gap-4 rounded-2xl border-destructive/40 bg-destructive/10 p-5 text-sm text-destructive-soft"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive-text" aria-hidden="true" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                onClick={loadSites}
                className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-full border border-destructive/50 bg-destructive/20 px-4 py-2 text-xs font-semibold text-foreground transition-colors hover:bg-destructive/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
              >
                <RefreshCw className="size-3.5" aria-hidden="true" />
                重新連線
              </button>
            </div>
          ) : (
            <>
              {/* Halora Segmented Pill Tab Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div
                  role="tablist"
                  aria-label="控制台檢視模式"
                  className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-surface/80 p-1 backdrop-blur-md"
                >
                  <button
                    id="tab-overview"
                    role="tab"
                    type="button"
                    aria-selected={activeTab === 'overview'}
                    aria-controls="panel-overview"
                    onClick={() => setActiveTab('overview')}
                    className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full px-4 py-1.5 text-sm font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                      activeTab === 'overview'
                        ? 'cyan-glow-pill font-semibold'
                        : 'text-muted-foreground hover:bg-white/[0.06] hover:text-foreground'
                    }`}
                  >
                    <LayoutDashboard className="size-4" aria-hidden="true" />
                    場域總覽
                  </button>
                  <button
                    id="tab-events"
                    role="tab"
                    type="button"
                    aria-selected={activeTab === 'events'}
                    aria-controls="panel-events"
                    onClick={() => setActiveTab('events')}
                    className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-full px-4 py-1.5 text-sm font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal ${
                      activeTab === 'events'
                        ? 'cyan-glow-pill font-semibold'
                        : 'text-muted-foreground hover:bg-white/[0.06] hover:text-foreground'
                    }`}
                  >
                    <ListChecks className="size-4" aria-hidden="true" />
                    異常事件與人工確認
                    <span
                      className={`font-mono-data rounded-full px-2 py-0.5 text-[11px] ${
                        activeTab === 'events'
                          ? 'bg-signal-ink/15 text-signal-ink'
                          : 'bg-white/[0.08] text-foreground-secondary'
                      }`}
                    >
                      {decisions.length}
                    </span>
                  </button>
                </div>
              </div>

              {loadingSites && !selectedSite ? (
                <div className="space-y-4" aria-busy="true" aria-label="載入場域資料中">
                  <div className="glass-panel h-32 animate-pulse rounded-3xl" />
                  <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                    {[0, 1, 2, 3].map((idx) => (
                      <div key={idx} className="glass-panel h-32 animate-pulse rounded-2xl" />
                    ))}
                  </div>
                </div>
              ) : activeTab === 'overview' ? (
                <div
                  key={`overview-${selectedSiteId}`}
                  id="panel-overview"
                  role="tabpanel"
                  aria-labelledby="tab-overview"
                  className="animate-panel-enter"
                >
                  <OverviewPanel
                    site={selectedSite}
                    sites={sites}
                    onSelectSite={handleSelectSite}
                    onGoEvents={handleGoEvents}
                  />
                </div>
              ) : (
                <div
                  key={`events-${selectedSiteId}`}
                  id="panel-events"
                  role="tabpanel"
                  aria-labelledby="tab-events"
                  className="animate-panel-enter"
                >
                  <EventInspector
                    siteId={selectedSiteId}
                    decisions={decisions}
                    loadingDecisions={loadingDecisions}
                    decisionsError={decisionsError}
                    onRetryDecisions={() => loadDecisions(selectedSiteId)}
                    selectedEventId={selectedEventId}
                    onSelectEvent={setSelectedEventId}
                    requestedRouteFilter={requestedRouteFilter}
                    onFeedbackSaved={handleFeedbackSaved}
                  />
                </div>
              )}
            </>
          )}
        </main>
      </div>

      {/* Subtle Footer Notice (WCAG AA contrast >= 4.5:1) */}
      <footer className="mt-4 border-t border-white/[0.06] px-4 py-3 text-center text-xs text-muted-foreground">
        本系統依歷史感測走勢提供異常診斷與現場查核建議，不直接控制現場設備；詳細操作與數據判讀請見使用手冊（docs/USER_GUIDE.md）。
      </footer>
    </div>
  )
}
